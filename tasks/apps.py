"""tasks செயலிக்கான Django AppConfig (Audit Logging signals-ஐ ஏற்றும்)."""
from django.apps import AppConfig


class TasksConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "tasks"

    def ready(self):
        # Audit Logging signal handler-களைப் பதிவு செய்தல்
        from . import signals  # noqa: F401
