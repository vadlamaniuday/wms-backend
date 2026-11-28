from django.db import IntegrityError, transaction
from rest_framework.test import APITestCase

from accounts.models import User
from warehouse.models import Location, Movement, Pallet


class WarehouseApiTestCase(APITestCase):
    @classmethod
    def setUpTestData(cls):
        locations = [
            Location(
                code=f"{column}{row}",
                row=row,
                column=column,
                is_transfer=f"{column}{row}" == "A1",
            )
            for row in range(1, 6)
            for column in "ABCDE"
        ]
        Location.objects.bulk_create(locations)

        cls.admin = User.objects.create_user(
            username="admin_user",
            password="AdminPass-2026!",
            role=User.Role.ADMIN,
        )
        cls.auditor = User.objects.create_user(
            username="auditor_user",
            password="AuditorPass-2026!",
            role=User.Role.AUDITOR,
        )
        cls.technician = User.objects.create_user(
            username="tech_user",
            password="TechPass-2026!",
            role=User.Role.TECHNICIAN,
        )

        cls.occupied = Location.objects.get(code="C3")
        cls.free = Location.objects.get(code="B2")
        cls.empty = Location.objects.get(code="D4")
        cls.demo_pallet = Pallet.objects.create(
            pallet_number="DEMO-1",
            barcode="BC-DEMO-1",
            item_name="Demo item",
            quantity=5,
            location=cls.occupied,
            loaded_by=cls.technician,
        )

    def authenticate(self, user):
        self.client.force_authenticate(user=user)


