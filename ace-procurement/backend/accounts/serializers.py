import base64
import binascii

from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers

from inventory.demo_data import create_demo_data

from .models import Organization, Profile
from .roles import PERMISSION_CHOICES, PERMISSION_KEYS, permissions_for


def _check_password(password, user):
    """Run Django's configured password validators and report all failures."""
    try:
        validate_password(password, user=user)
    except DjangoValidationError as exc:
        raise serializers.ValidationError({"password": list(exc.messages)})


class RegisterSerializer(serializers.Serializer):
    """Registers a new organization together with its first (admin) user. SRS FR1."""
    organization_name = serializers.CharField(min_length=3, max_length=120)
    username = serializers.CharField(min_length=3, max_length=150, validators=[UnicodeUsernameValidator()])
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False, style={"input_type": "password"})
    password2 = serializers.CharField(write_only=True, trim_whitespace=False, style={"input_type": "password"})
    language = serializers.ChoiceField(
        choices=Profile.LANGUAGE_CHOICES, required=False, default="en"
    )

    def validate_organization_name(self, value):
        value = " ".join(value.split())
        if Organization.objects.filter(name__iexact=value).exists():
            raise serializers.ValidationError("This organization is already registered.")
        return value

    def validate_username(self, value):
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("This username is already taken.")
        return value

    def validate_email(self, value):
        value = value.lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value

    def validate(self, attrs):
        if attrs["password"] != attrs["password2"]:
            raise serializers.ValidationError({"password2": "Passwords do not match."})
        _check_password(attrs["password"], User(username=attrs["username"], email=attrs["email"]))
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        org = Organization.objects.create(name=validated_data["organization_name"])
        user = User.objects.create_user(      # create_user hashes the password
            username=validated_data["username"],
            email=validated_data["email"],
            password=validated_data["password"],
        )
        Profile.objects.create(
            user=user,
            organization=org,
            role=Profile.ROLE_ADMIN,
            language=validated_data["language"],
        )
        create_demo_data(org, user)
        return user


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(trim_whitespace=False)


class CreateUserSerializer(serializers.Serializer):
    """Lets an organization admin add accounts for their organization."""
    username = serializers.CharField(min_length=3, max_length=150, validators=[UnicodeUsernameValidator()])
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    role = serializers.ChoiceField(choices=[role for role, _ in Profile.ROLE_CHOICES])

    def validate_username(self, value):
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("This username is already taken.")
        return value

    def validate_email(self, value):
        value = value.lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value

    def validate(self, attrs):
        _check_password(attrs["password"], User(username=attrs["username"], email=attrs["email"]))
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        user = User.objects.create_user(
            username=validated_data["username"],
            email=validated_data["email"],
            password=validated_data["password"],
        )
        Profile.objects.create(
            user=user,
            organization=self.context["request"].user.profile.organization,
            role=validated_data["role"],
        )
        return user


