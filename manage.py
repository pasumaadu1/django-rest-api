#!/usr/bin/env python
"""Django கட்டளைகளை (manage.py commands) இயக்கப் பயன்படும் முதன்மை கோப்பு."""
import os
import sys


def main():
    """Django நிர்வாகப் பணிகளை இயக்குகிறது."""
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Django-ஐ import செய்ய முடியவில்லை. Virtual environment activate ஆகியுள்ளதா எனச் சரிபார்க்கவும்."
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
