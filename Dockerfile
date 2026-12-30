# இலகுவான மற்றும் பாதுகாப்பான Python 3.12 அடிப்படை image
FROM python:3.12-slim

# Python log-கள் உடனுக்குடன் தெரிய மற்றும் .pyc கோப்புகளைத் தவிர்க்க
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# முதலில் requirements.txt மட்டும் நகலெடுத்து நிறுவுதல் (Docker layer cache வேகத்திற்காக)
COPY requirements.txt /app/
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# திட்டத்தின் அனைத்துக் கோப்புகளையும் நகலெடுத்தல்
COPY . /app/

EXPOSE 8000

# Production WSGI Server (Gunicorn) வழியாக Django-ஐ இயக்குதல்
CMD ["sh", "-c", "python manage.py migrate --noinput && gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 3 --threads 4"]
