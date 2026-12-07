from rest_framework.permissions import SAFE_METHODS, BasePermission

from .roles import permissions_for


def role_required(*allowed_roles):
    """Build a permission class that only lets the given roles through (SRS NFR4)."""

    class RolePermission(BasePermission):
        message = "Your role is not allowed to use this feature."

        def has_permission(self, request, view):
            user = request.user
            profile = getattr(user, "profile", None) if user and user.is_authenticated else None
            return profile is not None and profile.role in allowed_roles

    return RolePermission


def permission_required(*permission_names):
    class ConfigurablePermission(BasePermission):
        message = "Your role does not have permission to use this feature."

        def has_permission(self, request, view):
            user = request.user
            profile = getattr(user, "profile", None) if user and user.is_authenticated else None
            return profile is not None and bool(permissions_for(profile).intersection(permission_names))

    return ConfigurablePermission


def permission_by_method(view_permission, edit_permission):
    class ConfigurableMethodPermission(BasePermission):
        message = "Your role does not have permission to use this feature."

        def has_permission(self, request, view):
            user = request.user
            profile = getattr(user, "profile", None) if user and user.is_authenticated else None
            if profile is None:
                return False
            required = view_permission if request.method in SAFE_METHODS else edit_permission
            return required in permissions_for(profile)

    return ConfigurableMethodPermission
