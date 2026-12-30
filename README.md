# Django REST API — Full Production Concepts Lab (Ubuntu WSL + GitHub Actions CI)

Django மற்றும் Django REST Framework (DRF) கொண்டு உருவாக்கப்பட்ட **முழுமையான Production API சோதனைக் கூடம் (Interactive Hands-On Lab)**.

## இதில் நீங்கள் நேரடியாக அனுபவித்துச் சோதிக்கக்கூடிய 12 API கருத்துகள்

| # | கருத்து (Concept) | Endpoint | எதைக் கவனிக்க வேண்டும் (Observe) |
| --- | --- | --- | --- |
| 1 | **Core REST, Headers & Status Codes** | `GET /api/v1/health/` & `/api/tasks/` | `200`, `201`, `204`, `X-Request-ID`, `X-Response-Time-Ms` |
| 2 | **Rate Limiting** | `GET /api/v1/rate-limited/` | முதல் 5 requests → `200 OK`; 6-வது request → `429 Too Many Requests` |
| 3 | **Auth & Authorization** | `POST /api/v1/auth/demo-tokens/`, `/profile/`, `/admin-only/` | Token இல்லை → `401`; சாதாரண பயனர் → `403`; Admin → `200` |
| 4 | **Concurrency (Race Condition vs Locking)** | `/api/v1/tickets/{id}/book-unsafe/`, `book-pessimistic/`, `book-optimistic/` | Unsafe-ல் double-booking; Pessimistic/Optimistic-ல் `409 Conflict` |
| 5 | **Idempotency** | `POST /api/v1/payments/` + `Idempotency-Key` header | முதல் முறை `201` (`Replayed: false`); மீண்டும் அதே key → `200` (`Replayed: true`), நகல் இல்லை |
| 6 | **Pagination, Filtering & Sorting** | `GET /api/v1/tasks/?page=1&limit=5&status=done&sort=title` | பக்கப் பிரிப்பு, வடிகட்டல், வரிசைப்படுத்தல், இல்லாத filter → `[]` |
| 7 | **API Versioning** | `GET /api/v1/tasks/` vs `GET /api/v2/tasks/` | v1 பழைய வடிவம் பாதிக்கப்படாமல் v2 புதிய fields (`api_version`, `is_completed`, `summary`) |
| 8 | **Caching & Latency** | `GET /api/v1/cached-stats/` | 1-வது request → `X-Cache: MISS` (~250ms); 2-வது → `X-Cache: HIT` (~2ms) |
| 9 | **Timeouts & Circuit Breaker** | `/api/v1/resilience/slow/?delay=2`, `/unstable/?fail=true` | 3 தொடர் `502` தோல்விகளுக்குப் பிறகு Circuit `OPEN` → உடனடி `503` |
| 10 | **Security, Input Validation & CORS** | `POST /api/v1/security/validate/` + `Origin` header | தவறான email/age, XSS, SQLi → `400 Bad Request`; அனுமதிக்கப்படாத CORS தடுப்பு |
| 11 | **Observability & Metrics** | `GET /api/v1/metrics/` | Total requests, `2xx`/`4xx`/`5xx`, average latency, trace logs |
| 12 | **Webhooks (Event-Driven)** | `/api/v1/webhooks/subscribe/`, `/events/` | Payment வெற்றியடைந்தவுடன் HMAC signature-உடன் தானியங்கி Webhook நிகழ்வு |
| 13 | **API Documentation (Swagger & ReDoc)** | `GET /api/docs/`, `/api/redoc/`, `/api/schema/` | OpenAPI 3.0 விவரக்குறிப்பு & உலாவியில் நேரடியாகச் சோதிக்கும் Swagger UI |
| 14 | **Payload Compression (GZip)** | `GET /api/v1/compression/large-payload/` | `Accept-Encoding: gzip` மூலம் ~40KB JSON → ~1.5KB (**95%+ சுருக்கம்!**) |
| 15 | **Async Task Queue (Celery-style)** | `POST /api/v1/jobs/enqueue/`, `GET /api/v1/jobs/{id}/` | உடனே `202 Accepted` பதில்; பின்னணி worker முடித்தபின் `completed` |
| 16 | **DB Connection Pooling** | `GET /api/v1/db/pool-status/` | `CONN_MAX_AGE=60`, `CONN_HEALTH_CHECKS=True`, Connection மறுபயன்பாடு |
| 17 | **Sliding Window Rate Limiting** | `GET /api/v1/rate-limited/sliding-window/` | 10 வினாடி rolling window-ல் 4 requests; 5-வது `429` + `Retry-After` |
| 18 | **Distributed Tracing (OpenTelemetry)** | `GET /api/v1/tracing/demo/`, `/api/v1/tracing/traces/` | W3C `traceparent` தொடர்ச்சி + Parent-Child Spans பதிவு |
| 19 | **Centralized Exception Handling** | `GET /api/v1/errors/trigger/?type=validation\|not_found\|unhandled` | அனைத்து பிழைகளும் ஒரே JSON வடிவம் (`code`, `trace_id`); 500 traceback கசியாது |
| 20 | **Automated DB Query Profiling** | `GET /api/v1/profiling/n-plus-one/?mode=bad\|optimized` | `X-DB-Query-Count` மூலம் N+1 (6+ queries) vs `prefetch_related` (2 queries) |
| 21 | **API Contract Testing** | `python3 scripts/run_contract_and_dast_tests.py` | OpenAPI 3.0 Schema & JSON Contract சரிபார்ப்பு (CI-ல் தானியங்கி) |
| 22 | **Automated DAST Security Scan** | `python3 scripts/run_contract_and_dast_tests.py` | SQLi, XSS, Auth Bypass, CORS, Security Headers & 500 Leak சோதனை (CI-ல் தானியங்கி) |

