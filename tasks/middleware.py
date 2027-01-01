"""
Observability, OpenTelemetry-style Distributed Tracing (W3C traceparent),
Automated DB Query Profiling, Security Headers & CORS Middleware.
"""
import json
import logging
import secrets
import threading
import time
import uuid
from collections import defaultdict

from django.conf import settings
from django.db import connection
from django.http import HttpResponse

logger = logging.getLogger("api.observability")

_metrics_lock = threading.Lock()
API_METRICS = {
    "total_requests": 0,
    "status_groups": defaultdict(int),
    "status_codes": defaultdict(int),  # (method, path, status) -> count
    "endpoints": defaultdict(lambda: {"count": 0, "total_ms": 0.0, "total_queries": 0}),
    "recent_logs": [],
    "slow_queries": [],  # மெதுவான SQL query-களின் பதிவு
}

# OpenTelemetry-compatible Distributed Trace & Span சேமிப்பகம்
_trace_lock = threading.Lock()
RECENT_SPANS = []


def record_span(trace_id: str, span_id: str, parent_span_id, name: str, duration_ms: float, attributes: dict):
    """ஒரு OpenTelemetry Span-ஐப் பதிவு செய்யும்."""
    span = {
        "trace_id": trace_id,
        "span_id": span_id,
        "parent_span_id": parent_span_id,
        "name": name,
        "duration_ms": round(duration_ms, 2),
        "attributes": attributes,
    }
    with _trace_lock:
        RECENT_SPANS.append(span)
        if len(RECENT_SPANS) > 100:
            del RECENT_SPANS[:-100]
    return span


def get_recent_traces(limit: int = 20):
    """சமீபத்திய Distributed Traces & Spans பட்டியலைத் தரும்."""
    with _trace_lock:
        return list(RECENT_SPANS[-limit:])


def get_metrics_snapshot():
    """தற்போதைய API அளவீடுகள் & DB Query Profiling சுருக்கத்தைத் தரும்."""
    with _metrics_lock:
        endpoints_summary = {}
        for path, stats in API_METRICS["endpoints"].items():
            cnt = stats["count"]
            endpoints_summary[path] = {
                "count": cnt,
                "avg_latency_ms": round(stats["total_ms"] / cnt, 2) if cnt else 0.0,
                "avg_sql_queries": round(stats["total_queries"] / cnt, 2) if cnt else 0.0,
            }
        return {
            "total_requests": API_METRICS["total_requests"],
            "status_groups": dict(API_METRICS["status_groups"]),
            "endpoints": endpoints_summary,
            "recent_slow_queries": list(API_METRICS["slow_queries"][-10:]),
            "recent_logs": list(API_METRICS["recent_logs"][-10:]),
        }


def render_prometheus_metrics() -> str:
    """
    Prometheus-க்குத் தேவையான அதிகாரப்பூர்வ text/plain (0.0.4) வடிவத்தில்
    அனைத்து நேரடி API & DB அளவீடுகளையும் உருவாக்கும்.
    """
    lines = [
        "# HELP django_api_up Whether the Django REST API instance is up (1 = UP)",
        "# TYPE django_api_up gauge",
        "django_api_up 1",
        "# HELP django_api_requests_total Total HTTP requests processed by method, path, and status",
        "# TYPE django_api_requests_total counter",
    ]
    with _metrics_lock:
        for (method, path, code), count in sorted(API_METRICS["status_codes"].items()):
            safe_path = path.replace('"', '\\"')
            lines.append(
                f'django_api_requests_total{{method="{method}",path="{safe_path}",status="{code}"}} {count}'
            )

        lines.extend([
            "# HELP django_api_status_group_total Total HTTP requests grouped by 2xx/4xx/5xx",
            "# TYPE django_api_status_group_total counter",
        ])
        for grp, count in sorted(API_METRICS["status_groups"].items()):
            lines.append(f'django_api_status_group_total{{group="{grp}"}} {count}')

        lines.extend([
            "# HELP django_api_request_latency_ms_avg Average latency in milliseconds per endpoint",
            "# TYPE django_api_request_latency_ms_avg gauge",
        ])
        for path, stats in sorted(API_METRICS["endpoints"].items()):
            safe_path = path.replace('"', '\\"')
            avg = round(stats["total_ms"] / stats["count"], 2) if stats["count"] else 0.0
            lines.append(f'django_api_request_latency_ms_avg{{path="{safe_path}"}} {avg}')

        lines.extend([
            "# HELP django_api_sql_queries_total Total SQL queries executed per endpoint",
            "# TYPE django_api_sql_queries_total counter",
        ])
        for path, stats in sorted(API_METRICS["endpoints"].items()):
            safe_path = path.replace('"', '\\"')
            lines.append(f'django_api_sql_queries_total{{path="{safe_path}"}} {stats["total_queries"]}')

    return "\n".join(lines) + "\n"


def _parse_w3c_traceparent(header_value: str):
    """
    W3C Trace Context (OpenTelemetry standard):
    '00-<32-hex-trace-id>-<16-hex-parent-span-id>-01'
    """
    if header_value:
        parts = header_value.strip().split("-")
        if len(parts) == 4 and len(parts[1]) == 32 and len(parts[2]) == 16:
            return parts[1], parts[2]
    return secrets.token_hex(16), None


