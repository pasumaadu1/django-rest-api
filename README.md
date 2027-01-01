# Django REST API — Full-Stack Production, Observability & Zero-Trust Security Lab

Django 5 + Django REST Framework (DRF) கொண்டு உருவாக்கப்பட்ட முழுமையான **Enterprise Production API & DevSecOps சோதனைக் கூடம்** — **7-Service Docker Compose Stack**, **22+ Production API கருத்துகள்**, **3-Phase Zero-Trust Security**, மற்றும் **4-Job GitHub Actions CI/CD Pipeline** அனைத்தையும் உள்ளடக்கியது.

---

## System Architecture

```mermaid
flowchart LR
    Client["Client / Browser / curl"] --> Nginx["Nginx Reverse Proxy (:8080)"]
    Nginx --> Web["Django + Gunicorn (:8000 / :8002)"]
    Web --> PG["PostgreSQL 16 (:5432 / :5433)"]
    Web --> Redis["Redis 7 Cache & Broker (:6379)"]
    Redis --> Celery["Celery Worker (Async Jobs)"]
    Celery --> PG
    Prom["Prometheus (:9090)"] -->|Scrape /metrics every 5s| Web
    Grafana["Grafana (:3001)"] -->|PromQL| Prom
```

---

## Project Structure (கோப்பு அமைப்பு)

```text
django-rest-api/
├── .github/workflows/ci.yml           # 4-Job CI/CD + DevSecOps (Bandit, pip-audit, DAST, Postgres+Redis)
├── compose.yaml                       # 7-Service Docker Compose orchestration file
├── Dockerfile                         # Custom Python 3.12 + Gunicorn image (web & celery_worker)
├── .env.example                       # Sample environment variables (USE_HTTPS, POSTGRES_SSLMODE, Keys)
├── requirements.txt                   # CVE-patched production Python dependencies
├── manage.py                          # Django CLI entry point
├── config/
│   ├── settings.py                    # Dual-mode (Docker Postgres/Redis/Celery & WSL SQLite) + Zero-Trust config
│   ├── urls.py                        # /api/, /api/docs/ (Swagger), /api/redoc/, /api/schema/, /metrics
│   ├── celery.py                      # Celery app configuration
│   └── wsgi.py / asgi.py              # Production WSGI / ASGI gateways
├── tasks/
│   ├── models.py                      # Task (+owner), TicketEvent, Booking, Payment, AsyncJob, CustomerPIIVault, AuditLog
│   ├── views.py                       # All 22+ Production API & Zero-Trust endpoints
│   ├── serializers.py                 # v1/v2 serializers, strict XSS/SQLi input validation
│   ├── permissions.py                 # IsOwnerOrAdmin (Object-Level) & HasRequiredScope (RBAC)
│   ├── crypto.py                      # EncryptedTextField (Fernet AES Field-Level PII Encryption)
│   ├── signals.py                     # Automatic DB Audit Logging (CREATE/UPDATE/DELETE)
│   ├── middleware.py                  # OpenTelemetry W3C Tracing, DB Query Profiler, Prometheus, CSP & CORS
│   ├── exceptions.py                  # Centralized Unified JSON Exception Handler (no 500 traceback leak)
│   ├── tasks.py                       # Celery @shared_task (execute_async_job)
│   └── tests.py                       # 27 automated Unit + API + Security tests
├── nginx/default.conf                 # Nginx Reverse Proxy config (X-Proxy-By header, GZip, timeouts)
├── monitoring/
│   ├── prometheus/prometheus.yml      # Prometheus 5s scrape config
│   └── grafana/                       # Auto-provisioned Prometheus DataSource + 5-Panel Live Dashboard
└── scripts/
    ├── experience_all_concepts.py     # Single-command live walkthrough of all 22 API concepts
    ├── run_contract_and_dast_tests.py # OpenAPI 3.0 Contract Testing + Automated DAST Security Scanner
    └── verify_nginx_prometheus_grafana.py # End-to-end Nginx -> Prometheus -> Grafana verifier
```

---

## 1. Core & Advanced Production API கருத்துகள் (22 Concepts)

