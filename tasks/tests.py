"""
அனைத்து 12+ Production API கருத்துகளையும் சரிபார்க்கும் தானியங்கி சோதனைகள்:
- CRUD, Health Check, Headers, Status Codes
- Rate Limiting (429 Too Many Requests)
- Authentication (401) & Authorization (403)
- Concurrency (Pessimistic & Optimistic Locking -> 409 Conflict)
- Idempotency (Idempotency-Key -> Replay without duplicate)
- Pagination, Filtering, Sorting & Versioning (v1 vs v2)
- Caching (X-Cache: MISS -> HIT)
- Circuit Breaker (CLOSED -> OPEN -> 503)
- Security, Input Validation (400), XSS/SQLi & CORS
- Observability (X-Request-ID, X-Response-Time-Ms, Metrics)
- Webhooks (Event-driven delivery on Payment)
"""
from django.core.cache import cache
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from .models import AsyncJob, AuditLog, Booking, Payment, Task, TicketEvent, WebhookEventLog
from .views import _circuit_breaker, _sliding_limiter


class HealthAndCoreAPITest(APITestCase):
    """Health check, Observability headers & CRUD சோதனைகள்."""

    def setUp(self):
        self.list_url = reverse("task-list")
        self.task = Task.objects.create(
            title="Setup Ubuntu WSL",
            description="Run Django REST API on Ubuntu WSL",
            status=Task.STATUS_IN_PROGRESS,
            priority=Task.PRIORITY_HIGH,
        )
        self.detail_url = reverse("task-detail", args=[self.task.id])

    def test_health_check_and_observability_headers(self):
        response = self.client.get(reverse("health-check"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "ok")
        self.assertIn("X-Request-ID", response)
        self.assertIn("X-Response-Time-Ms", response)

    def test_task_crud(self):
        # Create
        res = self.client.post(
            self.list_url,
            {"title": "Learn Rate Limiting", "priority": "high"},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        # Retrieve
        res = self.client.get(self.detail_url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        # Patch
        res = self.client.patch(self.detail_url, {"status": "done"}, format="json")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        # Delete
        res = self.client.delete(self.detail_url)
        self.assertEqual(res.status_code, status.HTTP_204_NO_CONTENT)


class RateLimitingAPITest(APITestCase):
    """Rate Limiting: முதல் 5 requests -> 200 OK, 6-வது request -> 429 Too Many Requests."""

    def setUp(self):
        cache.clear()

    def test_rate_limit_blocks_after_five_requests(self):
        url = reverse("v1-rate-limited")
        for i in range(5):
            res = self.client.get(url)
            self.assertEqual(res.status_code, status.HTTP_200_OK, f"Request {i+1} failed")

        # 6-வது request தடுக்கப்பட வேண்டும்!
        blocked = self.client.get(url)
        self.assertEqual(blocked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)


class AuthAndAuthorizationAPITest(APITestCase):
    """Authentication (401) & Authorization (403 vs 200) சோதனைகள்."""

    def test_auth_401_and_403_and_200(self):
        # 1. Token இல்லாமல் -> 401 Unauthorized
        res = self.client.get(reverse("v1-auth-profile"))
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

        # Demo tokens பெறுதல்
        tokens = self.client.post(reverse("v1-demo-tokens")).data
        user_token = tokens["normal_user"]["token"]
        admin_token = tokens["admin_user"]["token"]

        # 2. Normal user token -> profile OK (200), admin-only -> 403 Forbidden
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {user_token}")
        self.assertEqual(
            self.client.get(reverse("v1-auth-profile")).status_code, status.HTTP_200_OK
        )
        self.assertEqual(
            self.client.get(reverse("v1-auth-admin-only")).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # 3. Admin token -> admin-only OK (200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {admin_token}")
        self.assertEqual(
            self.client.get(reverse("v1-auth-admin-only")).status_code,
            status.HTTP_200_OK,
        )


class ConcurrencyLockingAPITest(APITestCase):
    """Pessimistic & Optimistic Locking டிக்கெட் முன்பதிவு சோதனைகள்."""

    def test_pessimistic_locking_prevents_overbooking(self):
        event = TicketEvent.objects.create(
            name="Concert Last Seat", total_seats=1, available_seats=1
        )
        url = reverse("v1-book-pessimistic", args=[event.id])

        first = self.client.post(url, {"customer_name": "Arun"}, format="json")
        second = self.client.post(url, {"customer_name": "Bala"}, format="json")

        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(Booking.objects.filter(event=event).count(), 1)

    def test_optimistic_locking_detects_stale_version(self):
        event = TicketEvent.objects.create(
            name="IPL Final", total_seats=2, available_seats=2
        )
        url = reverse("v1-book-optimistic", args=[event.id])

        # இருவரும் version=1 எனப் படித்துவிட்டு முன்பதிவு செய்கிறார்கள்
        first = self.client.post(
            url, {"customer_name": "User1", "version": 1}, format="json"
        )
        stale_second = self.client.post(
            url, {"customer_name": "User2", "version": 1}, format="json"
        )

        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(stale_second.status_code, status.HTTP_409_CONFLICT)


class IdempotencyAndWebhookAPITest(APITestCase):
    """Idempotency-Key & Webhook event delivery சோதனைகள்."""

    def test_idempotent_payment_and_webhook_trigger(self):
        # Webhook subscribe செய்தல்
        self.client.post(
            reverse("v1-webhooks-subscribe"),
            {
                "target_url": "http://127.0.0.1:8001/api/v1/webhooks/receiver/",
                "event_type": "payment.succeeded",
            },
            format="json",
        )

        url = reverse("v1-payments")
        payload = {"customer_email": "buyer@example.com", "amount": "499.00", "currency": "INR"}

        # முதல் கோரிக்கை -> 201 Created, Replayed=false
        first = self.client.post(
            url, payload, format="json", HTTP_IDEMPOTENCY_KEY="pay-order-001"
        )
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(first["X-Idempotency-Replayed"], "false")

        # அதே Key மீண்டும் -> 200 OK, Replayed=true, நகல் பதிவு உருவாகக் கூடாது
        second = self.client.post(
            url, payload, format="json", HTTP_IDEMPOTENCY_KEY="pay-order-001"
        )
        self.assertEqual(second.status_code, status.HTTP_200_OK)
        self.assertEqual(second["X-Idempotency-Replayed"], "true")
        self.assertEqual(first.data["id"], second.data["id"])
        self.assertEqual(Payment.objects.count(), 1)

        # Webhook ஒரே ஒரு முறை மட்டுமே அனுப்பப்பட்டிருக்க வேண்டும்
        self.assertEqual(WebhookEventLog.objects.count(), 1)


class PaginationFilteringSortingVersioningAPITest(APITestCase):
    """Pagination, Filtering, Sorting & API Versioning (v1 vs v2) சோதனைகள்."""

    def setUp(self):
        for i in range(1, 8):
            Task.objects.create(
                title=f"Task {i:02d}",
                status=Task.STATUS_DONE if i % 2 == 0 else Task.STATUS_TODO,
                priority=Task.PRIORITY_HIGH if i <= 3 else Task.PRIORITY_LOW,
            )

    def test_pagination_filtering_and_sorting(self):
        # Page 1, limit 3
        p1 = self.client.get("/api/v1/tasks/?page=1&limit=3&sort=title")
        self.assertEqual(p1.status_code, status.HTTP_200_OK)
        self.assertEqual(p1.data["count"], 7)
        self.assertEqual(len(p1.data["results"]), 3)
        self.assertEqual(p1.data["results"][0]["title"], "Task 01")

        # Filtering: status=done
        filtered = self.client.get("/api/v1/tasks/?status=done")
        self.assertTrue(all(t["status"] == "done" for t in filtered.data["results"]))

        # இல்லாத filter -> error வராமல் காலியான பட்டியல் []
        empty = self.client.get("/api/v1/tasks/?status=nonexistent")
        self.assertEqual(empty.status_code, status.HTTP_200_OK)
        self.assertEqual(empty.data["results"], [])

    def test_api_versioning_v1_vs_v2(self):
        v1 = self.client.get("/api/v1/tasks/").data["results"][0]
        v2 = self.client.get("/api/v2/tasks/").data["results"][0]

        self.assertNotIn("api_version", v1)
        self.assertEqual(v2["api_version"], "v2")
        self.assertIn("is_completed", v2)
        self.assertIn("summary", v2)


class CachingResilienceSecurityAPITest(APITestCase):
    """Caching, Circuit Breaker, Security Input Validation, CORS & Metrics சோதனைகள்."""

    def setUp(self):
        cache.clear()
        _circuit_breaker.reset()

    def test_caching_miss_then_hit(self):
        url = reverse("v1-cached-stats")
        first = self.client.get(url)
        second = self.client.get(url)

        self.assertEqual(first["X-Cache"], "MISS")
        self.assertEqual(second["X-Cache"], "HIT")

    def test_circuit_breaker_opens_after_three_failures(self):
        url = reverse("v1-resilience-unstable")
        for _ in range(3):
            res = self.client.get(f"{url}?fail=true")
            self.assertEqual(res.status_code, status.HTTP_502_BAD_GATEWAY)

        # 4-வது கோரிக்கை -> Circuit OPEN -> 503 Service Unavailable
        tripped = self.client.get(f"{url}?fail=false")
        self.assertEqual(tripped.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertEqual(tripped.data["circuit_state"], "OPEN")

    def test_security_input_validation_and_cors(self):
        url = reverse("v1-security-validate")
        # தவறான email & age type
        bad = self.client.post(
            url, {"name": "Kava", "email": "abc123", "age": "twenty"}, format="json"
        )
        self.assertEqual(bad.status_code, status.HTTP_400_BAD_REQUEST)

        # XSS & SQLi தடுப்பு
        xss = self.client.post(
            url,
            {"name": "<script>alert(1)</script>", "email": "a@b.com", "age": 25},
            format="json",
        )
        self.assertEqual(xss.status_code, status.HTTP_400_BAD_REQUEST)

        sqli = self.client.post(
            url,
            {"name": "' OR '1'='1", "email": "a@b.com", "age": 25},
            format="json",
        )
        self.assertEqual(sqli.status_code, status.HTTP_400_BAD_REQUEST)

        # CORS அனுமதிக்கப்பட்ட vs அனுமதிக்கப்படாத origin
        allowed = self.client.get(reverse("health-check"), HTTP_ORIGIN="http://localhost:5173")
        self.assertEqual(allowed["Access-Control-Allow-Origin"], "http://localhost:5173")

        blocked = self.client.get(reverse("health-check"), HTTP_ORIGIN="http://evil-site.com")
        self.assertNotIn("Access-Control-Allow-Origin", blocked)

    def test_metrics_endpoint(self):
        self.client.get(reverse("health-check"))
        metrics = self.client.get(reverse("v1-metrics"))
        self.assertEqual(metrics.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(metrics.data["total_requests"], 1)


class AdvancedProductionConceptsAPITest(APITestCase):
    """
    கூடுதல் 5 Production API கருத்துகளுக்கான சோதனைகள்:
    - OpenAPI Schema & Swagger UI
    - GZip Payload Compression
    - Asynchronous Task Queue (202 Accepted -> Completed)
    - Database Connection Pooling
    - Sliding Window Rate Limiting (4/10s -> 429 + Retry-After)
    """

    def setUp(self):
        _sliding_limiter.reset()

    def test_openapi_schema_and_swagger_ui(self):
        schema_res = self.client.get(reverse("schema"))
        self.assertEqual(schema_res.status_code, status.HTTP_200_OK)
        swagger_res = self.client.get(reverse("swagger-ui"))
        self.assertEqual(swagger_res.status_code, status.HTTP_200_OK)

    def test_gzip_payload_compression(self):
        url = reverse("v1-large-payload")
        plain = self.client.get(url, HTTP_ACCEPT_ENCODING="identity")
        gzipped = self.client.get(url, HTTP_ACCEPT_ENCODING="gzip")

        self.assertEqual(plain.status_code, status.HTTP_200_OK)
        self.assertEqual(gzipped.status_code, status.HTTP_200_OK)
        self.assertEqual(gzipped["Content-Encoding"], "gzip")
        # GZip சுருக்கம் குறைந்தது 80% அளவைக் குறைத்திருக்க வேண்டும்
        self.assertLess(len(gzipped.content), len(plain.content) * 0.2)

    def test_async_task_queue_enqueue_and_complete(self):
        res = self.client.post(
            reverse("v1-jobs-enqueue"),
            {"job_type": "export_csv", "duration_seconds": 0.05, "sync": True},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_202_ACCEPTED)
        job_id = res.data["job"]["id"]

        detail = self.client.get(reverse("v1-jobs-detail", args=[job_id]))
        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        self.assertEqual(detail.data["status"], AsyncJob.STATUS_COMPLETED)

    def test_db_connection_pooling_status(self):
        res = self.client.get(reverse("v1-db-pool-status"))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["conn_max_age_seconds"], 60)
        self.assertTrue(res.data["conn_health_checks"])
        self.assertTrue(res.data["connection_usable"])

    def test_sliding_window_rate_limiting(self):
        url = reverse("v1-sliding-window")
        for i in range(4):
            res = self.client.get(url)
            self.assertEqual(res.status_code, status.HTTP_200_OK, f"Req {i+1} failed")
            self.assertEqual(res["X-RateLimit-Limit"], "4")

        blocked = self.client.get(url)
        self.assertEqual(blocked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertIn("Retry-After", blocked)

    def test_celery_shared_task_executes_async_job(self):
        """Celery @shared_task (execute_async_job) சரியாக AsyncJob-ஐ முடிப்பதை உறுதி செய்யும்."""
        from .tasks import execute_async_job

        job = AsyncJob.objects.create(job_type="celery_ci_report")
        result = execute_async_job.apply(args=[job.id, 0.01]).get()
        job.refresh_from_db()

        self.assertEqual(job.status, AsyncJob.STATUS_COMPLETED)
        self.assertEqual(result["executor"], "celery_worker")


class EnterpriseObservabilityAndSecurityAPITest(APITestCase):
    """
    கூடுதல் 5 Enterprise API கருத்துகளுக்கான சோதனைகள்:
    - Distributed Tracing (OpenTelemetry W3C traceparent & Child Spans)
    - Centralized Exception Handling (Unified Error Envelope, no 500 traceback leak)
    - Automated DB Query Profiling (N+1 bad vs prefetch_related optimized)
    - API Contract Testing (OpenAPI schema) & DAST Security Headers
    """

    def test_distributed_tracing_propagates_w3c_traceparent(self):
        incoming_trace_id = "4bf92f3577b34da6a3ce929d0e0e4736"
        incoming_parent = "00f067aa0ba902b7"
        header = f"00-{incoming_trace_id}-{incoming_parent}-01"

        res = self.client.get(reverse("v1-tracing-demo"), HTTP_TRACEPARENT=header)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res["X-Trace-ID"], incoming_trace_id)
        self.assertTrue(res["traceparent"].startswith(f"00-{incoming_trace_id}-"))
        self.assertEqual(len(res.data["child_spans"]), 3)

    def test_centralized_exception_handling_and_no_traceback_leak(self):
        # 400 Validation error
        r400 = self.client.get(f"{reverse('v1-errors-trigger')}?type=validation")
        self.assertEqual(r400.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(r400.data["error"]["code"], "VALIDATION_ERROR")
        self.assertIsNotNone(r400.data["error"]["trace_id"])

        # 404 Not found
        r404 = self.client.get(f"{reverse('v1-errors-trigger')}?type=not_found")
        self.assertEqual(r404.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(r404.data["error"]["code"], "NOT_FOUND")

        # 500 Unhandled exception -> no Python traceback leaked!
        r500 = self.client.get(f"{reverse('v1-errors-trigger')}?type=unhandled")
        self.assertEqual(r500.status_code, status.HTTP_500_INTERNAL_SERVER_ERROR)
        self.assertEqual(r500.data["error"]["code"], "INTERNAL_SERVER_ERROR")
        self.assertNotIn("Traceback", str(r500.content))

    def test_automated_db_query_profiling_n_plus_one_vs_optimized(self):
        bad = self.client.get(f"{reverse('v1-profiling-n-plus-one')}?mode=bad")
        opt = self.client.get(f"{reverse('v1-profiling-n-plus-one')}?mode=optimized")

        self.assertEqual(bad.status_code, status.HTTP_200_OK)
        self.assertEqual(opt.status_code, status.HTTP_200_OK)
        self.assertTrue(bad.data["n_plus_one_warning"])
        self.assertFalse(opt.data["n_plus_one_warning"])
        self.assertGreater(bad.data["sql_query_count"], opt.data["sql_query_count"])
        self.assertIn("X-DB-Query-Count", opt)

    def test_dast_security_headers_and_openapi_contract(self):
        res = self.client.get(reverse("v1-health-check"))
        self.assertEqual(res["X-Content-Type-Options"], "nosniff")
        self.assertEqual(res["X-Frame-Options"], "DENY")
        self.assertIn("Referrer-Policy", res)

        schema = self.client.get(f"{reverse('schema')}?format=json")
        self.assertEqual(schema.status_code, status.HTTP_200_OK)
        self.assertIn("/api/v1/tracing/demo/", schema.data["paths"])
        self.assertIn("/api/v1/profiling/n-plus-one/", schema.data["paths"])

    def test_prometheus_metrics_endpoint(self):
        """Prometheus /metrics endpoint சரியான text/plain வடிவத்தில் அளவீடுகளைத் தரும்."""
        self.client.get(reverse("v1-health-check"))
        res = self.client.get(reverse("prometheus-metrics"))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertIn("text/plain", res["Content-Type"])
        body = res.content.decode("utf-8")
        self.assertIn("django_api_up 1", body)
        self.assertIn("django_api_requests_total", body)
        self.assertIn("django_api_sql_queries_total", body)


class ZeroTrustSecurityArchitectureAPITest(APITestCase):
    """
    3-Phase Zero-Trust Security சோதனைகள்:
    - Phase 1: Stateless JWT (0 DB queries), RBAC Scopes, Object-Level Permissions
    - Phase 2: Argon2 Password Hashing, Fernet PII Field Encryption, Audit Logging
    - Phase 3: CSP Header & Cookie Hardening
    """

    def test_stateless_jwt_and_argon2_and_rbac_scopes(self):
        tokens = self.client.post(reverse("v1-jwt-demo")).data
        # Phase 2: Argon2 password hasher உறுதி
        self.assertEqual(tokens["password_hasher_prefix"], "argon2")

        u1_jwt = tokens["user_1"]["access"]
        admin_jwt = tokens["admin"]["access"]

        # Phase 1: Stateless JWT -> 0 DB queries!
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {u1_jwt}")
        verify = self.client.get(reverse("v1-jwt-stateless"))
        self.assertEqual(verify.status_code, status.HTTP_200_OK)
        self.assertTrue(verify.data["stateless_verified"])
        self.assertEqual(verify["X-DB-Query-Count"], "0")
        self.assertIn("Content-Security-Policy", verify)

        # Phase 1: RBAC Scope check (user_1 lacks 'admin:audit' -> 403)
        denied = self.client.get(reverse("v1-scoped-audit"))
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)

        # Admin JWT has 'admin:audit' -> 200 OK
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {admin_jwt}")
        allowed = self.client.get(reverse("v1-scoped-audit"))
        self.assertEqual(allowed.status_code, status.HTTP_200_OK)
        self.assertTrue(allowed.data["authorized"])

    def test_object_level_permissions_row_level_security(self):
        tokens = self.client.post(reverse("v1-jwt-demo")).data
        u1_jwt = tokens["user_1"]["access"]
        u2_jwt = tokens["user_2"]["access"]
        admin_jwt = tokens["admin"]["access"]

        # user_1 creates a private task
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {u1_jwt}")
        created = self.client.post(
            "/api/v1/secure/tasks/",
            {"title": "User 1 Private Task"},
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        task_id = created.data["id"]

        # user_2 tries to read/modify user_1's task -> 403 Forbidden!
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {u2_jwt}")
        self.assertEqual(
            self.client.get(f"/api/v1/secure/tasks/{task_id}/").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.patch(
                f"/api/v1/secure/tasks/{task_id}/", {"title": "Hacked"}, format="json"
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # user_1 & admin can access -> 200 OK
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {u1_jwt}")
        self.assertEqual(
            self.client.get(f"/api/v1/secure/tasks/{task_id}/").status_code,
            status.HTTP_200_OK,
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {admin_jwt}")
        self.assertEqual(
            self.client.get(f"/api/v1/secure/tasks/{task_id}/").status_code,
            status.HTTP_200_OK,
        )

    def test_fernet_pii_encryption_and_audit_logging(self):
        res = self.client.post(
            reverse("v1-pii-vault"),
            {
                "customer_name": "Kava",
                "email_encrypted": "secret.kava@example.com",
                "national_id_encrypted": "ABCDE1234F",
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        # API returns decrypted values
        self.assertEqual(
            res.data["decrypted_api_view"]["email_encrypted"], "secret.kava@example.com"
        )
        # Raw DB column holds Fernet ciphertext, NOT plaintext!
        raw_email = res.data["raw_db_ciphertext"]["email_encrypted"]
        self.assertTrue(raw_email.startswith("gAAAAA"))
        self.assertNotIn("secret.kava@example.com", raw_email)

        # AuditLog automatically recorded the CREATE with PII redacted
        audit = AuditLog.objects.filter(model_name="CustomerPIIVault", action="CREATE").first()
        self.assertIsNotNone(audit)
        self.assertEqual(audit.changes["pii_fields"], "REDACTED_ENCRYPTED")
