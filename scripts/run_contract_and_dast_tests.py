#!/usr/bin/env python3
"""
Automated API Contract Testing & DAST (Dynamic Application Security Testing) Scanner.
CI/CD மற்றும் Localhost-ல் இயங்கும் நேரடி API மீது:
  Part A: OpenAPI 3.0 API Contract சரிபார்ப்பு
  Part B: DAST பாதுகாப்பு சோதனை (SQLi, XSS, Auth Bypass, CORS, Security Headers, 500 Traceback Leak)

இயக்க:
    python3 scripts/run_contract_and_dast_tests.py http://127.0.0.1:8001
"""
import json
import sys
import urllib.error
import urllib.request

BASE_URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8001"
FAILURES = []


def req(method, path, data=None, headers=None):
    url = f"{BASE_URL}{path}"
    hdrs = {"Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    body_bytes = None
    if data is not None:
        body_bytes = json.dumps(data).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    r = urllib.request.Request(url, data=body_bytes, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(r, timeout=5) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return resp.status, {k.lower(): v for k, v in resp.headers.items()}, raw
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")
        return e.code, {k.lower(): v for k, v in e.headers.items()}, raw


def check(name, condition, detail=""):
    if condition:
        print(f"  ✅ PASS: {name}" + (f" ({detail})" if detail else ""))
    else:
        print(f"  ❌ FAIL: {name}" + (f" ({detail})" if detail else ""))
        FAILURES.append(f"{name}: {detail}")


def run_contract_tests():
    print("\n=== [Part A] API Contract Testing (OpenAPI 3.0 Schema & Response Contracts) ===")
    code, _, raw = req("GET", "/api/schema/?format=json")
    check("OpenAPI 3.0 schema accessible", code == 200, f"HTTP {code}")
    schema = json.loads(raw) if code == 200 else {}
    paths = schema.get("paths", {})

    required_paths = [
        "/api/v1/health/",
        "/api/v1/tasks/",
        "/api/v2/tasks/",
        "/api/v1/payments/",
        "/api/v1/tracing/demo/",
        "/api/v1/profiling/n-plus-one/",
        "/api/v1/errors/trigger/",
    ]
    for p in required_paths:
        check(f"Contract path documented: {p}", p in paths)

    # Response schema contract checks
    code, hdrs, raw = req("GET", "/api/v1/health/")
    body = json.loads(raw)
    check(
        "Health endpoint JSON contract",
        code == 200 and {"status", "service", "database", "cache", "queue"}.issubset(body.keys()),
        f"keys={list(body.keys())}",
    )

    code, _, raw = req("GET", "/api/v1/errors/trigger/?type=validation")
    err_body = json.loads(raw)
    check(
        "Centralized error envelope contract",
        code == 400 and "error" in err_body and {"code", "status", "message", "trace_id"}.issubset(err_body["error"].keys()),
        f"code={err_body.get('error', {}).get('code')}",
    )


def run_dast_security_scan():
    print("\n=== [Part B] Automated DAST Security Scanning ===")

    # 1. Security Headers Audit
    code, hdrs, _ = req("GET", "/api/v1/health/")
    check("Header X-Content-Type-Options=nosniff", hdrs.get("x-content-type-options") == "nosniff")
    check("Header X-Frame-Options=DENY", hdrs.get("x-frame-options") == "DENY")
    check("Header Referrer-Policy present", "referrer-policy" in hdrs)
    check("Header traceparent (W3C OTel) present", "traceparent" in hdrs)

    # 2. SQL Injection Probe
    code, _, _ = req(
        "POST",
        "/api/v1/security/validate/",
        {"name": "' OR '1'='1", "email": "test@example.com", "age": 25},
    )
    check("DAST SQL Injection blocked (400)", code == 400, f"HTTP {code}")

    # 3. XSS Probe
    code, _, _ = req(
        "POST",
        "/api/v1/security/validate/",
        {"name": "<script>alert(1)</script>", "email": "test@example.com", "age": 25},
    )
    check("DAST XSS payload blocked (400)", code == 400, f"HTTP {code}")

    # 4. Unauthenticated Access Probe
    code, _, _ = req("GET", "/api/v1/auth/profile/")
    check("DAST Protected endpoint blocks unauthenticated (401)", code == 401, f"HTTP {code}")

    # 5. Malicious CORS Origin Probe
    _, hdrs, _ = req("GET", "/api/v1/health/", headers={"Origin": "https://attacker.evil"})
    check(
        "DAST Untrusted CORS origin rejected",
        "access-control-allow-origin" not in hdrs,
        f"ACAO={hdrs.get('access-control-allow-origin')}",
    )

    # 6. Stack Trace / Information Leakage Probe on 500
    code, _, raw = req("GET", "/api/v1/errors/trigger/?type=unhandled")
    check(
        "DAST 500 error never leaks Python traceback",
        code == 500 and "Traceback" not in raw and "RuntimeError" not in raw,
        f"HTTP {code}",
    )


if __name__ == "__main__":
    print(f"Running Contract + DAST Security Suite against: {BASE_URL}")
    run_contract_tests()
    run_dast_security_scan()
    print("\n" + "=" * 68)
    if FAILURES:
        print(f"❌ FAILED {len(FAILURES)} check(s): {FAILURES}")
        sys.exit(1)
    print("🛡️ ALL API CONTRACT & DAST SECURITY CHECKS PASSED ✅")
