"""
Celery மைய அமைப்பு (Asynchronous Task Queue Worker).
Redis-ஐ Message Broker-ஆகப் பயன்படுத்தி பின்னணிப் பணிகளை (Background Tasks) இயக்கும்.
"""
import os
from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("config")
# settings.py-ல் 'CELERY_' எனத் தொடங்கும் அனைத்து அமைப்புகளையும் தானாகப் படிக்கும்
app.config_from_object("django.conf:settings", namespace="CELERY")
# அனைத்து INSTALLED_APPS-களிலும் உள்ள tasks.py கோப்புகளைத் தானாகக் கண்டறியும்
app.autodiscover_tasks()
