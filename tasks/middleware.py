"""
Observability (Logging, Trace ID, Latency, Metrics) மற்றும் CORS Middleware.
"""
import json
import logging
import threading
import time
import uuid
from collections import defaultdict

from django.conf import settings
from django.http import HttpResponse

logger = logging.getLogger("api.observability")

# நினைவகத்தில் (in-memory) நேரடி API அளவீடுகளை (Live Metrics) சேமிக்கும் அமைப்பு
_metrics_lock = threading.Lock()
API_METRICS = {
    "total_requests": 0,
    "status_groups": defaultdict(int),  # 2xx, 4xx, 5xx
    "endpoints": defaultdict(lambda: {"count": 0, "total_ms": 0.0}),
    "recent_logs": [],  # கடைசி 20 கோரிக்கைகளின் விவரம்
}


def get_metrics_snapshot():
    """தற்போதைய API அளவீடுகளின் பாதுகாப்பான நகலைத் தரும்."""
    with _metrics_lock:
        endpoints_summary = {}
        for path, stats in API_METRICS["endpoints"].items():
            avg_ms = (
                round(stats["total_ms"] / stats["count"], 2)
                if stats["count"] > 0
                else 0.0
            )
            endpoints_summary[path] = {
                "count": stats["count"],
                "avg_latency_ms": avg_ms,
            }
        return {
            "total_requests": API_METRICS["total_requests"],
            "status_groups": dict(API_METRICS["status_groups"]),
            "endpoints": endpoints_summary,
            "recent_logs": list(API_METRICS["recent_logs"][-10:]),
        }


class ObservabilityMiddleware:
    """
    ஒவ்வொரு API கோரிக்கைக்கும்:
    1. X-Request-ID (தனிப்பட்ட Trace ID) சேர்க்கும்
    2. X-Response-Time-Ms (எடுத்துக்கொண்ட நேரம்) கணக்கிடும்
    3. Structured JSON Log & Live Metrics பதிவு செய்யும்
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())[:8]
        start = time.perf_counter()

        response = self.get_response(request)

        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        response["X-Request-ID"] = request_id
        response["X-Response-Time-Ms"] = str(duration_ms)

        status_group = f"{response.status_code // 100}xx"
        log_entry = {
            "request_id": request_id,
            "method": request.method,
            "path": request.path,
            "status": response.status_code,
            "latency_ms": duration_ms,
        }

        with _metrics_lock:
            API_METRICS["total_requests"] += 1
            API_METRICS["status_groups"][status_group] += 1
            ep = API_METRICS["endpoints"][request.path]
            ep["count"] += 1
            ep["total_ms"] += duration_ms
            API_METRICS["recent_logs"].append(log_entry)
            if len(API_METRICS["recent_logs"]) > 20:
                API_METRICS["recent_logs"] = API_METRICS["recent_logs"][-20:]

        logger.info(json.dumps(log_entry))
        return response


class SimpleCORSMiddleware:
    """
    CORS (Cross-Origin Resource Sharing) பாதுகாப்பு:
    அனுமதிக்கப்பட்ட Origin-களுக்கு மட்டுமே Access-Control-Allow-Origin header வழங்கும்.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        origin = request.headers.get("Origin")
        allowed_origins = getattr(settings, "CORS_ALLOWED_ORIGINS", [])

        # Preflight OPTIONS கோரிக்கையைக் கையாளுதல்
        if request.method == "OPTIONS":
            response = HttpResponse(status=204)
        else:
            response = self.get_response(request)

        if origin and origin in allowed_origins:
            response["Access-Control-Allow-Origin"] = origin
            response["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
            response["Access-Control-Allow-Headers"] = (
                "Content-Type, Authorization, Idempotency-Key, X-Request-ID"
            )
            response["Vary"] = "Origin"

        return response
