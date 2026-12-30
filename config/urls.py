"""முதன்மை URL ரூட்டிங் அமைப்பு."""
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    # அனைத்து API endpoint-களும் /api/ கீழ் இயங்கும்
    path("api/", include("tasks.urls")),
]
