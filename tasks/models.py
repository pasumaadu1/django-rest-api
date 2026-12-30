"""
தரவுத்தள மாதிரிகள் (Database Models):
- Task: CRUD, Pagination, Filtering, Sorting, Versioning
- TicketEvent & Booking: Concurrency (Pessimistic & Optimistic Locking)
- Payment: Idempotency (Idempotency-Key)
- WebhookSubscription & WebhookEventLog: Event-driven Webhooks
"""
from django.db import models


class Task(models.Model):
    """ஒரு பணியின் (Task) விவரங்களை சேமிக்கும் மாதிரி."""

    STATUS_TODO = "todo"
    STATUS_IN_PROGRESS = "in_progress"
    STATUS_DONE = "done"

    STATUS_CHOICES = [
        (STATUS_TODO, "To Do"),
        (STATUS_IN_PROGRESS, "In Progress"),
        (STATUS_DONE, "Done"),
    ]

    PRIORITY_LOW = "low"
    PRIORITY_MEDIUM = "medium"
    PRIORITY_HIGH = "high"

    PRIORITY_CHOICES = [
        (PRIORITY_LOW, "Low"),
        (PRIORITY_MEDIUM, "Medium"),
        (PRIORITY_HIGH, "High"),
    ]

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_TODO
    )
    priority = models.CharField(
        max_length=10, choices=PRIORITY_CHOICES, default=PRIORITY_MEDIUM
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"{self.title} ({self.status})"


class TicketEvent(models.Model):
    """Concurrency & Race Condition சோதனைக்கான டிக்கெட் நிகழ்வு மாதிரி."""

    name = models.CharField(max_length=150)
    total_seats = models.PositiveIntegerField(default=1)
    available_seats = models.PositiveIntegerField(default=1)
    # Optimistic Locking-க்கான Version எண்
    version = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"{self.name} (seats={self.available_seats}, v={self.version})"


class Booking(models.Model):
    """முன்பதிவு செய்யப்பட்ட டிக்கெட் பதிவு."""

    event = models.ForeignKey(
        TicketEvent, on_delete=models.CASCADE, related_name="bookings"
    )
    customer_name = models.CharField(max_length=100)
    locking_mode = models.CharField(max_length=30, default="pessimistic")
    created_at = models.DateTimeField(auto_now_add=True)


class Payment(models.Model):
    """Idempotency (Idempotency-Key) சோதனைக்கான கட்டண மாதிரி."""

    idempotency_key = models.CharField(max_length=120, unique=True)
    customer_email = models.EmailField()
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=10, default="INR")
    status = models.CharField(max_length=20, default="succeeded")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"Payment #{self.id} ({self.amount} {self.currency})"


class WebhookSubscription(models.Model):
    """Webhook அறிவிப்புகளைப் பெறும் URL பதிவு."""

    target_url = models.URLField()
    secret = models.CharField(max_length=100, default="demo-webhook-secret")
    event_type = models.CharField(max_length=50, default="payment.succeeded")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)


class WebhookEventLog(models.Model):
    """Webhook வழியாக அனுப்பப்பட்ட மற்றும் பெறப்பட்ட நிகழ்வுகளின் பதிவு."""

    event_type = models.CharField(max_length=50)
    target_url = models.URLField()
    payload = models.JSONField()
    signature = models.CharField(max_length=128)
    delivered = models.BooleanField(default=False)
    response_status = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class AsyncJob(models.Model):
    """Asynchronous Task Queue (Celery-style) பின்னணிப் பணி பதிவு."""

    STATUS_PENDING = "pending"
    STATUS_RUNNING = "running"
    STATUS_COMPLETED = "completed"
    STATUS_FAILED = "failed"

    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_RUNNING, "Running"),
        (STATUS_COMPLETED, "Completed"),
        (STATUS_FAILED, "Failed"),
    ]

    job_type = models.CharField(max_length=80, default="generate_report")
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING
    )
    payload = models.JSONField(default=dict, blank=True)
    result = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"Job #{self.id} ({self.job_type}: {self.status})"

