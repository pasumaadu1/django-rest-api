"""அனைத்து மாதிரிகளையும் Django Admin தளத்தில் பதிவு செய்தல்."""
from django.contrib import admin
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


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "owner", "status", "priority", "created_at")
    list_filter = ("status", "priority")
    search_fields = ("title", "description")


admin.site.register(TicketEvent)
admin.site.register(Booking)
admin.site.register(Payment)
admin.site.register(WebhookSubscription)
admin.site.register(WebhookEventLog)
admin.site.register(AsyncJob)
admin.site.register(CustomerPIIVault)
admin.site.register(AuditLog)
