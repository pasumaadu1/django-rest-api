"""
Centralized Exception Handling (மையப்படுத்தப்பட்ட பிழை மேலாண்மை):
அனைத்து DRF பிழைகளையும் (400, 401, 403, 404, 429) மற்றும் எதிர்பாராத Python 500
பிழைகளையும் ஒரே சீரான JSON வடிவத்தில் திருப்பி அனுப்பும்; raw traceback ஒருபோதும் கசியாது!
"""
import logging
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_default_exception_handler

logger = logging.getLogger("api.observability")

STATUS_CODE_MAP = {
    400: "VALIDATION_ERROR",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    429: "RATE_LIMITED",
    500: "INTERNAL_SERVER_ERROR",
}


def centralized_exception_handler(exc, context):
    """
    அனைத்து API பிழைகளுக்கும் ஒரே நிலையான (Unified) JSON பிழை வடிவம்:
    {
      "error": {
        "code": "...",
        "status": 400,
        "message": "...",
        "details": {...},
        "trace_id": "...",
        "request_id": "...",
        "timestamp": "..."
      }
    }
    """
    request = context.get("request")
    trace_id = getattr(request, "trace_id", None) if request else None
    request_id = getattr(request, "request_id", None) if request else None

    response = drf_default_exception_handler(exc, context)

    if response is not None:
        code = STATUS_CODE_MAP.get(response.status_code, "API_ERROR")
        raw_data = response.data
        if isinstance(raw_data, dict) and "detail" in raw_data:
            message = str(raw_data["detail"])
            details = raw_data
        else:
            message = "கோரிக்கையில் பிழை உள்ளது (Request validation or processing error)."
            details = raw_data

        response.data = {
            "error": {
                "code": code,
                "status": response.status_code,
                "message": message,
                "details": details,
                "trace_id": trace_id,
                "request_id": request_id,
                "timestamp": timezone.now().isoformat(),
            }
        }
        return response

    # எதிர்பாராத Server பிழை (Unhandled 500): Log மட்டும் பதிவு செய்து,
    # பாதுகாப்பான JSON பிழைச் செய்தியைத் திருப்பி அனுப்பும் (Traceback கசியாது!)
    logger.exception(
        "Unhandled API exception [trace_id=%s request_id=%s]: %s",
        trace_id,
        request_id,
        exc,
    )
    return Response(
        {
            "error": {
                "code": "INTERNAL_SERVER_ERROR",
                "status": status.HTTP_500_INTERNAL_SERVER_ERROR,
                "message": "சர்வரில் எதிர்பாராத பிழை ஏற்பட்டது. Trace ID கொண்டு சரிபார்க்கவும்.",
                "details": {},
                "trace_id": trace_id,
                "request_id": request_id,
                "timestamp": timezone.now().isoformat(),
            }
        },
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