| # | கருத்து (Concept) | Endpoint / கருவி | எதைக் கவனிக்க வேண்டும் (Observe) |
| --- | --- | --- | --- |
| 1 | **Core REST, Headers & Status Codes** | `GET /api/v1/health/`, `/api/tasks/` | `200`, `201`, `204`, `X-Request-ID`, `X-Response-Time-Ms` |
| 2 | **Rate Limiting (Fixed Window)** | `GET /api/v1/rate-limited/` | முதல் 5 requests → `200 OK`; 6-வது → `429 Too Many Requests` |
| 3 | **Auth & Authorization (Token)** | `/api/v1/auth/demo-tokens/`, `/profile/`, `/admin-only/` | Token இல்லை → `401`; User → `403`; Admin → `200` |
| 4 | **Concurrency & Race Conditions** | `/api/v1/tickets/{id}/book-unsafe\|pessimistic\|optimistic/` | Unsafe-ல் double-booking; Pessimistic/Optimistic-ல் `409 Conflict` |
| 5 | **Idempotency** | `POST /api/v1/payments/` + `Idempotency-Key` | முதல் முறை `201` (`Replayed: false`); மீண்டும் அதே key → `200` (`Replayed: true`) |
| 6 | **Pagination, Filtering & Sorting** | `GET /api/v1/tasks/?page=1&limit=5&status=done&sort=title` | பக்கப் பிரிப்பு, வடிகட்டல், வரிசைப்படுத்தல், இல்லாத filter → `[]` |
| 7 | **API Versioning** | `/api/v1/tasks/` vs `/api/v2/tasks/` | v1 உடையாமல் v2 புதிய fields (`api_version`, `is_completed`, `summary`) |
| 8 | **Caching & Latency** | `GET /api/v1/cached-stats/` | 1-வது request → `X-Cache: MISS` (~250ms); 2-வது → `X-Cache: HIT` (~2ms) |
| 9 | **Timeouts & Circuit Breaker** | `/api/v1/resilience/slow/?delay=2`, `/unstable/?fail=true` | 3 தொடர் `502` தோல்விகளுக்குப் பின் Circuit `OPEN` → உடனடி `503` |
| 10 | **Input Validation, XSS/SQLi & CORS** | `POST /api/v1/security/validate/` + `Origin` | தவறான email/age, `<script>`, `' OR '1'='1` → `400`; Evil CORS தடுப்பு |
| 11 | **Observability & Live Metrics** | `GET /api/v1/metrics/`, `GET /metrics` | JSON metrics + Prometheus exposition format (`django_api_requests_total`) |
| 12 | **Webhooks (Event-Driven)** | `/api/v1/webhooks/subscribe/`, `/events/` | Payment வெற்றியடைந்தவுடன் HMAC-SHA256 signature-உடன் தானியங்கி நிகழ்வு |
| 13 | **OpenAPI 3.0 & Swagger UI** | `/api/docs/`, `/api/redoc/`, `/api/schema/` | Interactive Swagger UI & ReDoc |
| 14 | **Payload Compression (GZip)** | `GET /api/v1/compression/large-payload/` | ~50KB JSON → ~2.2KB (**95.5% சுருக்கம்!**) |
| 15 | **Async Task Queue (Celery + Redis)** | `POST /api/v1/jobs/enqueue/`, `GET /api/v1/jobs/{id}/` | உடனே `202 Accepted`; Celery Worker முடித்தபின் `completed` |
| 16 | **DB Connection Pooling** | `GET /api/v1/db/pool-status/` | `CONN_MAX_AGE=60`, `CONN_HEALTH_CHECKS=True`, connection reuse |
| 17 | **Sliding Window Rate Limiting** | `GET /api/v1/rate-limited/sliding-window/` | 10s rolling window-ல் 4 requests; 5-வது `429` + `Retry-After` |
| 18 | **Distributed Tracing (OpenTelemetry)** | `GET /api/v1/tracing/demo/`, `/api/v1/tracing/traces/` | W3C `traceparent` தொடர்ச்சி + Parent-Child Spans |
| 19 | **Centralized Exception Handling** | `GET /api/v1/errors/trigger/?type=validation\|not_found\|unhandled` | Unified JSON error envelope (`code`, `trace_id`); 500 traceback கசியாது |
| 20 | **Automated DB Query Profiling** | `GET /api/v1/profiling/n-plus-one/?mode=bad\|optimized` | `X-DB-Query-Count`: N+1 (6+ queries) vs `prefetch_related` (2 queries) |
| 21 | **API Contract Testing** | `scripts/run_contract_and_dast_tests.py` | OpenAPI 3.0 schema & response contract checks |
| 22 | **Automated DAST Security Scan** | `scripts/run_contract_and_dast_tests.py` | SQLi, XSS, Auth, CORS, Security Headers & 500 leak audit |

