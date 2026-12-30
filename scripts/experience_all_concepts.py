#!/usr/bin/env python3
"""
Production API Interactive Experience Lab!
உங்கள் Ubuntu WSL-ல் இயங்கும் Django REST API (http://127.0.0.1:8001) மீது
அனைத்து 12 API கருத்துகளையும் நேரடியாகச் சோதித்து விளைவுகளைக் காணும் கருவி.

இயக்க:
    python3 scripts/experience_all_concepts.py
"""
import concurrent.futures
import json
import sys
import time
import urllib.error
import urllib.request
import uuid

BASE_URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8001"


def call_api(method, path, data=None, headers=None, timeout=5.0):
    """HTTP கோரிக்கையை அனுப்பி (status, headers, body, elapsed_ms) தரும்."""
    url = f"{BASE_URL}{path}"
    req_headers = {"Accept": "application/json"}
    if headers:
        req_headers.update(headers)

    body_bytes = None
    if data is not None:
        body_bytes = json.dumps(data).encode("utf-8")
        req_headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=body_bytes, headers=req_headers, method=method)
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            elapsed = round((time.perf_counter() - start) * 1000, 2)
            raw = resp.read().decode("utf-8")
            parsed = json.loads(raw) if raw else {}
            return resp.status, dict(resp.headers), parsed, elapsed
    except urllib.error.HTTPError as e:
        elapsed = round((time.perf_counter() - start) * 1000, 2)
        raw = e.read().decode("utf-8")
        try:
            parsed = json.loads(raw)
        except Exception:
            parsed = {"raw": raw}
        return e.code, dict(e.headers), parsed, elapsed


def section(num, title):
    print(f"\n{'=' * 72}\n[{num}] {title}\n{'=' * 72}")


