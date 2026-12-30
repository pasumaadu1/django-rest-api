"""முதன்மை URL ரூட்டிங் அமைப்பு (API + OpenAPI Schema + Swagger UI + ReDoc)."""
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)
from tasks.views import prometheus_metrics_view

urlpatterns = [
    path("admin/", admin.site.urls),
    # Prometheus Scrape Endpoint (/metrics)
    path("metrics", prometheus_metrics_view, name="prometheus-metrics"),
    path("metrics/", prometheus_metrics_view, name="prometheus-metrics-slash"),
    # OpenAPI 3.0 Schema & Interactive API Documentation
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="schema"),
        name="swagger-ui",
    ),
    path(
        "api/redoc/",
        SpectacularRedocView.as_view(url_name="schema"),
        name="redoc",
    ),
    # அனைத்து API endpoint-களும் /api/ கீழ் இயங்கும்
    path("api/", include("tasks.urls")),
]