class ProfileUpdateSerializer(serializers.Serializer):
    username = serializers.CharField(
        required=False, min_length=3, max_length=150, validators=[UnicodeUsernameValidator()]
    )
    display_name = serializers.CharField(required=False, allow_blank=True, max_length=120)
    avatar = serializers.CharField(required=False, allow_blank=True, max_length=1_400_000)
    theme = serializers.ChoiceField(required=False, choices=Profile.THEME_CHOICES)
    language = serializers.ChoiceField(required=False, choices=Profile.LANGUAGE_CHOICES)
    current_password = serializers.CharField(required=False, write_only=True, trim_whitespace=False)
    new_password = serializers.CharField(required=False, write_only=True, trim_whitespace=False)
    confirm_password = serializers.CharField(required=False, write_only=True, trim_whitespace=False)

    def validate_username(self, value):
        user = self.context["request"].user
        if User.objects.filter(username__iexact=value).exclude(pk=user.pk).exists():
            raise serializers.ValidationError("This username is already taken.")
        return value

    def validate_avatar(self, value):
        if not value:
            return value
        allowed = {
            "image/png": lambda data: data.startswith(b"\x89PNG\r\n\x1a\n"),
            "image/jpeg": lambda data: data.startswith(b"\xff\xd8\xff"),
            "image/webp": lambda data: len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP",
        }
        try:
            header, encoded = value.split(",", 1)
            mime_type = header.removeprefix("data:").removesuffix(";base64")
            image_data = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error):
            raise serializers.ValidationError("Upload a valid PNG, JPEG, or WebP image.")
        if mime_type not in allowed or len(image_data) > 1_000_000 or not allowed[mime_type](image_data):
            raise serializers.ValidationError("Image must be PNG, JPEG, or WebP and no larger than 1 MB.")
        return value

    def validate(self, attrs):
        current_password = attrs.get("current_password", "")
        new_password = attrs.get("new_password", "")
        confirm_password = attrs.get("confirm_password", "")
        if new_password:
            user = self.context["request"].user
            if not current_password or not user.check_password(current_password):
                raise serializers.ValidationError({"current_password": "Enter your current password."})
            if new_password != confirm_password:
                raise serializers.ValidationError({"confirm_password": "Passwords do not match."})
            _check_password(new_password, user)
        elif current_password or confirm_password:
            raise serializers.ValidationError({"new_password": "Enter a new password to change it."})
        return attrs

    def update(self, instance, validated_data):
        self.password_updated = bool(validated_data.get("new_password"))
        instance.username = validated_data.get("username", instance.username)
        instance.save(update_fields=["username"])

        profile = instance.profile
        profile.display_name = validated_data.get("display_name", profile.display_name)
        profile.avatar = validated_data.get("avatar", profile.avatar)
        profile.theme = validated_data.get("theme", profile.theme)
        profile.language = validated_data.get("language", profile.language)
        profile.save(update_fields=["display_name", "avatar", "theme", "language"])
        if self.password_updated:
            instance.set_password(validated_data["new_password"])
            instance.save(update_fields=["password"])
        return instance


class RoleAssignmentSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=[role for role, _ in Profile.ROLE_CHOICES])


class RolePermissionEntrySerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=[role for role, _ in Profile.ROLE_CHOICES])
    permissions = serializers.ListField(
        child=serializers.ChoiceField(choices=[permission for permission, _ in PERMISSION_CHOICES]),
        allow_empty=True,
    )

    def validate_permissions(self, value):
        if len(value) != len(set(value)):
            raise serializers.ValidationError("Permissions cannot be repeated.")
        return value


class RolePermissionsSerializer(serializers.Serializer):
    roles = serializers.ListField(child=RolePermissionEntrySerializer())

    def validate_roles(self, value):
        role_permissions = {entry["role"]: set(entry["permissions"]) for entry in value}
        expected_roles = {role for role, _ in Profile.ROLE_CHOICES}
        if set(role_permissions) != expected_roles:
            raise serializers.ValidationError("Provide permissions for each organization role exactly once.")
        if role_permissions[Profile.ROLE_ADMIN] != set(PERMISSION_KEYS):
            raise serializers.ValidationError("Organization Administrators must retain full access.")
        for role, permissions in role_permissions.items():
            if role == Profile.ROLE_ADMIN:
                continue
            if "inventory_edit" in permissions and "inventory_view" not in permissions:
                raise serializers.ValidationError({role: "Inventory edit requires inventory view."})
            if "transactions_edit" in permissions and "transactions_view" not in permissions:
                raise serializers.ValidationError({role: "Transaction edit requires transaction view."})
            if permissions.intersection({"planning", "forecast", "analytics"}) and "inventory_view" not in permissions:
                raise serializers.ValidationError({role: "Planning, forecast, and analytics require inventory view."})
            if "analytics" in permissions and "transactions_view" not in permissions:
                raise serializers.ValidationError({role: "Analytics requires transaction view."})
        return value


class OrganizationPreferencesSerializer(serializers.Serializer):
    font_family = serializers.ChoiceField(choices=Organization.FONT_FAMILY_CHOICES)


def user_payload(user):
    profile = user.profile
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "role": profile.role,
        "display_name": profile.display_name,
        "avatar": profile.avatar,
        "theme": profile.theme,
        "language": profile.language,
        "permissions": [key for key in PERMISSION_KEYS if key in permissions_for(profile)],
        "organization": {
            "id": profile.organization_id,
            "name": profile.organization.name,
            "type": profile.organization.org_type,
            "font_family": profile.organization.font_family,
        },
    }
