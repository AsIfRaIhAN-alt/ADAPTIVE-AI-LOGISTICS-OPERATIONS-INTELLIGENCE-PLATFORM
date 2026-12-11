from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.db import transaction
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import AuthenticationFailed, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .permissions import requires
from .roles import ADMIN, PERMISSIONS, ROLE_CHOICES, ROLE_PERMISSIONS
from .serializers import (
    ChangePasswordSerializer, LoginSerializer, MemberSerializer, MemberUpdateSerializer,
    MeUpdateSerializer, OrganizationSerializer, RegisterSerializer, user_payload,
)


def _auth_response(user, http_status=status.HTTP_200_OK):
    token, _ = Token.objects.get_or_create(user=user)
    return Response({"token": token.key, "user": user_payload(user)}, status=http_status)


class RegisterView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "register"

    @transaction.atomic
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        if serializer.validated_data.get("demo_data", True):
            from intelligence.demo import seed_organization  # imported here to avoid app import cycles
            seed_organization(user.profile.organization, user=user)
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
        user = authenticate(request, username=serializer.validated_data["username"],
                            password=serializer.validated_data["password"])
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
        s = MeUpdateSerializer(data=request.data, context={"request": request})
        s.is_valid(raise_exception=True)
        user, profile = request.user, request.user.profile
        for field in ("display_name", "theme"):
            if field in s.validated_data:
                setattr(profile, field, s.validated_data[field])
        profile.save()
        if "email" in s.validated_data:
            user.email = s.validated_data["email"]
            user.save(update_fields=["email"])
        return Response(user_payload(user))


class ChangePasswordView(APIView):
    def post(self, request):
        s = ChangePasswordSerializer(data=request.data, context={"request": request})
        s.is_valid(raise_exception=True)
        request.user.set_password(s.validated_data["new_password"])
        request.user.save()
        Token.objects.filter(user=request.user).delete()  # rotate the token
        return _auth_response(request.user)


class RolesView(APIView):
    """The role list and what each role can do (read-only reference)."""

    def get(self, request):
        return Response({
            "roles": [{"key": k, "label": label, "permissions": sorted(ROLE_PERMISSIONS[k])}
                      for k, label in ROLE_CHOICES],
            "permissions": PERMISSIONS,
        })


class OrganizationView(APIView):
    def get(self, request):
        return Response(OrganizationSerializer(request.user.profile.organization).data)

    def patch(self, request):
        if not requires("team")().has_permission(request, self):
            return Response({"detail": "Only administrators can change organization settings."},
                            status=status.HTTP_403_FORBIDDEN)
        org = request.user.profile.organization
        s = OrganizationSerializer(org, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        return Response(s.data)


class MembersView(APIView):
    permission_classes = [requires("team")]

    def get(self, request):
        org = request.user.profile.organization
        users = User.objects.filter(profile__organization=org).select_related("profile").order_by("username")
        return Response(MemberSerializer(users, many=True).data)

    def post(self, request):
        s = MemberSerializer(data=request.data, context={"organization": request.user.profile.organization})
        s.is_valid(raise_exception=True)
        user = s.save()
        return Response(MemberSerializer(user).data, status=status.HTTP_201_CREATED)


class MemberDetailView(APIView):
    permission_classes = [requires("team")]

    @transaction.atomic
    def patch(self, request, pk):
        org = request.user.profile.organization
        try:
            user = User.objects.select_related("profile").get(pk=pk, profile__organization=org)
        except User.DoesNotExist:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        s = MemberUpdateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        data = s.validated_data
        if user == request.user and ("role" in data and data["role"] != user.profile.role
                                     or data.get("is_active") is False):
            raise ValidationError({"detail": "You cannot change your own role or deactivate yourself."})
        losing_admin = user.profile.role == ADMIN and (
            ("role" in data and data["role"] != ADMIN) or data.get("is_active") is False)
        if losing_admin:
            admins = User.objects.filter(profile__organization=org, profile__role=ADMIN, is_active=True)
            if admins.exclude(pk=user.pk).count() == 0:
                raise ValidationError({"detail": "The organization must keep at least one active administrator."})
        if "role" in data:
            user.profile.role = data["role"]
        if "display_name" in data:
            user.profile.display_name = data["display_name"]
        user.profile.save()
        if "is_active" in data:
            user.is_active = data["is_active"]
            user.save(update_fields=["is_active"])
            if not user.is_active:
                Token.objects.filter(user=user).delete()
        return Response(MemberSerializer(user).data)
