from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.authentication import TokenAuthentication
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import User
from .permissions import IsAdminRole
from .serializers import (
    LoginSerializer,
    PasswordResetSerializer,
    UserCreateSerializer,
    UserSerializer,
    UserUpdateSerializer,
)


class LoginView(APIView):
    """Exchange a username and password for an API token.

    DRF's built-in token model stores one token per account, so sessions for
    the same account share a token. Different users (for example a technician
    and an auditor checking live map updates) have independent tokens. Logging
    out deletes the account's token and therefore ends all of that account's
    sessions.
    """

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        serializer = LoginSerializer(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        token, _ = Token.objects.get_or_create(user=user)
        return Response(
            {
                "token": token.key,
                "user": UserSerializer(user).data,
            },
            status=status.HTTP_200_OK,
        )


class LogoutView(APIView):
    authentication_classes = [TokenAuthentication]

    def post(self, request):
        if request.auth:
            request.auth.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    def get(self, request):
        return Response(UserSerializer(request.user).data)


class UserListCreateView(APIView):
    permission_classes = [IsAdminRole]

    def get(self, request):
        users = User.objects.all().order_by("username")
        return Response(UserSerializer(users, many=True).data)

    def post(self, request):
        serializer = UserCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(
            UserSerializer(user).data,
            status=status.HTTP_201_CREATED,
        )


class UserDetailView(APIView):
    permission_classes = [IsAdminRole]

    def patch(self, request, pk):
        target = get_object_or_404(User, pk=pk)
        serializer = UserUpdateSerializer(
            data=request.data,
            context={"request": request, "target": target},
        )
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        changed_fields = []
        if "role" in data:
            target.role = data["role"]
            changed_fields.append("role")
        if "is_active" in data:
            target.is_active = data["is_active"]
            changed_fields.append("is_active")
        target.save(update_fields=changed_fields)

        if data.get("is_active") is False:
            # Deactivation should end existing sessions immediately.
            Token.objects.filter(user=target).delete()

        return Response(UserSerializer(target).data)


class UserPasswordView(APIView):
    permission_classes = [IsAdminRole]

    def post(self, request, pk):
        target = get_object_or_404(User, pk=pk)
        serializer = PasswordResetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        target.set_password(serializer.validated_data["password"])
        target.save(update_fields=("password",))

        # Force a fresh login after a password reset.
        Token.objects.filter(user=target).delete()

        return Response(
            {"message": f"Password updated for {target.username}."}
        )
