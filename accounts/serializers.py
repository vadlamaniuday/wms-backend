from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import User


def _validate_password_value(value: str) -> str:
    try:
        validate_password(value)
    except DjangoValidationError as exc:
        raise serializers.ValidationError(list(exc.messages))
    return value


class UserSerializer(serializers.ModelSerializer):
    role_display = serializers.CharField(source="get_role_display", read_only=True)

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "role",
            "role_display",
            "is_active",
            "date_joined",
            "last_login",
        )
        read_only_fields = fields


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        style={"input_type": "password"},
    )

    def validate(self, attrs):
        user = authenticate(
            request=self.context.get("request"),
            username=attrs["username"],
            password=attrs["password"],
        )
        if user is None:
            raise serializers.ValidationError(
                {"detail": "Invalid username or password."}
            )
        if not user.is_active:
            raise serializers.ValidationError(
                {"detail": "This account has been deactivated."}
            )
        attrs["user"] = user
        return attrs


class UserCreateSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        style={"input_type": "password"},
    )
    role = serializers.ChoiceField(
        choices=(User.Role.AUDITOR, User.Role.TECHNICIAN),
    )

    class Meta:
        model = User
        fields = ("id", "username", "password", "role")

    def validate_username(self, value):
        value = value.strip()
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError(
                "A user with this username already exists."
            )
        return value

    def validate_password(self, value):
        return _validate_password_value(value)

    def create(self, validated_data):
        return User.objects.create_user(
            username=validated_data["username"],
            password=validated_data["password"],
            role=validated_data["role"],
        )


class UserUpdateSerializer(serializers.Serializer):
    role = serializers.ChoiceField(
        choices=(User.Role.AUDITOR, User.Role.TECHNICIAN),
        required=False,
    )
    is_active = serializers.BooleanField(required=False)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        target = self.context["target"]
        request = self.context["request"]

        if not attrs:
            raise serializers.ValidationError(
                "Provide a role or is_active value to update."
            )

        if target.pk == request.user.pk:
            if "role" in attrs:
                raise serializers.ValidationError(
                    {"role": "You cannot change your own role."}
                )
            if attrs.get("is_active") is False:
                raise serializers.ValidationError(
                    {"is_active": "You cannot deactivate your own account."}
                )

        if target.role == User.Role.ADMIN and "role" in attrs:
            raise serializers.ValidationError(
                {
                    "role": (
                        "Administrator accounts cannot be demoted through "
                        "this endpoint."
                    )
                }
            )

        if (
            attrs.get("is_active") is False
            and target.is_active
            and target.role == User.Role.ADMIN
        ):
            other_admins = User.objects.filter(
                role=User.Role.ADMIN,
                is_active=True,
            ).exclude(pk=target.pk)
            if not other_admins.exists():
                raise serializers.ValidationError(
                    {
                        "is_active": (
                            "At least one active administrator must remain."
                        )
                    }
                )

        return attrs


class PasswordResetSerializer(serializers.Serializer):
    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        style={"input_type": "password"},
    )

    def validate_password(self, value):
        return _validate_password_value(value)
