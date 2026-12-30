"""Task மாதிரியை JSON-ஆக மாற்றும் Serializer."""
from rest_framework import serializers
from .models import Task


class TaskSerializer(serializers.ModelSerializer):
    """Task தரவுகளை சரிபார்த்து (validate) JSON-ஆக மாற்றும் Serializer."""

    class Meta:
        model = Task
        fields = [
            "id",
            "title",
            "description",
            "status",
            "priority",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_title(self, value: str) -> str:
        """தலைப்பு காலியாக (whitespace மட்டும்) இருக்கக் கூடாது என்பதை உறுதி செய்கிறது."""
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Title காலியாக இருக்கக் கூடாது.")
        return cleaned