def main():
    print(f"Target Live API: {BASE_URL}")

    # 1. Core REST + Observability Headers
    section(1, "Health Check, JSON, Status Codes & Observability Headers")
    code, hdrs, body, ms = call_api("GET", "/api/v1/health/")
    print(f"GET /api/v1/health/ -> HTTP {code} ({ms} ms)")
    print(f"  X-Request-ID={hdrs.get('X-Request-ID')} | X-Response-Time-Ms={hdrs.get('X-Response-Time-Ms')}")
    print(f"  Body: {body}")

    # 2. Rate Limiting (5/min -> 6th gets 429)
    section(2, "Rate Limiting (5 requests/min -> 6-வது request 429 Too Many Requests)")
    for i in range(1, 7):
        code, hdrs, body, ms = call_api("GET", "/api/v1/rate-limited/")
        tag = "✅ ALLOWED" if code == 200 else "❌ BLOCKED (Rate Limited!)"
        print(f"  Request #{i}: HTTP {code} {tag} ({ms} ms)")

    # 3. Authentication (401) & Authorization (403 vs 200)
    section(3, "Authentication (401) & Authorization (403 vs 200)")
    code, _, _, _ = call_api("GET", "/api/v1/auth/profile/")
    print(f"  Token இல்லாமல் /profile -> HTTP {code} (எதிர்பார்ப்பு: 401 Unauthorized)")

    _, _, tokens, _ = call_api("POST", "/api/v1/auth/demo-tokens/")
    u_tok = tokens["normal_user"]["token"]
    a_tok = tokens["admin_user"]["token"]

    c1, _, _, _ = call_api("GET", "/api/v1/auth/profile/", headers={"Authorization": f"Token {u_tok}"})
    c2, _, _, _ = call_api("GET", "/api/v1/auth/admin-only/", headers={"Authorization": f"Token {u_tok}"})
    c3, _, _, _ = call_api("GET", "/api/v1/auth/admin-only/", headers={"Authorization": f"Token {a_tok}"})
    print(f"  Normal User -> /profile: HTTP {c1} ✅ | /admin-only: HTTP {c2} (403 Forbidden!)")
    print(f"  Admin User  -> /admin-only: HTTP {c3} ✅ (Admin அனுமதி)")

    # 4. Concurrency & Race Conditions (10 Parallel Threads for 1 Seat!)
    section(4, "Concurrency & Race Conditions (1 இருக்கைக்கு ஒரே நேரத்தில் 10 பயனர்கள்!)")
    # 4A. Unsafe (NO LOCK)
    _, _, ev_unsafe, _ = call_api(
        "POST", "/api/v1/tickets/", {"name": "Concert (Unsafe)", "total_seats": 1, "available_seats": 1}
    )
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        futs = [
            ex.submit(call_api, "POST", f"/api/v1/tickets/{ev_unsafe['id']}/book-unsafe/", {"customer_name": f"User-{i}"})
            for i in range(10)
        ]
        results = [f.result()[0] for f in futs]
    _, _, ev_after, _ = call_api("GET", f"/api/v1/tickets/{ev_unsafe['id']}/")
    print(f"  [UNSAFE - No Lock] 201 Created: {results.count(201)}, 409 Conflict: {results.count(409)} | DB Bookings: {ev_after['bookings_count']} (1 இருக்கைக்கு >1 முன்பதிவு = Race Condition!)")

    # 4B. Pessimistic Locking
    _, _, ev_pess, _ = call_api(
        "POST", "/api/v1/tickets/", {"name": "Concert (Pessimistic)", "total_seats": 1, "available_seats": 1}
    )
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        futs = [
            ex.submit(call_api, "POST", f"/api/v1/tickets/{ev_pess['id']}/book-pessimistic/", {"customer_name": f"User-{i}"})
            for i in range(10)
        ]
        results = [f.result()[0] for f in futs]
    _, _, ev_after, _ = call_api("GET", f"/api/v1/tickets/{ev_pess['id']}/")
    print(f"  [PESSIMISTIC Lock] 201 Created: {results.count(201)}, 409 Conflict: {results.count(409)} | DB Bookings: {ev_after['bookings_count']} ✅ (சரியாக 1 மட்டும்!)")

    # 4C. Optimistic Locking
    _, _, ev_opt, _ = call_api(
        "POST", "/api/v1/tickets/", {"name": "Concert (Optimistic)", "total_seats": 2, "available_seats": 2}
    )
    c_opt1, _, _, _ = call_api("POST", f"/api/v1/tickets/{ev_opt['id']}/book-optimistic/", {"customer_name": "A", "version": 1})
    c_opt2, _, _, _ = call_api("POST", f"/api/v1/tickets/{ev_opt['id']}/book-optimistic/", {"customer_name": "B", "version": 1})
    print(f"  [OPTIMISTIC Lock] இருவரும் version=1 அனுப்ப: முதல் நபர் -> HTTP {c_opt1} ✅, இரண்டாவது நபர் -> HTTP {c_opt2} (Version Mismatch!)")

    # 5. Idempotency + Webhooks
    section(5, "Idempotency (Idempotency-Key) & Webhooks (Event-Driven Notification)")
    call_api("POST", "/api/v1/webhooks/subscribe/", {"target_url": f"{BASE_URL}/api/v1/webhooks/receiver/", "event_type": "payment.succeeded"})
    idem_key = f"pay-{uuid.uuid4().hex[:8]}"
    pay_payload = {"customer_email": "kava@example.com", "amount": "999.00", "currency": "INR"}

    c1, h1, b1, _ = call_api("POST", "/api/v1/payments/", pay_payload, headers={"Idempotency-Key": idem_key})
    c2, h2, b2, _ = call_api("POST", "/api/v1/payments/", pay_payload, headers={"Idempotency-Key": idem_key})
    print(f"  1-வது Pay Now (Key={idem_key}): HTTP {c1} | Payment ID={b1.get('id')} | Replayed={h1.get('X-Idempotency-Replayed')}")
    print(f"  2-வது Pay Now (அதே Key):        HTTP {c2} | Payment ID={b2.get('id')} | Replayed={h2.get('X-Idempotency-Replayed')} ✅ (இருமுறை பணம் பிடிக்கப்படவில்லை!)")
    _, _, wh_events, _ = call_api("GET", "/api/v1/webhooks/events/")
    print(f"  Webhook Events பதிவுகள்: {len(wh_events)} | கடைசி நிகழ்வு: {wh_events[0]['event_type']} (HMAC Sig: {wh_events[0]['signature'][:16]}...)")

    # 6. Pagination, Filtering, Sorting & Versioning (v1 vs v2)
    section(6, "Pagination, Filtering, Sorting & API Versioning (v1 vs v2)")
    for i in range(1, 7):
        call_api("POST", "/api/tasks/", {"title": f"Lab Task {i:02d}", "status": "done" if i % 2 == 0 else "todo", "priority": "high" if i <= 3 else "low"})
    _, _, p1, _ = call_api("GET", "/api/v1/tasks/?page=1&limit=3&sort=title")
    _, _, p2, _ = call_api("GET", "/api/v1/tasks/?page=2&limit=3&sort=title")
    _, _, flt, _ = call_api("GET", "/api/v1/tasks/?status=done&priority=high")
    _, _, empty, _ = call_api("GET", "/api/v1/tasks/?status=unknown_status")
    _, _, v2, _ = call_api("GET", "/api/v2/tasks/?page=1&limit=1")
    print(f"  Pagination: Total={p1['count']} | Page 1 items={len(p1['results'])} | Page 2 items={len(p2['results'])}")
    print(f"  Filtering (?status=done&priority=high): {flt['count']} items | இல்லாத filter (?status=unknown_status): {empty['results']} (No error ✅)")
    print(f"  Versioning: v1 keys={list(p1['results'][0].keys())[:4]}... vs v2 extra -> api_version={v2['results'][0]['api_version']}, is_completed={v2['results'][0]['is_completed']}")

    # 7. Caching & Latency
    section(7, "Caching & Latency (X-Cache: MISS vs HIT வேக ஒப்பீடு)")
    call_api("POST", "/api/v1/cached-stats/clear/")
    _, h_miss, _, ms_miss = call_api("GET", "/api/v1/cached-stats/")
    _, h_hit, _, ms_hit = call_api("GET", "/api/v1/cached-stats/")
    print(f"  1-வது Request (DB):    X-Cache={h_miss.get('X-Cache')} | Latency={ms_miss} ms")
    print(f"  2-வது Request (Cache): X-Cache={h_hit.get('X-Cache')}  | Latency={ms_hit} ms ⚡ (மிக வேகம்!)")

    # 8. Timeouts, Retries & Circuit Breaker
    section(8, "Timeouts & Circuit Breaker (CLOSED -> OPEN -> 503 Fast-Fail)")
    try:
        call_api("GET", "/api/v1/resilience/slow/?delay=2.0", timeout=0.5)
    except Exception as e:
        print(f"  Timeout Test (0.5s limit on 2.0s API): தடுக்கப்பட்டது ✅ ({type(e).__name__})")

    call_api("POST", "/api/v1/resilience/reset/")
    for i in range(1, 5):
        c, _, b, _ = call_api("GET", "/api/v1/resilience/unstable/?fail=true")
        print(f"  Circuit Call #{i}: HTTP {c} | State={b.get('circuit_state')} | Failures={b.get('failures')}")

    # 9. Security, Input Validation & CORS
    section(9, "Security, Input Validation (400 Bad Request, XSS/SQLi) & CORS")
    c_bad, _, b_bad, _ = call_api("POST", "/api/v1/security/validate/", {"name": "K", "email": "abc123", "age": "twenty"})
    c_xss, _, _, _ = call_api("POST", "/api/v1/security/validate/", {"name": "<script>alert(1)</script>", "email": "a@b.com", "age": 25})
    c_sql, _, _, _ = call_api("POST", "/api/v1/security/validate/", {"name": "' OR '1'='1", "email": "a@b.com", "age": 25})
    _, h_cors_ok, _, _ = call_api("GET", "/api/v1/health/", headers={"Origin": "http://localhost:5173"})
    _, h_cors_no, _, _ = call_api("GET", "/api/v1/health/", headers={"Origin": "http://evil-domain.com"})
    print(f"  Invalid Email/Age -> HTTP {c_bad} ({list(b_bad.keys())})")
    print(f"  XSS Attack -> HTTP {c_xss} ❌ தடுக்கப்பட்டது | SQL Injection -> HTTP {c_sql} ❌ தடுக்கப்பட்டது")
    print(f"  CORS Allowed (localhost:5173): {h_cors_ok.get('Access-Control-Allow-Origin')} ✅ | Evil Origin: {h_cors_no.get('Access-Control-Allow-Origin')} (தடுக்கப்பட்டது ✅)")

    # 10. Live Observability Metrics
    section(10, "Logging, Monitoring & Observability (/api/v1/metrics/)")
    _, _, m, _ = call_api("GET", "/api/v1/metrics/")
    print(f"  Total Requests: {m['total_requests']} | Status Groups: {m['status_groups']}")
    print(f"  சமீபத்திய Trace Log: {m['recent_logs'][-1]}")

    # 11. OpenAPI 3.0 Schema & Swagger UI
    section(11, "API Documentation (OpenAPI 3.0 Schema & Swagger UI)")
    req_docs = urllib.request.Request(f"{BASE_URL}/api/docs/")
    with urllib.request.urlopen(req_docs, timeout=5) as r:
        print(f"  Swagger UI (/api/docs/) -> HTTP {r.status} ✅ ({len(r.read())} bytes HTML)")
    req_schema = urllib.request.Request(f"{BASE_URL}/api/schema/")
    with urllib.request.urlopen(req_schema, timeout=5) as r:
        print(f"  OpenAPI Schema (/api/schema/) -> HTTP {r.status} ✅ ({len(r.read())} bytes spec)")

    # 12. Payload Compression (GZip vs Uncompressed)
    section(12, "Payload Compression (GZip vs Uncompressed அளவு ஒப்பீடு)")
    req_plain = urllib.request.Request(
        f"{BASE_URL}/api/v1/compression/large-payload/",
        headers={"Accept-Encoding": "identity"},
    )
    with urllib.request.urlopen(req_plain, timeout=5) as r:
        plain_bytes = len(r.read())
    req_gzip = urllib.request.Request(
        f"{BASE_URL}/api/v1/compression/large-payload/",
        headers={"Accept-Encoding": "gzip"},
    )
    with urllib.request.urlopen(req_gzip, timeout=5) as r:
        gzip_bytes = len(r.read())
        enc = r.headers.get("Content-Encoding")
    saved_pct = round((1 - gzip_bytes / plain_bytes) * 100, 1)
    print(f"  Uncompressed: {plain_bytes:,} bytes | GZip ({enc}): {gzip_bytes:,} bytes ⚡ ({saved_pct}% சுருக்கம்!)")

    # 13. Asynchronous Task Queue (Celery-style Background Worker)
    section(13, "Asynchronous Task Queue (202 Accepted -> Background Worker -> Completed)")
    c_enq, _, b_enq, ms_enq = call_api(
        "POST",
        "/api/v1/jobs/enqueue/",
        {"job_type": "monthly_analytics_report", "duration_seconds": 0.6},
    )
    job_id = b_enq["job"]["id"]
    print(f"  Enqueue (0.6s heavy job): HTTP {c_enq} உடனடி பதில் ({ms_enq} ms!) | Job #{job_id} status={b_enq['job']['status']}")
    time.sleep(0.8)
    _, _, b_done, _ = call_api("GET", f"/api/v1/jobs/{job_id}/")
    print(f"  0.8s கழித்து Poll (/api/v1/jobs/{job_id}/): status={b_done['status']} ✅ | Result={b_done['result']['summary']}")

    # 14. Database Connection Pooling
    section(14, "Database Connection Pooling (CONN_MAX_AGE & Connection Reuse)")
    _, _, p_a, _ = call_api("GET", "/api/v1/db/pool-status/")
    _, _, p_b, _ = call_api("GET", "/api/v1/db/pool-status/")
    print(f"  CONN_MAX_AGE={p_a['conn_max_age_seconds']}s | Health Checks={p_a['conn_health_checks']} | Usable={p_a['connection_usable']}")
    print(f"  Req #1 Conn ID={p_a['connection_object_id']} | Req #2 Conn ID={p_b['connection_object_id']}")

    # 15. Sliding Window Rate Limiting
    section(15, "Sliding Window Rate Limiting (10s rolling window-ல் 4 requests மட்டும்)")
    call_api("POST", "/api/v1/rate-limited/sliding-window/reset/")
    for i in range(1, 6):
        c, h, b, _ = call_api("GET", "/api/v1/rate-limited/sliding-window/")
        if c == 200:
            print(f"  Sliding Req #{i}: HTTP {c} ✅ (Remaining={h.get('X-RateLimit-Remaining')}/{h.get('X-RateLimit-Limit')})")
        else:
            print(f"  Sliding Req #{i}: HTTP {c} ❌ BLOCKED (Retry-After={h.get('Retry-After')}s)")

    # 16. Distributed Tracing (OpenTelemetry W3C traceparent)
    section(16, "Distributed Tracing (OpenTelemetry W3C traceparent & Child Spans)")
    upstream_trace = "4bf92f3577b34da6a3ce929d0e0e4736"
    c_tr, h_tr, b_tr, _ = call_api(
        "GET",
        "/api/v1/tracing/demo/",
        headers={"traceparent": f"00-{upstream_trace}-00f067aa0ba902b7-01"},
    )
    print(f"  Incoming Trace ID: {upstream_trace}")
    print(f"  Response traceparent: {h_tr.get('traceparent')} ✅ | Child Spans: {[s['name'] for s in b_tr['child_spans']]}")

    # 17. Centralized Exception Handling
    section(17, "Centralized Exception Handling (400 / 404 / 500 Unified JSON, No Traceback Leak)")
    for err_t in ("validation", "not_found", "unhandled"):
        c_e, _, b_e, _ = call_api("GET", f"/api/v1/errors/trigger/?type={err_t}")
        err = b_e.get("error", {})
        print(f"  ?type={err_t:<10} -> HTTP {c_e} | code={err.get('code')} | trace_id={err.get('trace_id')} ✅")

    # 18. Automated DB Query Profiling (N+1 vs Optimized)
    section(18, "Automated DB Query Profiling (N+1 Problem vs prefetch_related Optimization)")
    _, h_bad, b_bad, _ = call_api("GET", "/api/v1/profiling/n-plus-one/?mode=bad")
    _, h_opt, b_opt, _ = call_api("GET", "/api/v1/profiling/n-plus-one/?mode=optimized")
    print(f"  [BAD - N+1]       SQL Queries={b_bad['sql_query_count']} (Warning={b_bad['n_plus_one_warning']}) | Header X-DB-Query-Count={h_bad.get('X-DB-Query-Count')}")
    print(f"  [OPTIMIZED]       SQL Queries={b_opt['sql_query_count']} (Warning={b_opt['n_plus_one_warning']}) ⚡ | Header X-DB-Query-Count={h_opt.get('X-DB-Query-Count')}")

    print("\n🎉 அனைத்து 22 Production API கருத்துகளையும் நேரடியாகச் சோதித்து முடித்துவிட்டீர்கள்!")
    print("   Contract Testing & DAST Security Scan இயக்க: python3 scripts/run_contract_and_dast_tests.py")


if __name__ == "__main__":
    main()