class AuthApiTests(WarehouseApiTestCase):
    def test_login_returns_token_and_role(self):
        response = self.client.post(
            "/api/auth/login/",
            {"username": "tech_user", "password": "TechPass-2026!"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("token", response.data)
        self.assertEqual(response.data["user"]["role"], User.Role.TECHNICIAN)

    def test_login_rejects_bad_password(self):
        response = self.client.post(
            "/api/auth/login/",
            {"username": "tech_user", "password": "wrong-password"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_me_requires_authentication(self):
        response = self.client.get("/api/auth/me/")
        self.assertEqual(response.status_code, 401)

    def test_logout_invalidates_the_current_token(self):
        login = self.client.post(
            "/api/auth/login/",
            {"username": "tech_user", "password": "TechPass-2026!"},
            format="json",
        )
        token = login.data["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")

        self.assertEqual(self.client.get("/api/auth/me/").status_code, 200)
        self.assertEqual(self.client.post("/api/auth/logout/").status_code, 204)
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)


class LocationApiTests(WarehouseApiTestCase):
    def test_map_is_readable_by_every_role(self):
        for user in (self.admin, self.auditor, self.technician):
            with self.subTest(role=user.role):
                self.authenticate(user)
                response = self.client.get("/api/locations/")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(len(response.data["locations"]), 25)

    def test_map_marks_transfer_occupied_and_free_cells(self):
        self.authenticate(self.auditor)
        response = self.client.get("/api/locations/")
        by_code = {
            location["code"]: location for location in response.data["locations"]
        }

        self.assertEqual(by_code["A1"]["status"], "transfer")
        self.assertIsNone(by_code["A1"]["pallet"])
        self.assertEqual(by_code["C3"]["status"], "occupied")
        self.assertEqual(
            by_code["C3"]["pallet"]["pallet_number"],
            "DEMO-1",
        )
        self.assertEqual(by_code["B2"]["status"], "free")
        self.assertEqual(response.data["totals"]["storage_locations"], 24)
        self.assertEqual(response.data["totals"]["occupied"], 1)
        self.assertEqual(response.data["totals"]["free"], 23)

    def test_map_requires_authentication(self):
        response = self.client.get("/api/locations/")
        self.assertEqual(response.status_code, 401)

    def test_pallet_details_are_readable_by_every_role(self):
        for user in (self.admin, self.auditor, self.technician):
            with self.subTest(role=user.role):
                self.authenticate(user)
                response = self.client.get(
                    f"/api/pallets/{self.demo_pallet.pk}/"
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data["pallet_number"], "DEMO-1")
                self.assertEqual(response.data["location"], "C3")
                self.assertEqual(response.data["loaded_by"], "tech_user")

    def test_pallet_details_require_authentication(self):
        response = self.client.get(f"/api/pallets/{self.demo_pallet.pk}/")
        self.assertEqual(response.status_code, 401)


class LoadApiTests(WarehouseApiTestCase):
    def load_payload(self, **overrides):
        payload = {
            "pallet_number": "P-100",
            "barcode": "BC-100",
            "item_name": "Steel bearings",
            "quantity": 40,
            "destination": "B2",
        }
        payload.update(overrides)
        return payload

    def test_technician_can_load_a_pallet(self):
        self.authenticate(self.technician)
        response = self.client.post(
            "/api/operations/load/",
            self.load_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        pallet = Pallet.objects.get(pallet_number="P-100")
        self.assertEqual(pallet.status, Pallet.Status.IN_STORAGE)
        self.assertEqual(pallet.location.code, "B2")
        self.assertEqual(pallet.loaded_by, self.technician)

        movement = Movement.objects.get(kind=Movement.Kind.LOAD)
        self.assertEqual(movement.from_location, "A1")
        self.assertEqual(movement.to_location, "B2")
        self.assertEqual(movement.actor, self.technician)

        map_response = self.client.get("/api/locations/")
        by_code = {
            location["code"]: location
            for location in map_response.data["locations"]
        }
        self.assertEqual(by_code["B2"]["status"], "occupied")
        self.assertEqual(by_code["B2"]["pallet"]["pallet_number"], "P-100")

    def test_admin_can_load_a_pallet(self):
        self.authenticate(self.admin)
        response = self.client.post(
            "/api/operations/load/",
            self.load_payload(pallet_number="P-ADMIN", barcode="BC-ADMIN"),
            format="json",
        )
        self.assertEqual(response.status_code, 201)

    def test_auditor_cannot_load_a_pallet(self):
        self.authenticate(self.auditor)
        response = self.client.post(
            "/api/operations/load/",
            self.load_payload(),
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Pallet.objects.filter(pallet_number="P-100").exists())

    def test_anonymous_user_cannot_load_a_pallet(self):
        response = self.client.post(
            "/api/operations/load/",
            self.load_payload(),
            format="json",
        )
        self.assertEqual(response.status_code, 401)

    def test_occupied_destination_is_a_conflict(self):
        self.authenticate(self.technician)
        response = self.client.post(
            "/api/operations/load/",
            self.load_payload(destination="C3"),
            format="json",
        )
        self.assertEqual(response.status_code, 409)
        self.assertIn("already occupied", response.data["detail"])

    def test_second_load_to_the_same_location_is_rejected(self):
        self.authenticate(self.technician)
        first = self.client.post(
            "/api/operations/load/",
            self.load_payload(pallet_number="P-FIRST", barcode="BC-FIRST"),
            format="json",
        )
        second = self.client.post(
            "/api/operations/load/",
            self.load_payload(pallet_number="P-SECOND", barcode="BC-SECOND"),
            format="json",
        )
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 409)
        self.assertEqual(
            Pallet.objects.filter(
                location=self.free,
                status=Pallet.Status.IN_STORAGE,
            ).count(),
            1,
        )

    def test_transfer_point_cannot_be_a_destination(self):
        self.authenticate(self.technician)
        response = self.client.post(
            "/api/operations/load/",
            self.load_payload(destination="A1"),
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("destination", response.data)

    def test_unknown_destination_is_rejected(self):
        self.authenticate(self.technician)
        response = self.client.post(
            "/api/operations/load/",
            self.load_payload(destination="Z9"),
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("destination", response.data)

    def test_quantity_must_be_a_positive_integer(self):
        self.authenticate(self.technician)
        response = self.client.post(
            "/api/operations/load/",
            self.load_payload(quantity=0),
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("quantity", response.data)

    def test_duplicate_pallet_number_is_rejected(self):
        self.authenticate(self.technician)
        response = self.client.post(
            "/api/operations/load/",
            self.load_payload(pallet_number="DEMO-1", barcode="BC-NEW"),
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("pallet_number", response.data)

    def test_duplicate_barcode_is_rejected(self):
        self.authenticate(self.technician)
        response = self.client.post(
            "/api/operations/load/",
            self.load_payload(pallet_number="P-NEW", barcode="BC-DEMO-1"),
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("barcode", response.data)

    def test_destination_is_normalised_to_upper_case(self):
        self.authenticate(self.technician)
        response = self.client.post(
            "/api/operations/load/",
            self.load_payload(destination="b2"),
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["pallet"]["location"], "B2")


class UnloadApiTests(WarehouseApiTestCase):
    def test_technician_can_unload_a_pallet(self):
        self.authenticate(self.technician)
        response = self.client.post(
            "/api/operations/unload/",
            {"location": "C3"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.demo_pallet.refresh_from_db()
        self.assertEqual(self.demo_pallet.status, Pallet.Status.REMOVED)
        self.assertIsNone(self.demo_pallet.location)
        self.assertEqual(self.demo_pallet.last_location_code, "C3")
        self.assertIsNotNone(self.demo_pallet.removed_at)

        movement = Movement.objects.get(kind=Movement.Kind.UNLOAD)
        self.assertEqual(movement.from_location, "C3")
        self.assertEqual(movement.to_location, "A1")

        map_response = self.client.get("/api/locations/")
        by_code = {
            location["code"]: location
            for location in map_response.data["locations"]
        }
        self.assertEqual(by_code["C3"]["status"], "free")

    def test_admin_can_unload_a_pallet(self):
        self.authenticate(self.admin)
        response = self.client.post(
            "/api/operations/unload/",
            {"location": "C3"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)

    def test_auditor_cannot_unload_a_pallet(self):
        self.authenticate(self.auditor)
        response = self.client.post(
            "/api/operations/unload/",
            {"location": "C3"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.demo_pallet.refresh_from_db()
        self.assertEqual(self.demo_pallet.status, Pallet.Status.IN_STORAGE)

    def test_anonymous_user_cannot_unload_a_pallet(self):
        response = self.client.post(
            "/api/operations/unload/",
            {"location": "C3"},
            format="json",
        )
        self.assertEqual(response.status_code, 401)

    def test_empty_location_is_rejected(self):
        self.authenticate(self.technician)
        response = self.client.post(
            "/api/operations/unload/",
            {"location": "D4"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("location", response.data)

    def test_transfer_point_is_rejected(self):
        self.authenticate(self.technician)
        response = self.client.post(
            "/api/operations/unload/",
            {"location": "A1"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("location", response.data)

    def test_unloading_the_same_location_twice_is_rejected(self):
        self.authenticate(self.technician)
        first = self.client.post(
            "/api/operations/unload/",
            {"location": "C3"},
            format="json",
        )
        second = self.client.post(
            "/api/operations/unload/",
            {"location": "C3"},
            format="json",
        )
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 400)

    def test_removed_pallet_number_cannot_be_reused(self):
        self.authenticate(self.technician)
        self.client.post(
            "/api/operations/unload/",
            {"location": "C3"},
            format="json",
        )
        response = self.client.post(
            "/api/operations/load/",
            {
                "pallet_number": "DEMO-1",
                "barcode": "BC-REUSE",
                "item_name": "Reused number",
                "quantity": 1,
                "destination": "B2",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("pallet_number", response.data)


class DatabaseConstraintTests(WarehouseApiTestCase):
    def test_two_active_pallets_cannot_share_a_location(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Pallet.objects.create(
                    pallet_number="P-DUPLICATE",
                    barcode="BC-DUPLICATE",
                    item_name="Duplicate placement",
                    quantity=1,
                    location=self.occupied,
                    loaded_by=self.technician,
                )

    def test_pallet_numbers_are_globally_unique(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Pallet.objects.create(
                    pallet_number="DEMO-1",
                    barcode="BC-OTHER",
                    item_name="Duplicate number",
                    quantity=1,
                    location=self.free,
                    loaded_by=self.technician,
                )
