#!/usr/bin/env python3
"""
Nginx Reverse Proxy + Prometheus + Grafana முழுச் சரிபார்ப்புக் கருவி!
docker compose up --build இயக்கிய பிறகு இந்த script-ஐ இயக்கினால்
மூன்று அடுக்குகளும் (Nginx -> Prometheus -> Grafana) சரியாக வேலை செய்கிறதா என்பதை உறுதிசெய்யும்.

இயக்க:
    python3 scripts/verify_nginx_prometheus_grafana.py
"""
import base64
import json
import sys
import urllib.error
import urllib.request

NGINX_URL = "http://127.0.0.1:8080"
PROM_URL = "http://127.0.0.1:9090"
GRAFANA_URL = "http://127.0.0.1:3001"
GRAFANA_AUTH = base64.b64encode(b"admin:admin").decode("ascii")


def fetch(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, timeout=5) as resp:
        return resp.status, {k.lower(): v for k, v in resp.headers.items()}, resp.read().decode("utf-8")


def main():
    failures = []

    print("\n=== [1] Nginx Reverse Proxy சோதனை (http://127.0.0.1:8080) ===")
    try:
        code, hdrs, raw = fetch(f"{NGINX_URL}/api/v1/health/")
        body = json.loads(raw)
        proxy_hdr = hdrs.get("x-proxy-by")
        print(f"  GET {NGINX_URL}/api/v1/health/ -> HTTP {code}")
        print(f"  X-Proxy-By={proxy_hdr} | X-Trace-ID={hdrs.get('x-trace-id')} | DB={body.get('database')} | Cache={body.get('cache')}")
        if code != 200 or proxy_hdr != "Nginx-Reverse-Proxy":
            failures.append("Nginx proxy header/status mismatch")
        else:
            print("  ✅ PASS: Nginx Reverse Proxy வழியாக API & Headers சரியாகச் செல்கின்றன!")
    except Exception as exc:
        failures.append(f"Nginx unreachable: {exc}")
        print(f"  ❌ FAIL: {exc}")

    print("\n=== [2] Prometheus Targets & Metrics சோதனை (http://127.0.0.1:9090) ===")
    try:
        _, _, raw = fetch(f"{PROM_URL}/api/v1/targets")
        targets = json.loads(raw)["data"]["activeTargets"]
        django_targets = [t for t in targets if t["labels"].get("job") == "django-rest-api"]
        up = bool(django_targets and django_targets[0]["health"] == "up")
        print(f"  Target 'django-rest-api' health: {django_targets[0]['health'] if django_targets else 'MISSING'}")

        _, _, q_raw = fetch(f"{PROM_URL}/api/v1/query?query=django_api_up")
        q_res = json.loads(q_raw)["data"]["result"]
        print(f"  PromQL 'django_api_up' result count: {len(q_res)}")
        if up and len(q_res) > 0:
            print("  ✅ PASS: Prometheus target UP & metrics சேகரிக்கப்படுகின்றன!")
        else:
            failures.append("Prometheus django-rest-api target not UP")
    except Exception as exc:
        failures.append(f"Prometheus unreachable: {exc}")
        print(f"  ❌ FAIL: {exc}")

    print("\n=== [3] Grafana DataSource & Live Dashboard சோதனை (http://127.0.0.1:3001) ===")
    try:
        auth_hdr = {"Authorization": f"Basic {GRAFANA_AUTH}"}
        _, _, ds_raw = fetch(f"{GRAFANA_URL}/api/datasources", headers=auth_hdr)
        datasources = json.loads(ds_raw)
        has_prom = any(d.get("type") == "prometheus" for d in datasources)

        _, _, db_raw = fetch(f"{GRAFANA_URL}/api/search?query=Django", headers=auth_hdr)
        dashboards = json.loads(db_raw)
        has_dash = any(d.get("uid") == "django-rest-api-live" for d in dashboards)

        print(f"  Prometheus DataSource இணைப்பு: {has_prom} | Auto-Provisioned Dashboard: {has_dash}")
        if has_prom and has_dash:
            print("  ✅ PASS: Grafana + Prometheus DataSource + Live Dashboard தயார் நிலையில் உள்ளன!")
        else:
            failures.append("Grafana datasource or dashboard missing")
    except Exception as exc:
        failures.append(f"Grafana unreachable: {exc}")
        print(f"  ❌ FAIL: {exc}")

    print("\n" + "=" * 68)
    if failures:
        print(f"❌ சில சோதனைகள் தோல்வி: {failures}")
        sys.exit(1)
    print("🎉 Nginx + Prometheus + Grafana அனைத்தும் 100% சரியாக இயங்குகின்றன ✅")


if __name__ == "__main__":
    main()
