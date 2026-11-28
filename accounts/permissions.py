from rest_framework.permissions import BasePermission

from .models import User


class _RolePermission(BasePermission):
    role: str = ""
    message = "You do not have permission to perform this action."

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and getattr(user, "role", None) == self.role
        )


class IsAdminRole(_RolePermission):
    role = User.Role.ADMIN


class IsAuditorRole(_RolePermission):
    role = User.Role.AUDITOR


class IsTechnicianRole(_RolePermission):
    role = User.Role.TECHNICIAN


class IsAuditorOrAdminRole(BasePermission):
    message = "Auditor or administrator access is required."

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and getattr(user, "role", None)
            in {User.Role.AUDITOR, User.Role.ADMIN}
        )


class IsTechnicianOrAdminRole(BasePermission):
    message = "Technician or administrator access is required."

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and getattr(user, "role", None)
            in {User.Role.TECHNICIAN, User.Role.ADMIN}
        )
