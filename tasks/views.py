"""Task REST API View-கள் மற்றும் Health Check endpoint."""
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .models import Task
from .serializers import TaskSerializer


@api_view(["GET"])
def health_check(request):
    """API சேவை சரியாக இயங்குகிறதா என்பதை சரிபார்க்கும் Health Check endpoint."""
    return Response(
        {
            "status": "ok",
            "service": "django-rest-api",
            "timestamp": timezone.now().isoformat(),
        }
    )


class TaskViewSet(viewsets.ModelViewSet):
    """
    Task CRUD செயல்பாடுகளுக்கான ViewSet:
    - GET    /api/tasks/       (அனைத்து பணிகளையும் பட்டியலிடல் + status/priority வடிகட்டல்)
    - POST   /api/tasks/       (புதிய பணி உருவாக்குதல்)
    - GET    /api/tasks/{id}/  (ஒரு பணியின் விவரம்)
    - PUT    /api/tasks/{id}/  (முழுமையாக புதுப்பித்தல்)
    - PATCH  /api/tasks/{id}/  (பகுதியாக புதுப்பித்தல்)
    - DELETE /api/tasks/{id}/  (பணியை நீக்குதல்)
    """

    serializer_class = TaskSerializer

    def get_queryset(self):
        """விருப்ப Query parameters (status, priority) கொண்டு தரவுகளை வடிகட்டும்."""
        queryset = Task.objects.all()
        status_param = self.request.query_params.get("status")
        priority_param = self.request.query_params.get("priority")

        if status_param:
            queryset = queryset.filter(status=status_param)
        if priority_param:
            queryset = queryset.filter(priority=priority_param)
        return queryset
