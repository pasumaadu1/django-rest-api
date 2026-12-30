"""Task தரவுத்தள மாதிரி (Database Model)."""
from django.db import models


class Task(models.Model):
    """ஒரு பணியின் (Task) விவரங்களை சேமிக்கும் மாதிரி."""

    STATUS_TODO = "todo"
    STATUS_IN_PROGRESS = "in_progress"
    STATUS_DONE = "done"

    STATUS_CHOICES = [
        (STATUS_TODO, "To Do"),
        (STATUS_IN_PROGRESS, "In Progress"),
        (STATUS_DONE, "Done"),
    ]

    PRIORITY_LOW = "low"
    PRIORITY_MEDIUM = "medium"
    PRIORITY_HIGH = "high"

    PRIORITY_CHOICES = [
        (PRIORITY_LOW, "Low"),
        (PRIORITY_MEDIUM, "Medium"),
        (PRIORITY_HIGH, "High"),
    ]

    # பணியின் தலைப்பு (கட்டாயம்)
    title = models.CharField(max_length=200)
    # பணியின் விரிவான விளக்கம் (விருப்பத்திற்குரியது)
    description = models.TextField(blank=True, default="")
    # பணியின் தற்போதைய நிலை
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_TODO
    )
    # பணியின் முன்னுரிமை
    priority = models.CharField(
        max_length=10, choices=PRIORITY_CHOICES, default=PRIORITY_MEDIUM
    )
    # உருவாக்கப்பட்ட மற்றும் புதுப்பிக்கப்பட்ட நேரம்
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.title} ({self.status})"
