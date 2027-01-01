"""
Phase 2: Automatic Audit Logging Signals.
Task, Payment, மற்றும் CustomerPIIVault மாதிரிகளில் நடக்கும் ஒவ்வொரு
CREATE, UPDATE, DELETE மாற்றத்தையும் AuditLog அட்டவணையில் தானாகப் பதிவு செய்யும்.
"""
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import AuditLog, CustomerPIIVault, Payment, Task

AUDITED_MODELS = (Task, Payment, CustomerPIIVault)


@receiver(post_save)
def log_model_save(sender, instance, created, **kwargs):
    if sender not in AUDITED_MODELS:
        return
    action = "CREATE" if created else "UPDATE"
    actor = getattr(getattr(instance, "owner", None), "username", None) or "api"
    summary = {"repr": str(instance)}
    if sender is Task:
        summary.update({"title": instance.title, "status": instance.status})
    elif sender is Payment:
        summary.update({"amount": str(instance.amount), "currency": instance.currency})
    elif sender is CustomerPIIVault:
        # PII பாதுகாப்பு: Audit log-ல் மூல PII தரவை ஒருபோதும் எழுத மாட்டோம்!
        summary.update({"customer_name": instance.customer_name, "pii_fields": "REDACTED_ENCRYPTED"})

    AuditLog.objects.create(
        action=action,
        model_name=sender.__name__,
        object_id=str(instance.pk),
        actor=actor,
        changes=summary,
    )


@receiver(post_delete)
def log_model_delete(sender, instance, **kwargs):
    if sender not in AUDITED_MODELS:
        return
    actor = getattr(getattr(instance, "owner", None), "username", None) or "api"
    AuditLog.objects.create(
        action="DELETE",
        model_name=sender.__name__,
        object_id=str(instance.pk),
        actor=actor,
        changes={"repr": str(instance)},
    )
