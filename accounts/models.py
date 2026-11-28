from django.contrib.auth.models import AbstractUser
from django.contrib.auth.models import UserManager as DjangoUserManager
from django.db import models


class UserManager(DjangoUserManager):
    """Keep `createsuperuser` aligned with the warehouse role model."""

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("role", "ADMIN")
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Admin"
        AUDITOR = "AUDITOR", "Auditor"
        TECHNICIAN = "TECHNICIAN", "Technician"

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.AUDITOR,
        help_text="Warehouse authorisation role. Least privilege is the default.",
    )

    objects = UserManager()

    @property
    def is_admin_role(self) -> bool:
        return self.role == self.Role.ADMIN

    @property
    def is_auditor_role(self) -> bool:
        return self.role == self.Role.AUDITOR

    @property
    def is_technician_role(self) -> bool:
        return self.role == self.Role.TECHNICIAN

    def save(self, *args, **kwargs):
        # Admin-role users need staff access for the Django admin, but the
        # warehouse permissions are enforced by role, not by is_staff.
        if self.role == self.Role.ADMIN:
            self.is_staff = True
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.username} ({self.get_role_display()})"
