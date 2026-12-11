from rest_framework.permissions import SAFE_METHODS, BasePermission

from .roles import has_perm

_cache: dict = {}


def user_has(user, key: str) -> bool:
    profile = getattr(user, "profile", None)
    return bool(user and user.is_authenticated and profile and has_perm(profile.role, key))


def requires(key: str):
    """DRF permission class that requires one permission key."""
    if key not in _cache:
        class _Requires(BasePermission):
            message = "Your role does not have access to this feature."

            def has_permission(self, request, view):
                return user_has(request.user, key)

        _Requires.__name__ = f"Requires_{key}"
        _cache[key] = _Requires
    return _cache[key]


class ReadWritePermission(BasePermission):
    """Uses view.read_perm for safe methods and view.write_perm for changes."""

    message = "Your role does not have access to this feature."

    def has_permission(self, request, view):
        key = view.read_perm if request.method in SAFE_METHODS else view.write_perm
        return user_has(request.user, key)
