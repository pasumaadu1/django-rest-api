"""API URL ரூட்டிங் (Legacy /api/, Versioned /api/v1/ மற்றும் /api/v2/)."""
from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .views import (
    AuditLogListView,
    RateLimitedDemoView,
    ScopedAuditReportView,
    SecureTaskViewSet,
    TaskV1ViewSet,
    TaskV2ViewSet,
    TaskViewSet,
    api_metrics,
    async_job_detail,
    async_job_list,
    auth_admin_only,
    auth_profile,
    book_ticket_optimistic,
    book_ticket_pessimistic,
    book_ticket_unsafe,
    cached_stats,
    clear_cached_stats,
    db_pool_status,
    db_query_profiling_demo,
    demo_auth_tokens,
    distributed_tracing_demo,
    enqueue_async_job,
    health_check,
    jwt_demo_tokens,
    jwt_stateless_verify,
    large_payload_compression,
    payments_view,
    pii_vault_view,
    recent_traces_view,
    reset_circuit_breaker,
    reset_sliding_window,
    security_validate_demo,
    sliding_window_rate_limited,
    slow_endpoint,
    ticket_event_detail,
    ticket_events,
    trigger_error_demo,
    unstable_circuit_endpoint,
    webhook_events,
    webhook_receiver,
    webhook_subscriptions,
)

# Legacy router (/api/tasks/)
legacy_router = DefaultRouter()
legacy_router.register(r"tasks", TaskViewSet, basename="task")

# API v1 router (/api/v1/tasks/) — Paginated + Filtering + Sorting
v1_router = DefaultRouter()
v1_router.register(r"tasks", TaskV1ViewSet, basename="v1-task")

# API v2 router (/api/v2/tasks/) — Enhanced v2 Schema
v2_router = DefaultRouter()
v2_router.register(r"tasks", TaskV2ViewSet, basename="v2-task")

# Phase 1: Object-Level Protected Router (/api/v1/secure/tasks/)
secure_router = DefaultRouter()
secure_router.register(r"tasks", SecureTaskViewSet, basename="secure-task")

urlpatterns = [
    # Legacy endpoints
    path("health/", health_check, name="health-check"),
    path("", include(legacy_router.urls)),

    # API v1 endpoints (அனைத்து Production API கருத்துகளும் இங்கே!)
    path("v1/health/", health_check, name="v1-health-check"),
    path("v1/", include(v1_router.urls)),

    # Rate Limiting (Fixed Window + Sliding Window)
    path("v1/rate-limited/", RateLimitedDemoView.as_view(), name="v1-rate-limited"),
    path("v1/rate-limited/sliding-window/", sliding_window_rate_limited, name="v1-sliding-window"),
    path("v1/rate-limited/sliding-window/reset/", reset_sliding_window, name="v1-sliding-window-reset"),

    # Authentication & Authorization (Token + Phase 1 Stateless JWT & RBAC Scopes)
    path("v1/auth/demo-tokens/", demo_auth_tokens, name="v1-demo-tokens"),
    path("v1/auth/profile/", auth_profile, name="v1-auth-profile"),
    path("v1/auth/admin-only/", auth_admin_only, name="v1-auth-admin-only"),
    path("v1/auth/jwt/demo/", jwt_demo_tokens, name="v1-jwt-demo"),
    path("v1/auth/jwt/token/", TokenObtainPairView.as_view(), name="v1-jwt-token"),
    path("v1/auth/jwt/refresh/", TokenRefreshView.as_view(), name="v1-jwt-refresh"),
    path("v1/auth/jwt/verify-stateless/", jwt_stateless_verify, name="v1-jwt-stateless"),
    path("v1/auth/scoped/audit-report/", ScopedAuditReportView.as_view(), name="v1-scoped-audit"),
    path("v1/secure/", include(secure_router.urls)),

    # Phase 2: Field-Level PII Encryption Vault & Audit Logs
    path("v1/security/pii-vault/", pii_vault_view, name="v1-pii-vault"),
    path("v1/audit-logs/", AuditLogListView.as_view(), name="v1-audit-logs"),

    # Concurrency & Race Conditions (Ticket Booking)
    path("v1/tickets/", ticket_events, name="v1-tickets"),
    path("v1/tickets/<int:pk>/", ticket_event_detail, name="v1-ticket-detail"),
    path("v1/tickets/<int:pk>/book-unsafe/", book_ticket_unsafe, name="v1-book-unsafe"),
    path("v1/tickets/<int:pk>/book-pessimistic/", book_ticket_pessimistic, name="v1-book-pessimistic"),
    path("v1/tickets/<int:pk>/book-optimistic/", book_ticket_optimistic, name="v1-book-optimistic"),

    # Idempotency (Payments)
    path("v1/payments/", payments_view, name="v1-payments"),

    # Caching & Latency
    path("v1/cached-stats/", cached_stats, name="v1-cached-stats"),
    path("v1/cached-stats/clear/", clear_cached_stats, name="v1-cached-stats-clear"),

    # Timeouts, Retries & Circuit Breaker
    path("v1/resilience/slow/", slow_endpoint, name="v1-resilience-slow"),
    path("v1/resilience/unstable/", unstable_circuit_endpoint, name="v1-resilience-unstable"),
    path("v1/resilience/reset/", reset_circuit_breaker, name="v1-resilience-reset"),

    # Security & Input Validation
    path("v1/security/validate/", security_validate_demo, name="v1-security-validate"),

    # Observability / Live Metrics
    path("v1/metrics/", api_metrics, name="v1-metrics"),

    # Webhooks
    path("v1/webhooks/subscribe/", webhook_subscriptions, name="v1-webhooks-subscribe"),
    path("v1/webhooks/receiver/", webhook_receiver, name="v1-webhooks-receiver"),
    path("v1/webhooks/events/", webhook_events, name="v1-webhooks-events"),

    # Payload Compression (GZip)
    path("v1/compression/large-payload/", large_payload_compression, name="v1-large-payload"),

    # Asynchronous Task Queue (Celery-style Background Jobs)
    path("v1/jobs/enqueue/", enqueue_async_job, name="v1-jobs-enqueue"),
    path("v1/jobs/", async_job_list, name="v1-jobs-list"),
    path("v1/jobs/<int:pk>/", async_job_detail, name="v1-jobs-detail"),

    # Database Connection Pooling & Automated Query Profiling (N+1 vs Optimized)
    path("v1/db/pool-status/", db_pool_status, name="v1-db-pool-status"),
    path("v1/profiling/n-plus-one/", db_query_profiling_demo, name="v1-profiling-n-plus-one"),

    # Distributed Tracing (OpenTelemetry W3C traceparent)
    path("v1/tracing/demo/", distributed_tracing_demo, name="v1-tracing-demo"),
    path("v1/tracing/traces/", recent_traces_view, name="v1-tracing-traces"),

    # Centralized Exception Handling Demo
    path("v1/errors/trigger/", trigger_error_demo, name="v1-errors-trigger"),

    # API v2 endpoints (API Versioning)
    path("v2/", include(v2_router.urls)),
]
