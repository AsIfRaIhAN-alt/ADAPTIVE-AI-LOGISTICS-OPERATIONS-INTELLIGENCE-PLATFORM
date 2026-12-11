from django.contrib.auth import password_validation
from django.contrib.auth.models import User
from django.db import transaction
from rest_framework import serializers

from .models import Organization, Profile
from .roles import ADMIN, ROLE_CHOICES, ROLE_LABELS, permissions_for


def user_payload(user: User) -> dict:
    p = user.profile
    org = p.organization
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "display_name": p.display_name or user.username,
        "role": p.role,
        "role_label": ROLE_LABELS.get(p.role, p.role),
        "theme": p.theme,
        "permissions": permissions_for(p.role),
        "organization": OrganizationSerializer(org).data,
    }


class OrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = ["id", "name", "org_type", "currency", "monthly_budget", "cash_on_hand", "target_margin_pct", "created_at"]
        read_only_fields = ["id", "created_at"]


def _check_password(password, username="", email=""):
    probe = User(username=username, email=email)
    try:
        password_validation.validate_password(password, probe)
    except Exception as exc:  # django.core.exceptions.ValidationError
        raise serializers.ValidationError({"password": list(getattr(exc, "messages", [str(exc)]))})


class RegisterSerializer(serializers.Serializer):
    organization_name = serializers.CharField(max_length=150)
    org_type = serializers.ChoiceField(choices=Organization.TYPE_CHOICES, default="education")
    display_name = serializers.CharField(max_length=120, required=False, allow_blank=True)
    username = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)
    demo_data = serializers.BooleanField(default=True)

    def validate_organization_name(self, value):
        value = value.strip()
        if Organization.objects.filter(name__iexact=value).exists():
            raise serializers.ValidationError("An organization with this name is already registered.")
        return value

    def validate_username(self, value):
        value = value.strip()
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("This username is taken.")
        return value

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("This email is already used.")
        return value.lower()

    def validate(self, attrs):
        _check_password(attrs["password"], attrs["username"], attrs["email"])
        return attrs

    @transaction.atomic
    def create(self, data):
        org = Organization.objects.create(name=data["organization_name"], org_type=data["org_type"])
        user = User.objects.create_user(data["username"], data["email"], data["password"])
        Profile.objects.create(user=user, organization=org, role=ADMIN,
                               display_name=data.get("display_name", ""))
        return user


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(write_only=True)


class MemberSerializer(serializers.Serializer):
    """Read and create members of the caller's organization."""

    id = serializers.IntegerField(read_only=True)
    username = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    display_name = serializers.CharField(max_length=120, required=False, allow_blank=True)
    role = serializers.ChoiceField(choices=ROLE_CHOICES)
    password = serializers.CharField(write_only=True)
    is_active = serializers.BooleanField(read_only=True)

    def to_representation(self, user):
        p = user.profile
        return {
            "id": user.id, "username": user.username, "email": user.email,
            "display_name": p.display_name or user.username, "role": p.role,
            "role_label": ROLE_LABELS.get(p.role, p.role), "is_active": user.is_active,
            "last_login": user.last_login,
        }

    def validate_username(self, value):
        if User.objects.filter(username__iexact=value.strip()).exists():
            raise serializers.ValidationError("This username is taken.")
        return value.strip()

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("This email is already used.")
        return value.lower()

    def validate(self, attrs):
        _check_password(attrs["password"], attrs["username"], attrs["email"])
        return attrs

    @transaction.atomic
    def create(self, data):
        org = self.context["organization"]
        user = User.objects.create_user(data["username"], data["email"], data["password"])
        Profile.objects.create(user=user, organization=org, role=data["role"],
                               display_name=data.get("display_name", ""))
        return user


class MemberUpdateSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=ROLE_CHOICES, required=False)
    is_active = serializers.BooleanField(required=False)
    display_name = serializers.CharField(max_length=120, required=False, allow_blank=True)


class MeUpdateSerializer(serializers.Serializer):
    display_name = serializers.CharField(max_length=120, required=False, allow_blank=True)
    email = serializers.EmailField(required=False)
    theme = serializers.ChoiceField(choices=Profile.THEME_CHOICES, required=False)

    def validate_email(self, value):
        user = self.context["request"].user
        if User.objects.filter(email__iexact=value).exclude(pk=user.pk).exists():
            raise serializers.ValidationError("This email is already used.")
        return value.lower()


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        user = self.context["request"].user
        if not user.check_password(attrs["current_password"]):
            raise serializers.ValidationError({"current_password": ["Current password is incorrect."]})
        _check_password(attrs["new_password"], user.username, user.email)
        return attrs