class _DBQueryProfiler:
    """Django connection.execute_wrapper மூலம் ஒவ்வொரு SQL query-யையும் அளவிடும்."""

    def __init__(self):
        self.queries = []
        self.total_ms = 0.0

    def __call__(self, execute, sql, params, many, context):
        start = time.perf_counter()
        try:
            return execute(sql, params, many, context)
        finally:
            dur_ms = round((time.perf_counter() - start) * 1000, 2)
            self.total_ms += dur_ms
            self.queries.append({"sql": sql[:140], "duration_ms": dur_ms})


class ObservabilityMiddleware:
    """
    ஒவ்வொரு API கோரிக்கைக்கும்:
    1. OpenTelemetry W3C 'traceparent', 'X-Trace-ID', 'X-Span-ID' சேர்க்கும்
    2. Automated DB Query Profiling ('X-DB-Query-Count', 'X-DB-Query-Time-Ms')
    3. Security Headers (DAST பாதுகாப்பு: nosniff, DENY, Referrer-Policy)
    4. Structured JSON Log & Live Metrics பதிவு செய்யும்
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())[:8]
        trace_id, parent_span_id = _parse_w3c_traceparent(
            request.headers.get("traceparent", "")
        )
        span_id = secrets.token_hex(8)

        # Views & Centralized Exception Handler அணுகுவதற்காக request-ல் இணைத்தல்
        request.request_id = request_id
        request.trace_id = trace_id
        request.span_id = span_id

        profiler = _DBQueryProfiler()
        start = time.perf_counter()

        with connection.execute_wrapper(profiler):
            response = self.get_response(request)

        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        sql_count = len(profiler.queries)
        sql_ms = round(profiler.total_ms, 2)

        # Distributed Tracing & Observability Headers
        response["X-Request-ID"] = request_id
        response["X-Trace-ID"] = trace_id
        response["X-Span-ID"] = span_id
        response["traceparent"] = f"00-{trace_id}-{span_id}-01"
        response["X-Response-Time-Ms"] = str(duration_ms)
        response["X-DB-Query-Count"] = str(sql_count)
        response["X-DB-Query-Time-Ms"] = str(sql_ms)

        # DAST & Phase 3 Security Hardening Headers (CSP உட்பட)
        response.setdefault("X-Content-Type-Options", "nosniff")
        response.setdefault("X-Frame-Options", "DENY")
        response.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if request.path.startswith(("/api/v1/", "/api/v2/")):
            response.setdefault(
                "Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'"
            )

        record_span(
            trace_id=trace_id,
            span_id=span_id,
            parent_span_id=parent_span_id,
            name=f"{request.method} {request.path}",
            duration_ms=duration_ms,
            attributes={
                "http.method": request.method,
                "http.route": request.path,
                "http.status_code": response.status_code,
                "db.query_count": sql_count,
                "db.query_time_ms": sql_ms,
            },
        )

        status_group = f"{response.status_code // 100}xx"
        log_entry = {
            "request_id": request_id,
            "trace_id": trace_id,
            "span_id": span_id,
            "method": request.method,
            "path": request.path,
            "status": response.status_code,
            "latency_ms": duration_ms,
            "sql_queries": sql_count,
            "sql_ms": sql_ms,
        }

        with _metrics_lock:
            API_METRICS["total_requests"] += 1
            API_METRICS["status_groups"][status_group] += 1
            API_METRICS["status_codes"][(request.method, request.path, str(response.status_code))] += 1
            ep = API_METRICS["endpoints"][request.path]
            ep["count"] += 1
            ep["total_ms"] += duration_ms
            ep["total_queries"] += sql_count
            if sql_count >= 5 or sql_ms >= 50.0:
                API_METRICS["slow_queries"].append(
                    {
                        "trace_id": trace_id,
                        "path": request.path,
                        "sql_queries": sql_count,
                        "sql_ms": sql_ms,
                    }
                )
                if len(API_METRICS["slow_queries"]) > 20:
                    API_METRICS["slow_queries"] = API_METRICS["slow_queries"][-20:]
            API_METRICS["recent_logs"].append(log_entry)
            if len(API_METRICS["recent_logs"]) > 20:
                API_METRICS["recent_logs"] = API_METRICS["recent_logs"][-20:]

        logger.info(json.dumps(log_entry))
        return response


class SimpleCORSMiddleware:
    """CORS பாதுகாப்பு Middleware."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        origin = request.headers.get("Origin")
        allowed_origins = getattr(settings, "CORS_ALLOWED_ORIGINS", [])

        if request.method == "OPTIONS":
            response = HttpResponse(status=204)
        else:
            response = self.get_response(request)

        if origin and origin in allowed_origins:
            response["Access-Control-Allow-Origin"] = origin
            response["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
            response["Access-Control-Allow-Headers"] = (
                "Content-Type, Authorization, Idempotency-Key, X-Request-ID, traceparent"
            )
            response["Vary"] = "Origin"

        return response