## Docker Compose Production Stack (7 Services: Nginx + Gunicorn + PostgreSQL + Redis + Celery + Prometheus + Grafana)

Docker Desktop-ஐத் திறந்த பிறகு, ஒரே கட்டளையில் முழு Production அமைப்பையும் இயக்கலாம்:

```bash
docker compose up --build
```

இதில் 7 container-கள் ஒன்றாக இயங்கும்:
- **`nginx`** (`nginx:1.27-alpine`): Reverse Proxy → `http://127.0.0.1:8080` (`X-Proxy-By: Nginx-Reverse-Proxy`)
- **`web`** (`Gunicorn` + Django): `http://127.0.0.1:8002` (Prometheus scrape endpoint: `/metrics`)
- **`db`** (`postgres:16-alpine`): PostgreSQL 16 + Connection Pooling (`CONN_MAX_AGE=60`)
- **`redis`** (`redis:7-alpine`): Redis Cache + Rate Limit Store + Celery Broker
- **`celery_worker`**: Redis Queue-ல் இருந்து பின்னணிப் பணிகளை (Async Jobs) இயக்கும் Worker
- **`prometheus`** (`prom/prometheus`): `http://127.0.0.1:9090` (Targets: `/targets` — `django-rest-api` = **UP**)
- **`grafana`** (`grafana/grafana`): `http://127.0.0.1:3001` (Login: `admin` / `admin` — Prometheus DataSource & Live Dashboard தானாக இணைக்கப்பட்டிருக்கும்!)

### 3-படி சரிபார்ப்பு (Nginx → Prometheus → Grafana):
1. **Nginx வழியாக API சோதிக்க:** `curl -i http://127.0.0.1:8080/api/v1/health/` (Header-ல் `X-Proxy-By: Nginx-Reverse-Proxy` வரும்)
2. **Prometheus Targets பார்க்க:** http://127.0.0.1:9090/targets → `django-rest-api` = **UP**; Graph-ல் `django_api_requests_total` இயக்கவும்
3. **Grafana Dashboard பார்க்க:** http://127.0.0.1:3001 (`admin`/`admin`) → **Production API Lab → Django REST API — Live Observability Dashboard**

அல்லது மூன்றையும் ஒரே கட்டளையில் தானாகச் சரிபார்க்க:

```bash
python3 scripts/verify_nginx_prometheus_grafana.py
```

நிறுத்த:

```bash
docker compose down
```

## Ubuntu WSL-ல் நேரடியாக இயக்குவது எப்படி? (SQLite Quick Mode)

```bash
cd ~/django-rest-api
source ~/.venvs/django-rest-api/bin/activate
python manage.py migrate
python manage.py runserver 0.0.0.0:8001
```

### அனைத்து 12 கருத்துகளையும் ஒரே கட்டளையில் நேரடியாகச் சோதிக்க:

```bash
python3 scripts/experience_all_concepts.py http://127.0.0.1:8001
```

### தானியங்கி சோதனைகள் (Unit + API Tests)

```bash
python manage.py test -v 2
```
