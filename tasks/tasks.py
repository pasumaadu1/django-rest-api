"""
Celery பின்னணிப் பணிகள் (Distributed Asynchronous Tasks).
Docker Compose-ல் உள்ள 'celery_worker' container இந்தப் பணிகளை Redis Queue-ல் இருந்து எடுத்து இயக்கும்.
"""
import time
from celery import shared_task
from django.utils import timezone

from .models import AsyncJob


@shared_task(bind=True, max_retries=3, default_retry_delay=5)
def execute_async_job(self, job_id: int, duration: float = 1.0):
    """
    AsyncJob பதிவை எடுத்து, பெரிய வேலையை (எ.கா: அறிக்கை உருவாக்கம்)
    பின்னணியில் செயல்படுத்தி, முடிவை Database-ல் சேமிக்கும்.
    """
    try:
        job = AsyncJob.objects.get(pk=job_id)
        job.status = AsyncJob.STATUS_RUNNING
        job.save(update_fields=["status"])

        time.sleep(duration)

        job.status = AsyncJob.STATUS_COMPLETED
        job.result = {
            "summary": f"Job '{job.job_type}' வெற்றிகரமாக முடிந்தது ✅",
            "executor": "celery_worker",
            "celery_task_id": self.request.id,
            "processed_records": 10000,
            "processing_seconds": duration,
        }
        job.completed_at = timezone.now()
        job.save(update_fields=["status", "result", "completed_at"])
        return job.result
    except Exception as exc:
        AsyncJob.objects.filter(pk=job_id).update(
            status=AsyncJob.STATUS_FAILED,
            result={"error": str(exc), "executor": "celery_worker"},
            completed_at=timezone.now(),
        )
        raise
