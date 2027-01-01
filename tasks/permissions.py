"""
Phase 1: Zero-Trust Access Control Permissions:
1. IsOwnerOrAdmin (Object-Level / Row-Level Security: owner == request.user)
2. HasRequiredScope (Custom RBAC / JWT Scopes verification)
"""
from rest_framework.permissions import BasePermission


class IsOwnerOrAdmin(BasePermission):
    """
    Object-Level Permission (Row-Level Security):
    ஒரு பயனர் தன் சொந்தப் பதிவை (owner == request.user) மட்டுமே பார்க்க/மாற்ற முடியும்;
    Admin-க்கு அனைத்துப் பதிவுகளுக்கும் அணுகல் உண்டு.
    """

    message = "உங்கள் சொந்தப் பதிவை (Object) மட்டுமே அணுக முடியும் (Object-Level Permission)."

    def has_object_permission(self, request, view, obj):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_staff", False):
            return True
        return getattr(obj, "owner_id", None) == request.user.id


class HasRequiredScope(BasePermission):
    """
    Custom RBAC / Scope Permission:
    View-ல் குறிப்பிடப்பட்டுள்ள 'required_scopes' அனைத்தும் பயனரின் JWT token 'scopes'
    claim-ல் உள்ளதா என்பதைச் சரிபார்க்கும்.
    """

    message = "தேவையான RBAC Scope அனுமதி உங்கள் JWT token-ல் இல்லை (403 Forbidden)."

    def has_permission(self, request, view):
        required = getattr(view, "required_scopes", [])
        if not required:
            return True
        if not request.user or not request.user.is_authenticated:
            return False

        # Stateless JWT token-ல் இருந்து scopes claim எடுத்தல்
        token = getattr(request, "auth", None)
        token_scopes = []
        if token is not None and hasattr(token, "get"):
            token_scopes = token.get("scopes", [])
        elif getattr(request.user, "is_staff", False):
            # Admin user-க்கு fallback scope
            token_scopes = ["tasks:read", "tasks:write", "admin:audit"]

        return all(scope in token_scopes for scope in required)