---

## 2. 3-Phase Zero-Trust Security Architecture

| கட்டம் (Phase) | பாதுகாப்பு அம்சம் | Endpoint / அமைப்பு |
| --- | --- | --- |
| **Phase 1: Auth & Access Control** | Stateless JWT (`simplejwt`, **0 DB queries**), Custom RBAC Scopes (`HasRequiredScope`), Object-Level Row Security (`IsOwnerOrAdmin`) | `POST /api/v1/auth/jwt/demo/`, `GET /api/v1/auth/jwt/verify-stateless/`, `GET /api/v1/auth/scoped/audit-report/`, `/api/v1/secure/tasks/` |
| **Phase 2: Data & Audit Security** | **Argon2** Password Hashing, **Fernet AES** Field-Level PII Encryption (`EncryptedTextField`), Automatic DB **Audit Logging** (`AuditLog`) | `POST /api/v1/security/pii-vault/`, `GET /api/v1/audit-logs/` |
| **Phase 3: DevSecOps & Prod Hardening** | Environment-gated `USE_HTTPS=True` (SSL Redirect, HSTS, Secure Cookies), `POSTGRES_SSLMODE=verify-full`, `CSP` header, Strict `SECRET_KEY`, CI-ல் **Bandit SAST + pip-audit CVE + `check --deploy`** | `config/settings.py`, `.github/workflows/ci.yml` |

---

## 3. Docker Compose Production Stack (7 Services)

Docker Desktop-ஐத் திறந்த பிறகு, ஒரே கட்டளையில் 7 container-களையும் இயக்கலாம்:

```bash
docker compose up -d --build
```

| Service | Container | Host Port | பங்கு |
| --- | --- | --- | --- |
| `nginx` | `django_api_nginx` | `8080` | Reverse Proxy (`http://127.0.0.1:8080/api/docs/`) |
| `web` | `django_api_web` | `8002` | Django + Gunicorn WSGI Server + `/metrics` |
| `db` | `django_api_postgres` | `5433` | PostgreSQL 16 + `postgres_data` volume |
| `redis` | `django_api_redis` | `6379` | Redis 7 Cache + Celery Broker |
| `celery_worker` | `django_api_celery` | — | Celery Async Background Worker |
| `prometheus` | `django_api_prometheus` | `9090` | Metrics Scraper (`http://127.0.0.1:9090/targets`) |
| `grafana` | `django_api_grafana` | `3001` | Live Dashboard (`http://127.0.0.1:3001`, `admin`/`admin`) |

### சரிபார்ப்புக் கட்டளைகள் (Verification Scripts)

```bash
# 1. Nginx + Prometheus + Grafana 3-அடுக்கு சரிபார்ப்பு:
python3 scripts/verify_nginx_prometheus_grafana.py

# 2. அனைத்து 22 API கருத்துகளையும் நேரடியாகச் சோதிக்க:
python3 scripts/experience_all_concepts.py http://127.0.0.1:8080

# 3. API Contract Testing & DAST Security Scan:
python3 scripts/run_contract_and_dast_tests.py http://127.0.0.1:8080

# 4. Docker stack நிறுத்த:
docker compose down
```

---

## 4. Ubuntu WSL Quick Mode (Docker இல்லாமல்)

```bash
cd ~/django-rest-api
source ~/.venvs/django-rest-api/bin/activate
python manage.py migrate
python manage.py runserver 0.0.0.0:8001
```

அனைத்து **27 தானியங்கி சோதனைகளையும்** இயக்க:

```bash
python manage.py test -v 2
```

---

## 5. GitHub Actions CI/CD Pipeline (4 Automated Jobs)

ஒவ்வொரு `git push` மற்றும் Pull Request-லும் `.github/workflows/ci.yml` 4 தனித்தனி CI Job-களை இயக்கும்:
1. **Local SQLite & Docker Compose Check** (`docker compose config` + 27 tests)
2. **Production Stack (PostgreSQL 16 + Redis 7 + Celery)** (உண்மையான DB & Redis container-கள் மீது 27 tests)
3. **API Contract Testing & DAST Security Scan** (Live Gunicorn சர்வர் மீது 19 checks)
4. **DevSecOps Security Checks** (`bandit` SAST + `pip-audit` 0 CVEs + `python manage.py check --deploy`)
