from datetime import timedelta

from django.utils import timezone

from warehouse.models import OccupancySnapshot
from warehouse.tests.base import WarehouseApiTestCase


class ShuttleApiTests(WarehouseApiTestCase):
    def test_every_role_can_view_the_shuttle(self):
        for user in (self.admin, self.auditor, self.technician):
            with self.subTest(role=user.role):
                self.authenticate(user)
                response = self.client.get("/api/shuttle/")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data["identifier"], "SHTL-01")
                self.assertEqual(response.data["status"], "IDLE")
                self.assertEqual(response.data["battery_percent"], 87)

    def test_shuttle_requires_authentication(self):
        self.assertEqual(self.client.get("/api/shuttle/").status_code, 401)


class DashboardSummaryApiTests(WarehouseApiTestCase):
    def test_auditor_and_admin_can_view_the_summary(self):
        for user in (self.auditor, self.admin):
            with self.subTest(role=user.role):
                self.authenticate(user)
                response = self.client.get("/api/dashboard/summary/")
                self.assertEqual(response.status_code, 200)

    def test_technician_cannot_view_the_summary(self):
        self.authenticate(self.technician)
        response = self.client.get("/api/dashboard/summary/")
        self.assertEqual(response.status_code, 403)

    def test_summary_requires_authentication(self):
        response = self.client.get("/api/dashboard/summary/")
        self.assertEqual(response.status_code, 401)

    def test_summary_counts_match_current_occupancy(self):
        self.authenticate(self.auditor)
        data = self.client.get("/api/dashboard/summary/").data

        self.assertEqual(data["storage_locations"], 24)
        self.assertEqual(data["occupied"], 1)
        self.assertEqual(data["free"], 23)
        self.assertEqual(data["total_pallets"], 1)
        self.assertEqual(data["total_units"], 5)
        self.assertEqual(data["utilization_percent"], 4.2)
        self.assertEqual(data["oldest_pallet"]["pallet_number"], "DEMO-1")
        self.assertEqual(data["oldest_pallet"]["location"], "C3")

    def test_row_breakdown_excludes_the_transfer_point(self):
        self.authenticate(self.auditor)
        data = self.client.get("/api/dashboard/summary/").data
        by_row = {row["row"]: row for row in data["row_breakdown"]}

        self.assertEqual(by_row[1]["storage_locations"], 4)
        self.assertEqual(by_row[1]["occupied"], 0)
        self.assertEqual(by_row[2]["storage_locations"], 5)
        self.assertEqual(by_row[3]["storage_locations"], 5)
        self.assertEqual(by_row[3]["occupied"], 1)
        self.assertEqual(by_row[3]["free"], 4)
        self.assertEqual(sum(row["storage_locations"] for row in data["row_breakdown"]), 24)

    def test_summary_lists_recent_movements(self):
        self.authenticate(self.technician)
        self.client.post(
            "/api/operations/unload/",
            {"location": "C3"},
            format="json",
        )

        self.authenticate(self.auditor)
        data = self.client.get("/api/dashboard/summary/").data
        self.assertEqual(len(data["recent_movements"]), 1)
        movement = data["recent_movements"][0]
        self.assertEqual(movement["kind"], "UNLOAD")
        self.assertEqual(movement["pallet_number"], "DEMO-1")
        self.assertEqual(movement["from_location"], "C3")
        self.assertEqual(movement["to_location"], "A1")
        self.assertEqual(movement["actor"], "tech_user")


class DashboardHistoryApiTests(WarehouseApiTestCase):
    def test_default_history_has_seven_contiguous_days(self):
        self.authenticate(self.auditor)
        response = self.client.get("/api/dashboard/history/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["days"], 7)
        self.assertEqual(len(response.data["points"]), 7)

        dates = [point["date"] for point in response.data["points"]]
        expected = [
            (timezone.localdate() - timedelta(days=offset)).isoformat()
            for offset in range(6, -1, -1)
        ]
        self.assertEqual(dates, expected)

    def test_today_is_live_and_past_days_use_snapshots(self):
        self.authenticate(self.auditor)
        points = self.client.get("/api/dashboard/history/").data["points"]

        self.assertTrue(all(p["source"] == "snapshot" for p in points[:-1]))
        self.assertEqual(points[-1]["source"], "live")
        self.assertEqual(points[-1]["occupied"], 1)
        self.assertEqual(points[-1]["free"], 23)

        yesterday = points[-2]
        self.assertEqual(yesterday["occupied"], 8)
        self.assertEqual(yesterday["free"], 16)
        self.assertEqual(yesterday["total"], 24)

    def test_history_respects_the_days_parameter(self):
        self.authenticate(self.auditor)
        response = self.client.get("/api/dashboard/history/?days=3")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["days"], 3)
        self.assertEqual(len(response.data["points"]), 3)

    def test_missing_snapshot_is_reported_as_missing(self):
        self.authenticate(self.auditor)
        yesterday = timezone.localdate() - timedelta(days=1)
        OccupancySnapshot.objects.filter(date=yesterday).delete()

        points = self.client.get("/api/dashboard/history/").data["points"]
        self.assertEqual(points[-2]["source"], "missing")
        self.assertIsNone(points[-2]["occupied"])
        self.assertIsNone(points[-2]["free"])

    def test_invalid_days_are_rejected(self):
        self.authenticate(self.auditor)
        for value in ("0", "31", "abc"):
            with self.subTest(value=value):
                response = self.client.get(
                    f"/api/dashboard/history/?days={value}"
                )
                self.assertEqual(response.status_code, 400)
                self.assertIn("days", response.data)

    def test_technician_cannot_view_history(self):
        self.authenticate(self.technician)
        response = self.client.get("/api/dashboard/history/")
        self.assertEqual(response.status_code, 403)

    def test_history_requires_authentication(self):
        response = self.client.get("/api/dashboard/history/")
        self.assertEqual(response.status_code, 401)


class DashboardRoleTests(WarehouseApiTestCase):
    def test_admin_can_view_history(self):
        self.authenticate(self.admin)
        self.assertEqual(
            self.client.get("/api/dashboard/history/").status_code,
            200,
        )

    def test_auditor_is_read_only_for_stock(self):
        self.authenticate(self.auditor)
        response = self.client.post(
            "/api/operations/load/",
            {
                "pallet_number": "P-AUDITOR",
                "barcode": "BC-AUDITOR",
                "item_name": "Should fail",
                "quantity": 1,
                "destination": "B2",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 403)


class UserRoleGuardTests(WarehouseApiTestCase):
    def test_only_an_admin_role_can_reach_user_admin_endpoints(self):
        for user in (self.auditor, self.technician):
            with self.subTest(role=user.role):
                self.authenticate(user)
                response = self.client.get("/api/users/")
                self.assertEqual(response.status_code, 403)

    def test_user_admin_requires_authentication(self):
        self.assertEqual(self.client.get("/api/users/").status_code, 401)
