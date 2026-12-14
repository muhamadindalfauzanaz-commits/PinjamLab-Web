import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from app import create_app


class DevelopmentConfigTest(unittest.TestCase):
    def test_frontend_date_limit_and_api_use_the_configured_timezone(self):
        with patch.dict("os.environ", {"PINJAMLAB_TIME_ZONE": "Pacific/Honolulu"}):
            app = create_app({"TESTING": True, "AUTH_REQUIRED": False})
        client = app.test_client()
        self.assertIn(b'data-lab-time-zone="Pacific/Honolulu"', client.get("/").data)

        loan = {
            "alat_id": "A002",
            "peminjam_id": "M001",
            "tanggal_pinjam": "2026-12-14",
            "tanggal_kembali_rencana": "2026-12-14",
            "status": "Dikembalikan",
        }
        now = datetime(2026, 12, 14, 2, tzinfo=timezone.utc)
        with patch("app.datetime") as clock:
            clock.now.side_effect = lambda zone: now.astimezone(zone)
            response = client.post("/api/peminjaman", json=loan)

        self.assertEqual(response.status_code, 400)
        self.assertIn("Pacific/Honolulu", response.get_json()["error"])

    def test_invalid_timezone_fails_at_startup(self):
        with patch.dict("os.environ", {"PINJAMLAB_TIME_ZONE": "invalid/zone"}):
            with self.assertRaisesRegex(ValueError, "PINJAMLAB_TIME_ZONE"):
                create_app()
