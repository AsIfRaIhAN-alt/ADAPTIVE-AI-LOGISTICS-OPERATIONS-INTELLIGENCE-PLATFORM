from django.contrib.auth import authenticate
from django.db import transaction
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import Organization, Profile, RolePermission
from .permissions import role_required
from .roles import DEFAULT_ROLE_PERMISSIONS, PERMISSION_CHOICES
from .serializers import (
    CreateUserSerializer,
    LoginSerializer,
    OrganizationPreferencesSerializer,
    ProfileUpdateSerializer,
    RegisterSerializer,
    RoleAssignmentSerializer,
    RolePermissionsSerializer,
    user_payload,
)


def _auth_response(user, http_status=status.HTTP_200_OK):
    token, _ = Token.objects.get_or_create(user=user)
    return Response({"token": token.key, "user": user_payload(user)}, status=http_status)


class RegisterView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "register"

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return _auth_response(user, status.HTTP_201_CREATED)


class LoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def get_authenticate_header(self, request):
        return "Token"

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = authenticate(
            request,
            username=serializer.validated_data["username"],
            password=serializer.validated_data["password"],
        )
        # One generic message so the API does not reveal which usernames exist.
        if user is None or not hasattr(user, "profile"):
            raise AuthenticationFailed("Invalid username or password.")
        return _auth_response(user)


class LogoutView(APIView):
    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    def get(self, request):
        return Response(user_payload(request.user))

    def patch(self, request):
        serializer = ProfileUpdateSerializer(
            request.user, data=request.data, partial=True, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        if serializer.password_updated:
            Token.objects.filter(user=user).delete()
            return _auth_response(user)
        return Response(user_payload(user))


class UserListCreateView(APIView):
    """Admin-only: list and create accounts inside the admin's own organization."""
    permission_classes = [role_required(Profile.ROLE_ADMIN)]

    def get(self, request):
        org = request.user.profile.organization
        profiles = Profile.objects.filter(organization=org).select_related("user")
        return Response([
            {
                "id": p.user_id,
                "username": p.user.username,
                "email": p.user.email,
                "role": p.role,
                "display_name": p.display_name,
                "avatar": p.avatar,
            }
            for p in profiles
        ])

    def post(self, request):
        serializer = CreateUserSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(
            {"id": user.id, "username": user.username, "email": user.email,
             "role": user.profile.role},
            status=status.HTTP_201_CREATED,
        )


class UserRoleUpdateView(APIView):
    permission_classes = [role_required(Profile.ROLE_ADMIN)]

    @transaction.atomic
    def patch(self, request, user_id):
        organization = request.user.profile.organization
        Organization.objects.select_for_update().get(pk=organization.pk)
        profile = Profile.objects.filter(
            user_id=user_id, organization=organization
        ).select_related("user").first()
        if profile is None:
            return Response({"detail": "User not found."}, status=status.HTTP_404_NOT_FOUND)

        serializer = RoleAssignmentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_role = serializer.validated_data["role"]
        if profile.user_id == request.user.id and new_role != Profile.ROLE_ADMIN:
            return Response(
                {"role": "You cannot remove your own administrator access."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if profile.role == Profile.ROLE_ADMIN and new_role != Profile.ROLE_ADMIN:
            other_admins = Profile.objects.filter(
                organization=organization, role=Profile.ROLE_ADMIN
            ).exclude(pk=profile.pk).count()
            if not other_admins:
                return Response(
                    {"role": "The organization must have at least one administrator."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        profile.role = new_role
        profile.save(update_fields=["role"])
        return Response({
            "id": profile.user_id,
            "username": profile.user.username,
            "email": profile.user.email,
            "role": profile.role,
            "display_name": profile.display_name,
            "avatar": profile.avatar,
        })


class RolePermissionsView(APIView):
    permission_classes = [role_required(Profile.ROLE_ADMIN)]

    @staticmethod
    def _payload(organization):
        saved = {
            entry.role: entry.permissions
            for entry in RolePermission.objects.filter(organization=organization)
        }
        return {
            "roles": [
                {
                    "role": role,
                    "label": label,
                    "permissions": list(saved.get(role, DEFAULT_ROLE_PERMISSIONS[role])),
                }
                for role, label in Profile.ROLE_CHOICES
            ],
            "permission_choices": [
                {"key": key, "label": label} for key, label in PERMISSION_CHOICES
            ],
        }

    def get(self, request):
        return Response(self._payload(request.user.profile.organization))

    @transaction.atomic
    def patch(self, request):
        serializer = RolePermissionsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        organization = request.user.profile.organization
        for entry in serializer.validated_data["roles"]:
            RolePermission.objects.update_or_create(
                organization=organization,
                role=entry["role"],
                defaults={"permissions": entry["permissions"]},
            )
        return Response(self._payload(organization))


class OrganizationPreferencesView(APIView):
    permission_classes = [role_required(Profile.ROLE_ADMIN)]

    def patch(self, request):
        serializer = OrganizationPreferencesSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        organization = request.user.profile.organization
        organization.font_family = serializer.validated_data["font_family"]
        organization.save(update_fields=["font_family"])
        return Response({"font_family": organization.font_family})
