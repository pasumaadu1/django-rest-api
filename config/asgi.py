"""ASGI அமைப்பு (Async server-களுக்கான நுழைவாயில்)."""
import os
from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
application = get_asgi_application()
