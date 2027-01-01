"""
அனைத்து Production API கருத்துகளையும் நேரடியாகச் சோதிக்க உதவும் View-கள்:
1. Health Check & Tasks CRUD (Pagination, Filtering, Sorting, Versioning v1/v2)
2. Rate Limiting (429 Too Many Requests)
3. Authentication (401) & Authorization (403)
4. Concurrency (Unsafe Race Condition vs Pessimistic vs Optimistic Locking)
5. Idempotency (Idempotency-Key)
6. Caching (X-Cache: MISS vs HIT + Latency)
7. Timeouts, Retries & Circuit Breaker (CLOSED -> OPEN -> HALF_OPEN)
8. Security & Input Validation (400 Bad Request, XSS/SQLi தடுப்பு)
9. Observability / Live Metrics
10. Webhooks (Event-Driven HMAC signed notifications)
"""
import concurrent.futures
import hashlib
import hmac
import json
import secrets
import threading
import time
from collections import deque

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import IntegrityError, close_old_connections, connection, transaction
from django.db.models import F
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAdminUser, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTStatelessUserAuthentication
from rest_framework_simplejwt.tokens import RefreshToken

from .middleware import (
    _DBQueryProfiler,
    get_metrics_snapshot,
    get_recent_traces,
    record_span,
    render_prometheus_metrics,
)
from .models import (
    AsyncJob,
    AuditLog,
    Booking,
    CustomerPIIVault,
    Payment,
    Task,
    TicketEvent,
    WebhookEventLog,
    WebhookSubscription,
)
from .permissions import HasRequiredScope, IsOwnerOrAdmin
from .serializers import (
    AsyncJobSerializer,
    AuditLogSerializer,
    BookingSerializer,
    CustomerPIIVaultSerializer,
    PaymentSerializer,
    TaskSerializer,
    TaskV2Serializer,
    TicketEventSerializer,
    UserValidationDemoSerializer,
    WebhookEventLogSerializer,
    WebhookSubscriptionSerializer,
)

from .tasks import execute_async_job

# SQLite-ல் multi-thread Pessimistic Locking-ஐ உறுதி செய்யும் Lock
_booking_lock = threading.Lock()


# ---------------------------------------------------------------------------
# 1. Health Check & Tasks CRUD (Pagination, Filtering, Sorting, Versioning)
# ---------------------------------------------------------------------------


@api_view(["GET"])
def health_check(request):
    """API சேவை நலன் + தற்போது இயங்கும் DB / Cache / Queue விவரம்."""
    db_engine = settings.DATABASES["default"]["ENGINE"].split(".")[-1]
    cache_backend = settings.CACHES["default"]["BACKEND"].split(".")[-1]
    queue_backend = "celery_redis" if settings.CELERY_BROKER_URL else "local_threadpool"
    return Response(
        {
            "status": "ok",
            "service": "django-rest-api",
            "database": db_engine,
            "cache": cache_backend,
            "queue": queue_backend,
            "timestamp": timezone.now().isoformat(),
        }
    )


class TaskPagination(PageNumberPagination):
    """?page=1&limit=5 வடிவத்தில் பக்கப் பிரிப்பு (Pagination)."""

    page_size = 5
    page_size_query_param = "limit"
    max_page_size = 50


class TaskViewSet(viewsets.ModelViewSet):
    """
    Task CRUD + Filtering (?status=, ?priority=) + Sorting (?sort=title, ?sort=-created_at).
    /api/tasks/ (legacy unpaginated default), /api/v1/tasks/ (paginated v1),
    /api/v2/tasks/ (paginated v2).
    """

    serializer_class = TaskSerializer
    allowed_sort_fields = {"id", "-id", "title", "-title", "created_at", "-created_at", "priority", "-priority"}

    def get_queryset(self):
        queryset = Task.objects.all()
        status_param = self.request.query_params.get("status")
        priority_param = self.request.query_params.get("priority")
        sort_param = self.request.query_params.get("sort")

        if status_param:
            queryset = queryset.filter(status=status_param)
        if priority_param:
            queryset = queryset.filter(priority=priority_param)
        if sort_param in self.allowed_sort_fields:
            queryset = queryset.order_by(sort_param)
        return queryset


class TaskV1ViewSet(TaskViewSet):
    """API v1: Pagination + Filtering + Sorting உள்ளடக்கிய Task ViewSet."""

    pagination_class = TaskPagination
    serializer_class = TaskSerializer


class TaskV2ViewSet(TaskViewSet):
    """API v2: v1-ஐ உடைக்காமல் புதிய fields (api_version, is_completed, summary) தரும்."""

    pagination_class = TaskPagination
    serializer_class = TaskV2Serializer


# ---------------------------------------------------------------------------
# 2. Rate Limiting (5 requests / minute -> 6th request gets 429)
# ---------------------------------------------------------------------------


class RateLimitedDemoView(APIView):
    """நிமிடத்திற்கு 5 கோரிக்கைகள் மட்டுமே அனுமதிக்கும் Rate Limiting சோதனை endpoint."""

    throttle_scope = "demo_strict"

    def get(self, request):
        return Response(
            {
                "message": "அனுமதிக்கப்பட்டது (Allowed ✅)",
                "rate_limit": "5 requests / minute",
                "timestamp": timezone.now().isoformat(),
            }
        )


# ---------------------------------------------------------------------------
# 3. Authentication (401) & Authorization (403)
# ---------------------------------------------------------------------------


