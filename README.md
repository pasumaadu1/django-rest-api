# Django REST API (Ubuntu WSL + GitHub Actions CI)

Django மற்றும் Django REST Framework (DRF) கொண்டு உருவாக்கப்பட்ட எளிய, முழுமையான **Task Manager REST API** திட்டம்.

## API Endpoints

| Method | Endpoint | விளக்கம் |
| --- | --- | --- |
| `GET` | `/api/health/` | சேவை நலன் சரிபார்ப்பு (Health Check) |
| `GET` | `/api/tasks/` | அனைத்து பணிகளின் பட்டியல் (`?status=todo&priority=high` வடிகட்டல் ஆதரவு) |
| `POST` | `/api/tasks/` | புதிய பணி உருவாக்குதல் |
| `GET` | `/api/tasks/{id}/` | குறிப்பிட்ட பணியின் விவரம் |
| `PUT` / `PATCH` | `/api/tasks/{id}/` | பணியைப் புதுப்பித்தல் |
| `DELETE` | `/api/tasks/{id}/` | பணியை நீக்குதல் |

## Ubuntu WSL-ல் இயக்குவது எப்படி?

```bash
cd ~/django-rest-api
source ~/.venvs/django-rest-api/bin/activate
python manage.py migrate
python manage.py runserver 0.0.0.0:8000
```

பின்னர் உலாவி அல்லது `curl` வழியாகச் சோதிக்கலாம்:

```bash
# Health check
curl http://127.0.0.1:8000/api/health/

# புதிய பணி உருவாக்க
curl -X POST http://127.0.0.1:8000/api/tasks/ \
  -H "Content-Type: application/json" \
  -d '{"title": "Learn Django DRF", "priority": "high"}'

# அனைத்து பணிகளையும் பார்க்க
curl http://127.0.0.1:8000/api/tasks/
```

## சோதனைகளை இயக்குதல் (Automated Tests)

```bash
python manage.py test -v 2
```

ஒவ்வொரு `git push` மற்றும் Pull Request-லும் `.github/workflows/ci.yml` வழியாக GitHub Actions தானாகவே அனைத்து சோதனைகளையும் இயக்கி சரிபார்க்கும்.
