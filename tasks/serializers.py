"""
API Serializer-கள்:
- TaskSerializer (v1) & TaskV2Serializer (v2 - API Versioning)
- UserValidationDemoSerializer (Input Validation & XSS/SQLi தடுப்பு)
- TicketEvent, Booking, Payment, Webhook Serializer-கள்
"""
import re
from rest_framework import serializers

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

# ஆபத்தான XSS மற்றும் SQL Injection வடிவங்களைக் கண்டறியும் Regex
XSS_PATTERN = re.compile(r"<\s*script\b|javascript:", re.IGNORECASE)
SQLI_PATTERN = re.compile(
    r"('\s*or\s*'?\d+'?\s*=\s*'?\d+|--|;\s*drop\s+table)", re.IGNORECASE
)


def reject_unsafe_text(value: str, field_name: str) -> str:
    """XSS மற்றும் SQL Injection போன்ற ஆபத்தான உள்ளீடுகளைத் தடுக்கும்."""
    if XSS_PATTERN.search(value):
        raise serializers.ValidationError(
            f"{field_name}-ல் அனுமதிக்கப்படாத Script/XSS உள்ளீடு கண்டறியப்பட்டது."
        )
    if SQLI_PATTERN.search(value):
        raise serializers.ValidationError(
            f"{field_name}-ல் அனுமதிக்கப்படாத SQL Injection வடிவம் கண்டறியப்பட்டது."
        )
    return value


class TaskSerializer(serializers.ModelSerializer):
    """v1 Task Serializer."""

    class Meta:
        model = Task
        fields = [
            "id",
            "title",
            "description",
            "status",
            "priority",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_title(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Title காலியாக இருக்கக் கூடாது.")
        return reject_unsafe_text(cleaned, "title")

    def validate_description(self, value: str) -> str:
        return reject_unsafe_text(value, "description")


class TaskV2Serializer(TaskSerializer):
    """v2 Task Serializer — பழைய v1-ஐ பாதிக்காமல் புதிய fields சேர்க்கப்பட்டுள்ளது."""

    api_version = serializers.SerializerMethodField()
    is_completed = serializers.SerializerMethodField()
    summary = serializers.SerializerMethodField()

    class Meta(TaskSerializer.Meta):
        fields = TaskSerializer.Meta.fields + [
            "api_version",
            "is_completed",
            "summary",
        ]

    def get_api_version(self, obj) -> str:
        return "v2"

    def get_is_completed(self, obj) -> bool:
        return obj.status == Task.STATUS_DONE

    def get_summary(self, obj) -> str:
        return f"[{obj.priority.upper()}] {obj.title} ({obj.status})"


class UserValidationDemoSerializer(serializers.Serializer):
    """Security & Input Validation சோதனைக்கான கண்டிப்பான Serializer."""

    name = serializers.CharField(min_length=2, max_length=80)
    email = serializers.EmailField()
    age = serializers.IntegerField(min_value=1, max_value=120)
    bio = serializers.CharField(required=False, allow_blank=True, default="")

    def validate_name(self, value: str) -> str:
        return reject_unsafe_text(value.strip(), "name")

    def validate_bio(self, value: str) -> str:
        return reject_unsafe_text(value, "bio")


class TicketEventSerializer(serializers.ModelSerializer):
    bookings_count = serializers.IntegerField(
        source="bookings.count", read_only=True
    )

    class Meta:
        model = TicketEvent
        fields = [
            "id",
            "name",
            "total_seats",
            "available_seats",
            "version",
            "bookings_count",
            "created_at",
        ]
        read_only_fields = ["id", "version", "bookings_count", "created_at"]


class BookingSerializer(serializers.ModelSerializer):
    class Meta:
        model = Booking
        fields = ["id", "event", "customer_name", "locking_mode", "created_at"]
        read_only_fields = ["id", "created_at"]


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = [
            "id",
            "idempotency_key",
            "customer_email",
            "amount",
            "currency",
            "status",
            "created_at",
        ]
        read_only_fields = ["id", "idempotency_key", "status", "created_at"]

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("Amount 0-ஐ விட அதிகமாக இருக்க வேண்டும்.")
        return value


class WebhookSubscriptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = WebhookSubscription
        fields = ["id", "target_url", "event_type", "is_active", "created_at"]
        read_only_fields = ["id", "created_at"]


class WebhookEventLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = WebhookEventLog
        fields = [
            "id",
            "event_type",
            "target_url",
            "payload",
            "signature",
            "delivered",
            "response_status",
            "created_at",
        ]


class AsyncJobSerializer(serializers.ModelSerializer):
    class Meta:
        model = AsyncJob
        fields = [
            "id",
            "job_type",
            "status",
            "payload",
            "result",
            "created_at",
            "completed_at",
        ]
        read_only_fields = ["id", "status", "result", "created_at", "completed_at"]


class CustomerPIIVaultSerializer(serializers.ModelSerializer):
    class Meta:
        model = CustomerPIIVault
        fields = [
            "id",
            "customer_name",
            "email_encrypted",
            "national_id_encrypted",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]


class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = ["id", "action", "model_name", "object_id", "actor", "changes", "created_at"]