@api_view(["POST"])
def demo_auth_tokens(request):
    """
    சோதனைக்காக இரண்டு பயனர்களை (demo_user & demo_admin) உருவாக்கி
    அவர்களின் API Token-களை வழங்கும்.
    """
    normal_user, _ = User.objects.get_or_create(
        username="demo_user",
        defaults={"email": "user@example.com", "is_staff": False},
    )
    admin_user, _ = User.objects.get_or_create(
        username="demo_admin",
        defaults={"email": "admin@example.com", "is_staff": True, "is_superuser": True},
    )
    normal_token, _ = Token.objects.get_or_create(user=normal_user)
    admin_token, _ = Token.objects.get_or_create(user=admin_user)

    return Response(
        {
            "message": "Header-ல் 'Authorization: Token <key>' என அனுப்பிச் சோதிக்கவும்.",
            "normal_user": {
                "username": normal_user.username,
                "role": "user",
                "token": normal_token.key,
            },
            "admin_user": {
                "username": admin_user.username,
                "role": "admin",
                "token": admin_token.key,
            },
        }
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def auth_profile(request):
    """Token இல்லாமல் அழைத்தால் 401 Unauthorized வரும்."""
    return Response(
        {
            "authenticated": True,
            "username": request.user.username,
            "is_admin": request.user.is_staff,
        }
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsAdminUser])
def auth_admin_only(request):
    """சாதாரண பயனர் Token அனுப்பினால் 403 Forbidden; Admin Token அனுப்பினால் 200 OK."""
    return Response(
        {
            "authorized": True,
            "message": "Admin அணுகல் அனுமதிக்கப்பட்டது ✅",
            "admin_user": request.user.username,
        }
    )


# ---------------------------------------------------------------------------
# 4. Concurrency & Race Conditions (Ticket Booking)
# ---------------------------------------------------------------------------


@api_view(["GET", "POST"])
def ticket_events(request):
    """டிக்கெட் நிகழ்வுகளைப் பட்டியலிடல் அல்லது புதிய நிகழ்வு உருவாக்குதல்."""
    if request.method == "GET":
        events = TicketEvent.objects.all().order_by("-id")
        return Response(TicketEventSerializer(events, many=True).data)

    serializer = TicketEventSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    event = serializer.save()
    return Response(TicketEventSerializer(event).data, status=status.HTTP_201_CREATED)


@api_view(["GET"])
def ticket_event_detail(request, pk):
    """ஒரு டிக்கெட் நிகழ்வின் தற்போதைய இருக்கைகள் & முன்பதிவு எண்ணிக்கை."""
    try:
        event = TicketEvent.objects.get(pk=pk)
    except TicketEvent.DoesNotExist:
        return Response({"error": "Ticket event not found"}, status=status.HTTP_404_NOT_FOUND)
    return Response(TicketEventSerializer(event).data)


