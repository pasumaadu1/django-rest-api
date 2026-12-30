"""Django தொடங்கும் போதே Celery app-ஐ ஏற்றுகிறது (இதனால் @shared_task சரியாக இயங்கும்)."""
from .celery import app as celery_app

__all__ = ("celery_app",)
