from rest_framework.authtoken.models import Token

from accounts.models import User
from warehouse.tests.base import WarehouseApiTestCase


class UserAdminApiTests(WarehouseApiTestCase):
    def login(self, username, password):
        self.client.force_authenticate(user=None)
        self.client.credentials()
        return self.client.post(
            "/api/auth/login/",
            {"username": username, "password": password},
            format="json",
        )

    def test_admin_can_list_users(self):
        self.authenticate(self.admin)
        response = self.client.get("/api/users/")
        self.assertEqual(response.status_code, 200)
        usernames = {user["username"] for user in response.data}
        self.assertEqual(
            usernames,
            {"admin_user", "auditor_user", "tech_user"},
        )
        self.assertNotIn("password", response.data[0])

    def test_admin_can_create_a_technician_who_can_log_in(self):
        self.authenticate(self.admin)
        response = self.client.post(
            "/api/users/",
            {
                "username": "new_tech",
                "password": "NewTechPass-2026!",
                "role": User.Role.TECHNICIAN,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["role"], User.Role.TECHNICIAN)
        self.assertEqual(response.data["is_active"], True)

        login = self.login("new_tech", "NewTechPass-2026!")
        self.assertEqual(login.status_code, 200)
        self.assertEqual(login.data["user"]["role"], User.Role.TECHNICIAN)

    def test_admin_can_create_an_auditor(self):
        self.authenticate(self.admin)
        response = self.client.post(
            "/api/users/",
            {
                "username": "new_auditor",
                "password": "NewAuditorPass-2026!",
                "role": User.Role.AUDITOR,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["role"], User.Role.AUDITOR)

    def test_admin_role_cannot_be_assigned_through_the_api(self):
        self.authenticate(self.admin)
        response = self.client.post(
            "/api/users/",
            {
                "username": "new_admin",
                "password": "NewAdminPass-2026!",
                "role": User.Role.ADMIN,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("role", response.data)

    def test_duplicate_username_is_rejected_case_insensitively(self):
        self.authenticate(self.admin)
        response = self.client.post(
            "/api/users/",
            {
                "username": "TECH_USER",
                "password": "NewTechPass-2026!",
                "role": User.Role.TECHNICIAN,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("username", response.data)

    def test_weak_password_is_rejected_on_create(self):
        self.authenticate(self.admin)
        response = self.client.post(
            "/api/users/",
            {
                "username": "weak_user",
                "password": "short",
                "role": User.Role.AUDITOR,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("password", response.data)

    def test_admin_can_change_a_users_role(self):
        self.authenticate(self.admin)
        response = self.client.patch(
            f"/api/users/{self.auditor.pk}/",
            {"role": User.Role.TECHNICIAN},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.auditor.refresh_from_db()
        self.assertEqual(self.auditor.role, User.Role.TECHNICIAN)

    def test_admin_can_deactivate_and_reactivate_a_user(self):
        self.authenticate(self.admin)
        response = self.client.patch(
            f"/api/users/{self.auditor.pk}/",
            {"is_active": False},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.auditor.refresh_from_db()
        self.assertFalse(self.auditor.is_active)
        self.assertEqual(self.login("auditor_user", "AuditorPass-2026!").status_code, 400)

        self.authenticate(self.admin)
        response = self.client.patch(
            f"/api/users/{self.auditor.pk}/",
            {"is_active": True},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.login("auditor_user", "AuditorPass-2026!").status_code, 200)

    def test_deactivation_invalidates_existing_tokens(self):
        login = self.login("auditor_user", "AuditorPass-2026!")
        token = login.data["token"]
        self.client.force_authenticate(user=None)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 200)

        self.authenticate(self.admin)
        self.client.patch(
            f"/api/users/{self.auditor.pk}/",
            {"is_active": False},
            format="json",
        )

        self.client.force_authenticate(user=None)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)

    def test_admin_cannot_deactivate_self(self):
        self.authenticate(self.admin)
        response = self.client.patch(
            f"/api/users/{self.admin.pk}/",
            {"is_active": False},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("is_active", response.data)

    def test_admin_cannot_change_own_role(self):
        self.authenticate(self.admin)
        response = self.client.patch(
            f"/api/users/{self.admin.pk}/",
            {"role": User.Role.AUDITOR},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("role", response.data)

    def test_admin_accounts_cannot_be_demoted(self):
        second_admin = User.objects.create_user(
            username="second_admin",
            password="SecondAdminPass-2026!",
            role=User.Role.ADMIN,
        )
        self.authenticate(self.admin)
        response = self.client.patch(
            f"/api/users/{second_admin.pk}/",
            {"role": User.Role.AUDITOR},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("role", response.data)

    def test_admin_can_deactivate_another_admin(self):
        second_admin = User.objects.create_user(
            username="second_admin",
            password="SecondAdminPass-2026!",
            role=User.Role.ADMIN,
        )
        self.authenticate(self.admin)
        response = self.client.patch(
            f"/api/users/{second_admin.pk}/",
            {"is_active": False},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        second_admin.refresh_from_db()
        self.assertFalse(second_admin.is_active)

    def test_empty_patch_is_rejected(self):
        self.authenticate(self.admin)
        response = self.client.patch(
            f"/api/users/{self.auditor.pk}/",
            {},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_unknown_user_returns_404(self):
        self.authenticate(self.admin)
        response = self.client.patch(
            "/api/users/999999/",
            {"role": User.Role.AUDITOR},
            format="json",
        )
        self.assertEqual(response.status_code, 404)

    def test_admin_can_reset_a_password(self):
        user = User.objects.create_user(
            username="reset_me",
            password="OldPass-2026!",
            role=User.Role.AUDITOR,
        )
        self.authenticate(self.admin)
        response = self.client.post(
            f"/api/users/{user.pk}/password/",
            {"password": "NewPass-2026!"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.login("reset_me", "OldPass-2026!").status_code, 400)
        self.assertEqual(self.login("reset_me", "NewPass-2026!").status_code, 200)

    def test_password_reset_invalidates_existing_tokens(self):
        user = User.objects.create_user(
            username="token_user",
            password="OldPass-2026!",
            role=User.Role.AUDITOR,
        )
        login = self.login("token_user", "OldPass-2026!")
        token = login.data["token"]
        self.assertTrue(Token.objects.filter(key=token).exists())

        self.authenticate(self.admin)
        self.client.post(
            f"/api/users/{user.pk}/password/",
            {"password": "NewPass-2026!"},
            format="json",
        )
        self.assertFalse(Token.objects.filter(key=token).exists())

    def test_weak_password_is_rejected_on_reset(self):
        self.authenticate(self.admin)
        response = self.client.post(
            f"/api/users/{self.auditor.pk}/password/",
            {"password": "short"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("password", response.data)

    def test_non_admin_cannot_manage_users(self):
        for user in (self.auditor, self.technician):
            with self.subTest(role=user.role):
                self.authenticate(user)
                self.assertEqual(
                    self.client.get("/api/users/").status_code,
                    403,
                )
                self.assertEqual(
                    self.client.post(
                        "/api/users/",
                        {
                            "username": "blocked",
                            "password": "BlockedPass-2026!",
                            "role": User.Role.AUDITOR,
                        },
                        format="json",
                    ).status_code,
                    403,
                )
                self.assertEqual(
                    self.client.patch(
                        f"/api/users/{self.auditor.pk}/",
                        {"role": User.Role.TECHNICIAN},
                        format="json",
                    ).status_code,
                    403,
                )
                self.assertEqual(
                    self.client.post(
                        f"/api/users/{self.auditor.pk}/password/",
                        {"password": "BlockedPass-2026!"},
                        format="json",
                    ).status_code,
                    403,
                )