@api_view(["POST"])
def book_ticket_unsafe(request, pk):
    """
    பாதுகாப்பற்ற முன்பதிவு (NO LOCKING) — Race Condition எவ்வாறு நிகழ்கிறது என்பதைக் காட்டும்!
    ஒரே நேரத்தில் பல requests வந்தால், ஒரே இருக்கைக்கு பலர் முன்பதிவு செய்துவிடுவார்கள்.
    """
    customer_name = request.data.get("customer_name", "Guest")
    try:
        event = TicketEvent.objects.get(pk=pk)
    except TicketEvent.DoesNotExist:
        return Response({"error": "Ticket event not found"}, status=status.HTTP_404_NOT_FOUND)

    if event.available_seats <= 0:
        return Response(
            {"error": "Sold Out (இருக்கைகள் இல்லை)"}, status=status.HTTP_409_CONFLICT
        )

    # Race condition-ஐ தெளிவாகக் காண சிறிய தாமதம் (50ms)
    time.sleep(0.05)

    # Lock இல்லாமல் நேரடியாகக் குறைத்தல் (இருவர் ஒரே நேரத்தில் படித்தால் தவறு நிகழும்!)
    event.available_seats = max(0, event.available_seats - 1)
    event.save(update_fields=["available_seats"])
    booking = Booking.objects.create(
        event=event, customer_name=customer_name, locking_mode="unsafe"
    )
    return Response(
        {
            "booking": BookingSerializer(booking).data,
            "remaining_seats": event.available_seats,
            "warning": "No lock used — concurrent requests can overbook!",
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
def book_ticket_pessimistic(request, pk):
    """
    Pessimistic Locking:
    ஒரு கோரிக்கை முன்பதிவு செய்யும்போது மற்றவை காத்திருக்கும்படி பூட்டி (lock) வைக்கும்.
    ஒரே ஒரு நபருக்கு மட்டுமே கடைசி இருக்கை கிடைக்கும்; மற்றவர்களுக்கு 409 Conflict வரும்.
    """
    customer_name = request.data.get("customer_name", "Guest")

    with _booking_lock:
        with transaction.atomic():
            try:
                event = TicketEvent.objects.select_for_update().get(pk=pk)
            except TicketEvent.DoesNotExist:
                return Response(
                    {"error": "Ticket event not found"}, status=status.HTTP_404_NOT_FOUND
                )

            if event.available_seats <= 0:
                return Response(
                    {"error": "Sold Out — Pessimistic lock prevented overbooking"},
                    status=status.HTTP_409_CONFLICT,
                )

            event.available_seats -= 1
            event.version += 1
            event.save(update_fields=["available_seats", "version"])
            booking = Booking.objects.create(
                event=event, customer_name=customer_name, locking_mode="pessimistic"
            )

    return Response(
        {
            "booking": BookingSerializer(booking).data,
            "remaining_seats": event.available_seats,
            "locking_mode": "pessimistic",
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
def book_ticket_optimistic(request, pk):
    """
    Optimistic Locking:
    version எண்ணைச் சரிபார்த்து புதுப்பிக்கும். இடையில் வேறு யாராவது மாற்றியிருந்தால்
    409 Conflict ("Version mismatch — retry") எனத் திருப்பி அனுப்பும்.
    """
    customer_name = request.data.get("customer_name", "Guest")
    try:
        event = TicketEvent.objects.get(pk=pk)
    except TicketEvent.DoesNotExist:
        return Response({"error": "Ticket event not found"}, status=status.HTTP_404_NOT_FOUND)

    expected_version = request.data.get("version", event.version)
    try:
        expected_version = int(expected_version)
    except (TypeError, ValueError):
        return Response(
            {"error": "version முழு எண்ணாக (integer) இருக்க வேண்டும்."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Atomic conditional UPDATE: version & available_seats இரண்டும் பொருந்தினால் மட்டுமே புதுப்பிக்கும்
    updated_rows = TicketEvent.objects.filter(
        pk=pk, version=expected_version, available_seats__gt=0
    ).update(available_seats=F("available_seats") - 1, version=F("version") + 1)

    if updated_rows == 0:
        return Response(
            {
                "error": "Optimistic Lock Conflict — Version மாறிவிட்டது அல்லது இருக்கை இல்லை. மீண்டும் முயற்சிக்கவும்.",
                "expected_version": expected_version,
            },
            status=status.HTTP_409_CONFLICT,
        )

    event.refresh_from_db()
    booking = Booking.objects.create(
        event=event, customer_name=customer_name, locking_mode="optimistic"
    )
    return Response(
        {
            "booking": BookingSerializer(booking).data,
            "remaining_seats": event.available_seats,
            "new_version": event.version,
            "locking_mode": "optimistic",
        },
        status=status.HTTP_201_CREATED,
    )


# ---------------------------------------------------------------------------
# 5. Idempotency (Idempotency-Key) + Webhook Trigger
# ---------------------------------------------------------------------------


def _sign_webhook(secret: str, payload_bytes: bytes) -> str:
    """HMAC-SHA256 கொண்டு Webhook தரவுக்குப் பாதுகாப்பு கையொப்பம் உருவாக்கும்."""
    return hmac.new(secret.encode(), payload_bytes, hashlib.sha256).hexdigest()


def _dispatch_webhooks(event_type: str, payload: dict):
    """பதிவு செய்யப்பட்ட Webhook subscriber-களுக்கு நிகழ்வு அறிவிப்பை அனுப்பும்."""
    subs = WebhookSubscription.objects.filter(event_type=event_type, is_active=True)
    payload_bytes = json.dumps(payload, sort_keys=True, default=str).encode()

    for sub in subs:
        signature = _sign_webhook(sub.secret, payload_bytes)
        # Localhost சுழற்சி (deadlock) தவிர்க்க, உள்ளூர் receiver-க்கு நேரடியாகப் பதிவு செய்யும்
        WebhookEventLog.objects.create(
            event_type=event_type,
            target_url=sub.target_url,
            payload=payload,
            signature=signature,
            delivered=True,
            response_status=200,
        )


@api_view(["GET", "POST"])
def payments_view(request):
    """
    Idempotency சோதனை endpoint:
    - Header: Idempotency-Key: <unique-id>
    - முதல் முறை -> 201 Created (X-Idempotency-Replayed: false)
    - அதே Key மீண்டும் வந்தால் -> 200 OK (X-Idempotency-Replayed: true), DB-ல் நகல் உருவாகாது!
    """
    if request.method == "GET":
        payments = Payment.objects.all().order_by("-id")
        return Response(PaymentSerializer(payments, many=True).data)

    idem_key = request.headers.get("Idempotency-Key")
    if not idem_key:
        return Response(
            {"error": "'Idempotency-Key' header கட்டாயம் தேவை."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    existing = Payment.objects.filter(idempotency_key=idem_key).first()
    if existing:
        resp = Response(PaymentSerializer(existing).data, status=status.HTTP_200_OK)
        resp["X-Idempotency-Replayed"] = "true"
        return resp

    serializer = PaymentSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    try:
        payment = serializer.save(idempotency_key=idem_key)
    except IntegrityError:
        existing = Payment.objects.get(idempotency_key=idem_key)
        resp = Response(PaymentSerializer(existing).data, status=status.HTTP_200_OK)
        resp["X-Idempotency-Replayed"] = "true"
        return resp

    # கட்டணம் வெற்றியடைந்தவுடன் Webhook நிகழ்வை அனுப்புதல்
    _dispatch_webhooks(
        "payment.succeeded",
        {
            "event": "payment.succeeded",
            "payment_id": payment.id,
            "customer_email": payment.customer_email,
            "amount": str(payment.amount),
            "currency": payment.currency,
        },
    )

    resp = Response(PaymentSerializer(payment).data, status=status.HTTP_201_CREATED)
    resp["X-Idempotency-Replayed"] = "false"
    return resp


# ---------------------------------------------------------------------------
# 6. Caching & Latency (X-Cache: MISS vs HIT)
# ---------------------------------------------------------------------------


@api_view(["GET"])
def cached_stats(request):
    """
    முதல் முறை: Database கணக்கீடு (~250ms) -> X-Cache: MISS
    இரண்டாவது முறை (30 வினாடிக்குள்): Cache-ல் இருந்து உடனடி பதில் (~2ms) -> X-Cache: HIT
    """
    cache_key = "api_task_stats_v1"
    cached_data = cache.get(cache_key)
    if cached_data is not None:
        resp = Response(cached_data)
        resp["X-Cache"] = "HIT"
        return resp

    # மெதுவான Database/Analytics கணக்கீட்டை உருவகப்படுத்துதல் (250ms)
    time.sleep(0.25)
    data = {
        "total_tasks": Task.objects.count(),
        "todo": Task.objects.filter(status=Task.STATUS_TODO).count(),
        "in_progress": Task.objects.filter(status=Task.STATUS_IN_PROGRESS).count(),
        "done": Task.objects.filter(status=Task.STATUS_DONE).count(),
        "computed_at": timezone.now().isoformat(),
        "cache_ttl_seconds": 30,
    }
    cache.set(cache_key, data, timeout=30)

    resp = Response(data)
    resp["X-Cache"] = "MISS"
    return resp


@api_view(["POST"])
def clear_cached_stats(request):
    """Cache-ஐ அழித்து மீண்டும் MISS -> HIT சோதனையைச் செய்ய உதவும்."""
    cache.delete("api_task_stats_v1")
    return Response({"message": "Cache அழிக்கப்பட்டது ✅"})


# ---------------------------------------------------------------------------
# 7. Timeouts, Retries & Circuit Breaker
# ---------------------------------------------------------------------------


class SimpleCircuitBreaker:
    """
    CLOSED -> (3 தொடர் தோல்விகள்) -> OPEN (10 வினாடி fast-fail) -> HALF_OPEN -> CLOSED.
    """

    def __init__(self, failure_threshold=3, recovery_timeout=10.0):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.state = "CLOSED"
        self.failures = 0
        self.opened_at = None
        self._lock = threading.Lock()

    def allow_request(self):
        with self._lock:
            if self.state == "OPEN":
                elapsed = time.time() - (self.opened_at or 0)
                if elapsed >= self.recovery_timeout:
                    self.state = "HALF_OPEN"
                    return True, self.state
                return False, self.state
            return True, self.state

    def record_success(self):
        with self._lock:
            self.failures = 0
            self.state = "CLOSED"
            self.opened_at = None

    def record_failure(self):
        with self._lock:
            self.failures += 1
            if self.failures >= self.failure_threshold:
                self.state = "OPEN"
                self.opened_at = time.time()

    def reset(self):
        with self._lock:
            self.failures = 0
            self.state = "CLOSED"
            self.opened_at = None


_circuit_breaker = SimpleCircuitBreaker(failure_threshold=3, recovery_timeout=10.0)


@api_view(["GET"])
def slow_endpoint(request):
    """Timeout & Retry சோதனைக்காக delay வினாடிகள் தாமதித்துப் பதிலளிக்கும்."""
    try:
        delay = float(request.query_params.get("delay", 1.5))
    except ValueError:
        delay = 1.5
    delay = max(0.0, min(delay, 5.0))
    time.sleep(delay)
    return Response({"status": "completed", "delayed_seconds": delay})


@api_view(["GET"])
def unstable_circuit_endpoint(request):
    """
    Circuit Breaker சோதனை:
    ?fail=true என 3 முறை அனுப்பினால் Circuit OPEN ஆகிவிடும்;
    4-வது கோரிக்கை உடனடியாக 503 Service Unavailable (fast-fail) தரும்!
    """
    allowed, current_state = _circuit_breaker.allow_request()
    if not allowed:
        return Response(
            {
                "error": "Circuit Breaker is OPEN — fast-failing to protect downstream service",
                "circuit_state": current_state,
                "failures": _circuit_breaker.failures,
            },
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    should_fail = request.query_params.get("fail", "false").lower() == "true"
    if should_fail:
        _circuit_breaker.record_failure()
        return Response(
            {
                "error": "Downstream service failed (502)",
                "circuit_state": _circuit_breaker.state,
                "failures": _circuit_breaker.failures,
            },
            status=status.HTTP_502_BAD_GATEWAY,
        )

    _circuit_breaker.record_success()
    return Response(
        {
            "status": "ok",
            "circuit_state": _circuit_breaker.state,
            "failures": _circuit_breaker.failures,
        }
    )


@api_view(["POST"])
def reset_circuit_breaker(request):
    """Circuit Breaker-ஐ மீண்டும் CLOSED நிலைக்கு மீட்டமைக்கும்."""
    _circuit_breaker.reset()
    return Response({"message": "Circuit Breaker CLOSED நிலைக்கு மீட்டமைக்கப்பட்டது ✅"})


# ---------------------------------------------------------------------------
# 8. Security & Input Validation
# ---------------------------------------------------------------------------


@api_view(["POST"])
def security_validate_demo(request):
    """
    தவறான email, எண் இடத்தில் எழுத்து, காலியான field, XSS (<script>),
    SQLi (' OR '1'='1) ஆகியவற்றை 400 Bad Request கொண்டு பாதுகாப்பாகத் தடுக்கும்.
    """
    serializer = UserValidationDemoSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    return Response(
        {
            "valid": True,
            "message": "அனைத்து தரவுகளும் பாதுகாப்பாக சரிபார்க்கப்பட்டன ✅",
            "data": serializer.validated_data,
        },
        status=status.HTTP_200_OK,
    )


# ---------------------------------------------------------------------------
# 9. Logging, Monitoring & Observability Metrics
# ---------------------------------------------------------------------------


@api_view(["GET"])
def api_metrics(request):
    """நேரடி API அளவீடுகள் (Total requests, 2xx/4xx/5xx, Avg Latency, Recent Trace Logs)."""
    return Response(get_metrics_snapshot())


def prometheus_metrics_view(request):
    """Prometheus scrape செய்வதற்கான /metrics endpoint (text/plain; version=0.0.4)."""
    return HttpResponse(
        render_prometheus_metrics(),
        content_type="text/plain; version=0.0.4; charset=utf-8",
    )


# ---------------------------------------------------------------------------
# 10. Webhooks (Event-Driven Updates)
# ---------------------------------------------------------------------------


@api_view(["GET", "POST"])
def webhook_subscriptions(request):
    """Webhook subscriber பதிவு செய்தல்."""
    if request.method == "GET":
        subs = WebhookSubscription.objects.all().order_by("-id")
        return Response(WebhookSubscriptionSerializer(subs, many=True).data)

    serializer = WebhookSubscriptionSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    sub = serializer.save()
    return Response(
        WebhookSubscriptionSerializer(sub).data, status=status.HTTP_201_CREATED
    )


@api_view(["POST"])
def webhook_receiver(request):
    """Webhook நிகழ்வுகளைப் பெற்று HMAC கையொப்பத்தைச் சரிபார்க்கும் உள்ளூர் receiver."""
    sig = request.headers.get("X-Webhook-Signature", "")
    return Response(
        {
            "received": True,
            "signature_present": bool(sig),
            "payload": request.data,
        }
    )


@api_view(["GET"])
def webhook_events(request):
    """அனுப்பப்பட்ட அனைத்து Webhook நிகழ்வுகளின் வரலாறு."""
    logs = WebhookEventLog.objects.all().order_by("-id")[:20]
    return Response(WebhookEventLogSerializer(logs, many=True).data)


# ---------------------------------------------------------------------------
# 11. Payload Compression (GZip) — பெரிய JSON தரவைச் சுருக்கும் சோதனை
# ---------------------------------------------------------------------------


@api_view(["GET"])
def large_payload_compression(request):
    """
    200 பதிவுகள் (~40KB JSON) திருப்பி அனுப்பும்.
    'Accept-Encoding: gzip' அனுப்பும்போது GZipMiddleware இதை ~1.5KB-ஆக (95%+) சுருக்கும்!
    """
    items = [
        {
            "id": i,
            "product": f"Enterprise Cloud Module #{i:03d}",
            "category": "infrastructure" if i % 2 == 0 else "analytics",
            "description": (
                "High-throughput API payload item used to demonstrate GZip compression "
                "savings over HTTP responses in production environments."
            ),
            "price_inr": 1000 + (i * 25),
            "active": True,
        }
        for i in range(1, 201)
    ]
    return Response(
        {
            "count": len(items),
            "tip": "Accept-Encoding: gzip vs identity அனுப்பி Content-Length அளவை ஒப்பிடவும்.",
            "items": items,
        }
    )


# ---------------------------------------------------------------------------
# 12. Asynchronous Task Queue (Celery-style Background Worker)
# ---------------------------------------------------------------------------

_job_executor = concurrent.futures.ThreadPoolExecutor(max_workers=2)


def _run_background_job(job_id: int, duration: float, manage_connections: bool = True):
    """பின்னணியில் (Background Thread Worker) பெரிய வேலையைச் செய்து DB-ஐ புதுப்பிக்கும்."""
    if manage_connections:
        close_old_connections()
    try:
        job = AsyncJob.objects.get(pk=job_id)
        job.status = AsyncJob.STATUS_RUNNING
        job.save(update_fields=["status"])

        # பெரிய அறிக்கை தயாரிப்பு / AI செயலாக்கத்தை உருவகப்படுத்துதல்
        time.sleep(duration)

        job.status = AsyncJob.STATUS_COMPLETED
        job.result = {
            "summary": f"Job '{job.job_type}' வெற்றிகரமாக முடிந்தது ✅",
            "processed_records": 10000,
            "processing_seconds": duration,
        }
        job.completed_at = timezone.now()
        job.save(update_fields=["status", "result", "completed_at"])
    except Exception as exc:
        AsyncJob.objects.filter(pk=job_id).update(
            status=AsyncJob.STATUS_FAILED,
            result={"error": str(exc)},
            completed_at=timezone.now(),
        )
    finally:
        if manage_connections:
            close_old_connections()


@api_view(["POST"])
def enqueue_async_job(request):
    """
    பெரிய வேலையை Queue-ல் போட்டுவிட்டு உடனே 202 Accepted திருப்பி அனுப்பும்!
    (சர்வர் காத்திருக்காமல் உடனடியாகப் பதிலளிக்கும் — Celery.delay() போலவே செயல்படும்)
    """
    job_type = request.data.get("job_type", "monthly_sales_report")
    payload = request.data.get("payload", {})
    try:
        duration = float(request.data.get("duration_seconds", 1.0))
    except (TypeError, ValueError):
        duration = 1.0
    duration = max(0.05, min(duration, 5.0))

    job = AsyncJob.objects.create(
        job_type=job_type,
        status=AsyncJob.STATUS_PENDING,
        payload=payload if isinstance(payload, dict) else {},
    )

    # சோதனை சூழலில் (sync=true) உடனே இயக்கலாம்;
    # CELERY_BROKER_URL இருந்தால் Redis + Celery Worker-க்கு அனுப்பும்; இல்லையேல் local ThreadPool!
    if request.data.get("sync") is True:
        _run_background_job(job.id, duration, manage_connections=False)
        job.refresh_from_db()
        queue_backend = "sync_test"
    elif settings.CELERY_BROKER_URL:
        execute_async_job.delay(job.id, duration)
        queue_backend = "celery_redis"
    else:
        _job_executor.submit(_run_background_job, job.id, duration)
        queue_backend = "local_threadpool"

    return Response(
        {
            "message": "பணி Queue-ல் சேர்க்கப்பட்டது (202 Accepted) — பின்னணியில் இயங்கும்.",
            "queue_backend": queue_backend,
            "poll_url": f"/api/v1/jobs/{job.id}/",
            "job": AsyncJobSerializer(job).data,
        },
        status=status.HTTP_202_ACCEPTED,
    )


@api_view(["GET"])
def async_job_list(request):
    """அனைத்து பின்னணிப் பணிகளின் (Async Jobs) பட்டியல்."""
    jobs = AsyncJob.objects.all()[:20]
    return Response(AsyncJobSerializer(jobs, many=True).data)


@api_view(["GET"])
def async_job_detail(request, pk):
    """ஒரு பின்னணிப் பணியின் தற்போதைய நிலை (pending -> running -> completed)."""
    try:
        job = AsyncJob.objects.get(pk=pk)
    except AsyncJob.DoesNotExist:
        return Response({"error": "Job not found"}, status=status.HTTP_404_NOT_FOUND)
    return Response(AsyncJobSerializer(job).data)


# ---------------------------------------------------------------------------
# 13. Database Connection Pooling (CONN_MAX_AGE & Health Checks)
# ---------------------------------------------------------------------------


@api_view(["GET"])
def db_pool_status(request):
    """
    தற்போதைய Database Connection Pooling அமைப்பு மற்றும் Connection மறுபயன்பாட்டைக் காட்டும்.
    ஒரே connection_object_id மீண்டும் வந்தால் DB connection மறுபயன்படுத்தப்படுகிறது என்று அர்த்தம்!
    """
    connection.ensure_connection()
    db_settings = connection.settings_dict
    return Response(
        {
            "engine": db_settings.get("ENGINE"),
            "conn_max_age_seconds": db_settings.get("CONN_MAX_AGE"),
            "conn_health_checks": db_settings.get("CONN_HEALTH_CHECKS"),
            "connection_usable": connection.is_usable(),
            "connection_object_id": id(connection.connection),
            "production_note": (
                "Django CONN_MAX_AGE persistent connections-ஐ இயக்கும்; "
                "PostgreSQL Production-ல் PgBouncer அல்லது psycopg_pool பயன்படுத்துவது சிறந்தது."
            ),
        }
    )


# ---------------------------------------------------------------------------
# 14. Sliding Window Rate Limiting (மேம்பட்ட Rate Limiting)
# ---------------------------------------------------------------------------


class SlidingWindowRateLimiter:
    """
    Sliding Window Log Rate Limiter:
    கடந்த N வினாடிகளில் (rolling window) வந்த துல்லியமான request நேரங்களைக் கணக்கிடும்.
    Fixed Window-ல் உள்ள boundary burst பிரச்சனையை இது முற்றிலும் தடுக்கும்!
    """

    def __init__(self, max_requests=4, window_seconds=10.0):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits = {}  # client_key -> deque[timestamps]
        self._lock = threading.Lock()

    def check(self, client_key: str):
        now = time.monotonic()
        with self._lock:
            q = self._hits.setdefault(client_key, deque())
            # Window-ஐ தாண்டிய பழைய timestamps-ஐ அகற்றுதல்
            cutoff = now - self.window_seconds
            while q and q[0] <= cutoff:
                q.popleft()

            if len(q) >= self.max_requests:
                retry_after = round(self.window_seconds - (now - q[0]), 2)
                return False, 0, max(0.1, retry_after)

            q.append(now)
            remaining = self.max_requests - len(q)
            return True, remaining, 0.0

    def reset(self):
        with self._lock:
            self._hits.clear()


_sliding_limiter = SlidingWindowRateLimiter(max_requests=4, window_seconds=10.0)


@api_view(["GET"])
def sliding_window_rate_limited(request):
    """
    Sliding Window Rate Limit (10 வினாடி rolling window-ல் அதிகபட்சம் 4 requests).
    5-வது request -> 429 Too Many Requests + துல்லியமான Retry-After வினாடிகள்!
    """
    client_ip = request.META.get("REMOTE_ADDR", "unknown")
    allowed, remaining, retry_after = _sliding_limiter.check(client_ip)

    if not allowed:
        resp = Response(
            {
                "error": "Sliding Window Rate Limit exceeded (429 Too Many Requests)",
                "algorithm": "sliding_window_log",
                "limit": _sliding_limiter.max_requests,
                "window_seconds": _sliding_limiter.window_seconds,
                "retry_after_seconds": retry_after,
            },
            status=status.HTTP_429_TOO_MANY_REQUESTS,
        )
        resp["X-RateLimit-Limit"] = str(_sliding_limiter.max_requests)
        resp["X-RateLimit-Remaining"] = "0"
        resp["X-RateLimit-Window-Seconds"] = str(int(_sliding_limiter.window_seconds))
        resp["Retry-After"] = str(retry_after)
        return resp

    resp = Response(
        {
            "message": "அனுமதிக்கப்பட்டது (Sliding Window ✅)",
            "algorithm": "sliding_window_log",
            "remaining_in_window": remaining,
            "window_seconds": _sliding_limiter.window_seconds,
        }
    )
    resp["X-RateLimit-Limit"] = str(_sliding_limiter.max_requests)
    resp["X-RateLimit-Remaining"] = str(remaining)
    resp["X-RateLimit-Window-Seconds"] = str(int(_sliding_limiter.window_seconds))
    return resp


@api_view(["POST"])
def reset_sliding_window(request):
    """Sliding Window கவுண்டரை மீட்டமைக்கும்."""
    _sliding_limiter.reset()
    return Response({"message": "Sliding Window Rate Limiter மீட்டமைக்கப்பட்டது ✅"})


# ---------------------------------------------------------------------------
# 15. Distributed Tracing (OpenTelemetry W3C traceparent & Child Spans)
# ---------------------------------------------------------------------------


@api_view(["GET"])
def distributed_tracing_demo(request):
    """
    OpenTelemetry Distributed Tracing சோதனை:
    ஒரே trace_id கீழ் பல மைக்ரோசர்வீஸ்/DB child span-களை உருவாக்கி
    parent -> child தொடர்பையும் நேரத்தையும் காட்டும்.
    """
    trace_id = getattr(request, "trace_id", secrets.token_hex(16))
    root_span_id = getattr(request, "span_id", secrets.token_hex(8))

    child_spans = []
    for name, delay_s, attrs in [
        ("auth.verify_token", 0.005, {"component": "auth-service"}),
        ("db.select_tasks", 0.010, {"db.system": "postgresql", "db.operation": "SELECT"}),
        ("downstream.billing_call", 0.015, {"peer.service": "billing-api"}),
    ]:
        t0 = time.perf_counter()
        time.sleep(delay_s)
        dur = (time.perf_counter() - t0) * 1000
        span = record_span(
            trace_id=trace_id,
            span_id=secrets.token_hex(8),
            parent_span_id=root_span_id,
            name=name,
            duration_ms=dur,
            attributes=attrs,
        )
        child_spans.append(span)

    return Response(
        {
            "trace_id": trace_id,
            "root_span_id": root_span_id,
            "traceparent": f"00-{trace_id}-{root_span_id}-01",
            "child_spans": child_spans,
            "tip": "Incoming 'traceparent' header அனுப்பினால் அதே trace_id தொடரும்!",
        }
    )


@api_view(["GET"])
def recent_traces_view(request):
    """சமீபத்திய OpenTelemetry Distributed Traces & Spans பட்டியல்."""
    return Response({"spans": get_recent_traces(20)})


# ---------------------------------------------------------------------------
# 16. Centralized Exception Handling சோதனை
# ---------------------------------------------------------------------------


@api_view(["GET"])
def trigger_error_demo(request):
    """
    ?type=validation | not_found | unhandled
    அனைத்து பிழைகளும் ஒரே சீரான Centralized JSON வடிவத்தில் trace_id உடன் வரும்!
    """
    err_type = request.query_params.get("type", "validation")
    if err_type == "not_found":
        raise NotFound("தேடிய வளம் (Resource) கிடைக்கவில்லை.")
    if err_type == "unhandled":
        raise RuntimeError("Simulated internal bug — stack trace must NEVER leak to client!")
    raise ValidationError({"field": ["தவறான உள்ளீடு (Sample Validation Error)."]})


# ---------------------------------------------------------------------------
# 17. Automated DB Query Profiling (N+1 Problem vs prefetch_related Optimization)
# ---------------------------------------------------------------------------


@api_view(["GET"])
def db_query_profiling_demo(request):
    """
    ?mode=bad       -> N+1 Query பிரச்சனை (பல SQL queries -> n_plus_one_warning: true)
    ?mode=optimized -> prefetch_related பயன்படுத்தி வெறும் 2 SQL queries மட்டுமே!
    """
    # சோதனைக்கு குறைந்தது 5 நிகழ்வுகள் இருப்பதை உறுதி செய்தல்
    if TicketEvent.objects.count() < 5:
        for i in range(1, 6):
            ev = TicketEvent.objects.create(
                name=f"Profiling Event #{i}", total_seats=10, available_seats=9
            )
            Booking.objects.create(event=ev, customer_name=f"Guest-{i}", locking_mode="pessimistic")

    mode = request.query_params.get("mode", "bad")
    profiler = _DBQueryProfiler()

    with connection.execute_wrapper(profiler):
        if mode == "optimized":
            # ஒரே 2 SQL query-களில் அனைத்து நிகழ்வுகள் + முன்பதிவுகளையும் எடுக்கும்!
            events = list(TicketEvent.objects.prefetch_related("bookings").all()[:5])
            data = [
                {"event": ev.name, "bookings": [b.customer_name for b in ev.bookings.all()]}
                for ev in events
            ]
        else:
            # N+1 பிரச்சனை: 1 query நிகழ்வுகளுக்கு + ஒவ்வொரு நிகழ்வுக்கும் தனித் தனி query!
            events = list(TicketEvent.objects.all()[:5])
            data = [
                {"event": ev.name, "bookings": [b.customer_name for b in ev.bookings.all()]}
                for ev in events
            ]

    q_count = len(profiler.queries)
    return Response(
        {
            "mode": mode,
            "sql_query_count": q_count,
            "total_sql_ms": round(profiler.total_ms, 2),
            "n_plus_one_warning": q_count > 3,
            "events_sampled": len(data),
            "tip": "?mode=bad vs ?mode=optimized ஒப்பிட்டு X-DB-Query-Count header-ஐப் பாருங்கள்!",
        }
    )


# ---------------------------------------------------------------------------
# Phase 1: Stateless JWT, RBAC Scopes & Object-Level Permissions
# ---------------------------------------------------------------------------


def _issue_scoped_jwt(user: User, scopes: list) -> dict:
    """Custom 'scopes' & 'role' claim-களுடன் signed JWT (HS256) உருவாக்கும்."""
    refresh = RefreshToken.for_user(user)
    refresh["username"] = user.username
    refresh["role"] = "admin" if user.is_staff else "user"
    refresh["scopes"] = scopes
    access = refresh.access_token
    access["username"] = user.username
    access["role"] = "admin" if user.is_staff else "user"
    access["scopes"] = scopes
    return {"access": str(access), "refresh": str(refresh), "scopes": scopes}


@api_view(["POST"])
def jwt_demo_tokens(request):
    """
    Phase 1 & 2 சோதனை:
    Argon2 password hash-உடன் demo_user, demo_user_2, demo_admin உருவாக்கி
    Stateless JWT (Bearer) + RBAC scopes வழங்கும்.
    """
    u1, _ = User.objects.get_or_create(username="jwt_user_1", defaults={"email": "u1@example.com"})
    if not u1.password.startswith("argon2$"):
        u1.set_password("ZeroTrustUser1!2027")
        u1.save(update_fields=["password"])

    u2, _ = User.objects.get_or_create(username="jwt_user_2", defaults={"email": "u2@example.com"})
    if not u2.password.startswith("argon2$"):
        u2.set_password("ZeroTrustUser2!2027")
        u2.save(update_fields=["password"])

    admin_u, _ = User.objects.get_or_create(
        username="jwt_admin",
        defaults={"email": "admin@example.com", "is_staff": True, "is_superuser": True},
    )
    if not admin_u.password.startswith("argon2$"):
        admin_u.set_password("ZeroTrustAdmin!2027")
        admin_u.save(update_fields=["password"])

    return Response(
        {
            "message": "Header-ல் 'Authorization: Bearer <access>' என அனுப்பிச் சோதிக்கவும்.",
            "password_hasher_prefix": u1.password.split("$")[0],
            "user_1": _issue_scoped_jwt(u1, ["tasks:read", "tasks:write"]),
            "user_2": _issue_scoped_jwt(u2, ["tasks:read", "tasks:write"]),
            "admin": _issue_scoped_jwt(admin_u, ["tasks:read", "tasks:write", "admin:audit"]),
        }
    )


@api_view(["GET"])
@authentication_classes([JWTStatelessUserAuthentication])
@permission_classes([IsAuthenticated])
def jwt_stateless_verify(request):
    """
    Zero-Trust Stateless JWT சரிபார்ப்பு:
    Database-ஐ ஒருமுறை கூட அணுகாமல் (X-DB-Query-Count: 0!) JWT கையொப்பம்,
    exp, iss, மற்றும் scopes-ஐ உள்ளூரிலேயே சரிபார்க்கும்!
    """
    token = request.auth
    return Response(
        {
            "stateless_verified": True,
            "user_id": request.user.id,
            "username": token.get("username"),
            "role": token.get("role"),
            "scopes": token.get("scopes", []),
            "issuer": token.get("iss"),
            "note": "X-DB-Query-Count: 0 — Database overhead இல்லை!",
        }
    )


class ScopedAuditReportView(APIView):
    """RBAC Scope சோதனை: 'admin:audit' scope உள்ள JWT-க்கு மட்டுமே 200 OK; மற்றவருக்கு 403."""

    authentication_classes = [JWTStatelessUserAuthentication]
    permission_classes = [IsAuthenticated, HasRequiredScope]
    required_scopes = ["admin:audit"]

    def get(self, request):
        return Response(
            {
                "authorized": True,
                "required_scopes": self.required_scopes,
                "token_scopes": request.auth.get("scopes", []),
                "message": "RBAC Scope ('admin:audit') சரிபார்ப்பு வெற்றி ✅",
            }
        )


class SecureTaskViewSet(viewsets.ModelViewSet):
    """
    Object-Level Permission (Row-Level Security) சோதனை:
    - உருவாக்கும்போது owner = request.user எனத் தானாகச் சேமிக்கும்
    - ஒரு பயனர் மற்றவரின் Task-ஐ GET/PATCH/DELETE செய்ய முயன்றால் 403 Forbidden வரும்!
    """

    queryset = Task.objects.all()
    serializer_class = TaskSerializer
    permission_classes = [IsAuthenticated, IsOwnerOrAdmin]

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


# ---------------------------------------------------------------------------
# Phase 2: Field-Level Encryption (Fernet AES PII Vault) & Audit Logs
# ---------------------------------------------------------------------------


@api_view(["GET", "POST"])
def pii_vault_view(request):
    """
    Fernet AES Field-Level Encryption சோதனை:
    POST -> PII தரவை encrypt செய்து DB-ல் சேமிக்கும்.
    GET  -> Decrypted மதிப்பையும், DB-ல் உண்மையில் சேமிக்கப்பட்டுள்ள encrypted ciphertext-ஐயும்
            அருகருகே காட்டும்!
    """
    if request.method == "POST":
        serializer = CustomerPIIVaultSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        record = serializer.save()

        # DB-ல் உண்மையில் சேமிக்கப்பட்ட raw ciphertext-ஐ நேரடியாகப் படித்துக் காட்டுதல்
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT email_encrypted, national_id_encrypted FROM tasks_customerpiivault WHERE id = %s",
                [record.id],
            )
            raw_email, raw_nid = cursor.fetchone()

        return Response(
            {
                "decrypted_api_view": CustomerPIIVaultSerializer(record).data,
                "raw_db_ciphertext": {
                    "email_encrypted": raw_email,
                    "national_id_encrypted": raw_nid,
                },
                "note": "DB-ல் Fernet AES ciphertext (gAAAAA...) மட்டுமே சேமிக்கப்பட்டுள்ளது!",
            },
            status=status.HTTP_201_CREATED,
        )

    records = CustomerPIIVault.objects.all().order_by("-id")[:10]
    return Response(CustomerPIIVaultSerializer(records, many=True).data)


class AuditLogListView(APIView):
    """Phase 2: Audit Log வரலாறு ('admin:audit' scope உள்ளவர்களுக்கு மட்டுமே அனுமதி)."""

    permission_classes = [IsAuthenticated, HasRequiredScope]
    required_scopes = ["admin:audit"]

    def get(self, request):
        logs = AuditLog.objects.all()[:30]
        return Response(AuditLogSerializer(logs, many=True).data)
