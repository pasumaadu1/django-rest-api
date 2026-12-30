"""Django REST API-க்கான தானியங்கி சோதனைகள் (Automated API Tests)."""
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Task


class HealthCheckAPITest(APITestCase):
    """Health check endpoint சரியாக இயங்குகிறதா எனச் சோதிக்கும்."""

    def test_health_check_returns_ok(self):
        url = reverse("health-check")
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "ok")
        self.assertEqual(response.data["service"], "django-rest-api")


class TaskAPITest(APITestCase):
    """Task CRUD endpoint-கள் அனைத்தையும் சோதிக்கும்."""

    def setUp(self):
        self.list_url = reverse("task-list")
        self.task = Task.objects.create(
            title="Setup Ubuntu WSL",
            description="Run Django REST API on Ubuntu WSL",
            status=Task.STATUS_IN_PROGRESS,
            priority=Task.PRIORITY_HIGH,
        )
        self.detail_url = reverse("task-detail", args=[self.task.id])

    def test_list_tasks(self):
        """அனைத்து பணிகளையும் பட்டியலிடும் சோதனை."""
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["title"], "Setup Ubuntu WSL")

    def test_create_task(self):
        """புதிய பணி உருவாக்கும் சோதனை."""
        payload = {
            "title": "Configure GitHub Actions",
            "description": "Automate Django tests on push",
            "status": "todo",
            "priority": "high",
        }
        response = self.client.post(self.list_url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Task.objects.count(), 2)
        self.assertEqual(response.data["title"], payload["title"])

    def test_retrieve_task(self):
        """ஒரு குறிப்பிட்ட பணியின் விவரத்தைப் பெறும் சோதனை."""
        response = self.client.get(self.detail_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["id"], self.task.id)

    def test_partial_update_task(self):
        """பணியின் நிலையை (status) PATCH வழியாக புதுப்பிக்கும் சோதனை."""
        response = self.client.patch(
            self.detail_url, {"status": "done"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, Task.STATUS_DONE)

    def test_delete_task(self):
        """பணியை நீக்கும் சோதனை."""
        response = self.client.delete(self.detail_url)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(Task.objects.count(), 0)

    def test_filter_tasks_by_status(self):
        """status query parameter கொண்டு வடிகட்டும் சோதனை."""
        Task.objects.create(title="Done task", status=Task.STATUS_DONE)
        response = self.client.get(f"{self.list_url}?status=done")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["title"], "Done task")

    def test_create_task_rejects_blank_title(self):
        """காலியான தலைப்பை நிராகரிக்கும் சோதனை."""
        response = self.client.post(
            self.list_url, {"title": "   "}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
