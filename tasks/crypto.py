"""
Field-Level Encryption (Fernet Authenticated AES Encryption for PII):
தரவுத்தளத்தில் (Database) தனிப்பட்ட தகவல்களை (PII - Email, PAN/SSN) மறைகுறியாக்கம்
(encrypt) செய்து சேமித்து, API வழியாகப் படிக்கும்போது மட்டும் decrypt செய்யும்.
"""
import base64
import hashlib
import os

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.db import models


def _get_fernet() -> Fernet:
    """FIELD_ENCRYPTION_KEY (அல்லது SECRET_KEY) கொண்டு பாதுகாப்பான 32-byte Fernet விசையை உருவாக்கும்."""
    raw_key = os.environ.get("FIELD_ENCRYPTION_KEY") or settings.SECRET_KEY
    digest = hashlib.sha256(raw_key.encode("utf-8")).digest()
    fernet_key = base64.urlsafe_b64encode(digest)
    return Fernet(fernet_key)


def encrypt_value(plaintext: str) -> str:
    if not plaintext:
        return ""
    return _get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_value(ciphertext: str) -> str:
    if not ciphertext:
        return ""
    try:
        return _get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        return ciphertext


class EncryptedTextField(models.TextField):
    """DB-ல் சேமிக்கும்போது தானாக encrypt செய்து, படிக்கும்போது decrypt செய்யும் Django Field."""

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        if value is None or value == "":
            return value
        # ஏற்கனவே encrypt செய்யப்பட்ட Fernet token என்றால் மீண்டும் encrypt செய்யாது
        if isinstance(value, str) and value.startswith("gAAAAA"):
            return value
        return encrypt_value(str(value))

    def from_db_value(self, value, expression, connection):
        if value is None:
            return value
        return decrypt_value(value)
