"""tasks செயலிக்கான API URL ரூட்டிங்."""
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import TaskViewSet, health_check

# DefaultRouter தானாகவே CRUD URL-களை (/tasks/ மற்றும் /tasks/{id}/) உருவாக்கும்
router = DefaultRouter()
router.register(r"tasks", TaskViewSet, basename="task")

urlpatterns = [
    path("health/", health_check, name="health-check"),
    path("", include(router.urls)),
]
