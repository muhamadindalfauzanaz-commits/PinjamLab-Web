from concurrent.futures import ThreadPoolExecutor
from datetime import date
import unittest

from app import create_app


class PinjamLabTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app({"TESTING": True, "AUTH_REQUIRED": False, "LAB_TODAY": date(2026, 11, 16)})
        self.client = self.app.test_client()

    def loan(self, **changes):
        return {
            "alat_id": "A002", "peminjam_id": "M003", "tanggal_pinjam": "2026-11-16",
            "tanggal_kembali_rencana": "2026-11-20", "status": "Dipinjam", **changes,
        }

    def get_data(self, path):
        response = self.client.get("/api/" + path)
        self.assertEqual(response.status_code, 200)
        return response.json["data"]

    def test_frontend_and_health(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"PinjamLab", response.data)
        for path in ("/static/app.js", "/static/style.css", "/static/logo.svg", "/static/icons.svg"):
            with self.client.get(path) as asset:
                self.assertEqual(asset.status_code, 200)
        self.assertFalse(self.client.get("/api/health").json["database"])

    def test_crud_alat(self):
        body = {"nama": "Breadboard", "kategori": "Elektronika", "kondisi": "Baik"}
        response = self.client.post("/api/alat", json=body)
        self.assertEqual(response.status_code, 201)
        record_id = response.json["data"]["id"]
        self.assertEqual(self.get_data("alat/" + record_id)["nama"], "Breadboard")
        response = self.client.put("/api/alat/" + record_id, json={**body, "nama": "Breadboard Besar"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["data"]["nama"], "Breadboard Besar")
        self.assertEqual(self.client.delete("/api/alat/" + record_id).status_code, 200)
        self.assertEqual(self.client.get("/api/alat/" + record_id).status_code, 404)

    def test_crud_peminjam(self):
        body = {"nama": "Dina", "nim": "900000000099", "email": "dina@example.com"}
        response = self.client.post("/api/peminjam", json=body)
        self.assertEqual(response.status_code, 201)
        record_id = response.json["data"]["id"]
        self.assertEqual(self.get_data("peminjam/" + record_id)["nama"], "Dina")
        self.assertEqual(self.client.put("/api/peminjam/" + record_id, json={**body, "nama": "Dina Putri"}).status_code, 200)
        self.assertEqual(self.get_data("peminjam/" + record_id)["nama"], "Dina Putri")
        self.assertEqual(self.client.delete("/api/peminjam/" + record_id).status_code, 200)
        self.assertEqual(self.client.get("/api/peminjam/" + record_id).status_code, 404)

    def test_crud_peminjaman_and_join_three_entities(self):
        response = self.client.post("/api/peminjaman", json=self.loan())
        self.assertEqual(response.status_code, 201)
        record = response.json["data"]
        self.assertEqual(record["alat_nama"], "Arduino Uno")
        self.assertEqual(record["peminjam_nama"], "Citra Ayu")
        path = "peminjaman/" + record["id"]
        self.assertEqual(self.get_data(path)["status"], "Dipinjam")
        self.assertEqual(self.client.put("/api/" + path, json=self.loan(status="Dikembalikan")).status_code, 200)
        self.assertEqual(self.get_data(path)["status"], "Dikembalikan")
        self.assertEqual(self.client.delete("/api/" + path).status_code, 200)
        self.assertEqual(self.client.get("/api/" + path).status_code, 404)

    def test_borrow_and_return_update_availability_and_dashboard(self):
        before = self.get_data("dashboard")
        response = self.client.post("/api/peminjaman", json=self.loan())
        record_id = response.json["data"]["id"]
        self.assertEqual(self.get_data("alat/A002")["status"], "Dipinjam")
        current = self.get_data("dashboard")
        self.assertEqual(current["peminjaman_aktif"], before["peminjaman_aktif"] + 1)
        self.assertEqual(current["alat_tersedia"], before["alat_tersedia"] - 1)
        self.client.put("/api/peminjaman/" + record_id, json=self.loan(status="Dikembalikan"))
        self.assertEqual(self.get_data("alat/A002")["status"], "Tersedia")
        self.assertEqual(self.get_data("dashboard")["alat_tersedia"], before["alat_tersedia"])

    def test_delete_active_loan_requires_return(self):
        response = self.client.post("/api/peminjaman", json=self.loan())
        record_id = response.json["data"]["id"]
        self.assertEqual(self.client.delete("/api/peminjaman/" + record_id).status_code, 409)
        self.assertEqual(self.get_data("alat/A002")["status"], "Dipinjam")
        self.assertEqual(self.get_data("peminjaman/" + record_id)["status"], "Dipinjam")
        self.client.put("/api/peminjaman/" + record_id, json=self.loan(status="Dikembalikan"))
        self.assertEqual(self.client.delete("/api/peminjaman/" + record_id).status_code, 200)
        self.assertEqual(self.get_data("alat/A002")["status"], "Tersedia")

    def test_prevent_double_booking(self):
        before = len(self.get_data("peminjaman"))
        response = self.client.post("/api/peminjaman", json=self.loan(alat_id="A001"))
        self.assertEqual(response.status_code, 409)
        self.assertEqual(len(self.get_data("peminjaman")), before)

    def test_concurrent_requests_cannot_double_book(self):
        def borrow(_):
            with self.app.test_client() as client:
                return client.post("/api/peminjaman", json=self.loan()).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = list(pool.map(borrow, range(2)))
        self.assertEqual(sorted(statuses), [201, 409])

    def test_reject_invalid_dates_and_missing_reference(self):
        for changes in (
            {"tanggal_pinjam": "2026-02-30"}, {"tanggal_pinjam": "20261116"},
            {"tanggal_kembali_rencana": "2026-11-01"}, {"alat_id": "A999"}, {"peminjam_id": "M999"},
        ):
            with self.subTest(changes=changes):
                self.assertEqual(self.client.post("/api/peminjaman", json=self.loan(**changes)).status_code, 400)
        self.assertEqual(len(self.get_data("peminjaman")), 2)

    def test_reject_empty_and_non_object_payloads(self):
        for payload in ({}, [], "data", None):
            with self.subTest(payload=payload):
                self.assertEqual(self.client.post("/api/alat", json=payload).status_code, 400)
        self.assertEqual(self.client.post("/api/alat", data="{broken", content_type="application/json").status_code, 400)

    def test_duplicate_nim_email_and_invalid_borrower(self):
        body = {"nama": "Dina", "nim": "900000000001", "email": "dina@example.com"}
        self.assertEqual(self.client.post("/api/peminjam", json=body).status_code, 409)
        self.assertEqual(self.client.post("/api/peminjam", json={**body, "nim": "900000000099", "email": "ALYA@example.test"}).status_code, 409)
        self.assertEqual(self.client.post("/api/peminjam", json={**body, "nim": "abc"}).status_code, 400)
        self.assertEqual(self.client.post("/api/peminjam", json={**body, "email": "email-salah"}).status_code, 400)

    def test_reference_protection(self):
        for path in ("alat/A001", "alat/A003", "peminjam/M001", "peminjam/M002"):
            self.assertEqual(self.client.delete("/api/" + path).status_code, 409)
        self.assertEqual(self.client.delete("/api/peminjaman/P002").status_code, 200)
        self.assertEqual(self.client.delete("/api/alat/A003").status_code, 200)

    def test_maintenance_rules(self):
        self.assertEqual(self.client.post("/api/peminjaman", json=self.loan(alat_id="A004")).status_code, 409)
        body = {"nama": "Multimeter Digital", "kategori": "Elektronika", "kondisi": "Perawatan"}
        self.assertEqual(self.client.put("/api/alat/A001", json=body).status_code, 409)

    def test_edit_loan_to_another_available_tool(self):
        response = self.client.put("/api/peminjaman/P001", json=self.loan(alat_id="A002", peminjam_id="M001"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.get_data("alat/A001")["status"], "Tersedia")
        self.assertEqual(self.get_data("alat/A002")["status"], "Dipinjam")

    def test_edit_cannot_create_conflicting_active_loan(self):
        response = self.client.put("/api/peminjaman/P002", json=self.loan(alat_id="A001", peminjam_id="M002"))
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.get_data("peminjaman/P002")["status"], "Dikembalikan")

    def test_join_reflects_renamed_entity(self):
        body = {"nama": "Multimeter Baru", "kategori": "Elektronika", "kondisi": "Baik"}
        self.client.put("/api/alat/A001", json=body)
        self.assertEqual(self.get_data("peminjaman/P001")["alat_nama"], "Multimeter Baru")

    def test_new_process_starts_from_seed_data(self):
        self.client.delete("/api/peminjam/M003")
        self.assertEqual(len(self.get_data("peminjam")), 2)
        other_client = create_app({"TESTING": True, "AUTH_REQUIRED": False}).test_client()
        self.assertEqual(len(other_client.get("/api/peminjam").json["data"]), 3)

    def test_unknown_entity_record_and_method(self):
        self.assertEqual(self.client.get("/api/unknown").status_code, 404)
        self.assertEqual(self.client.get("/api/alat/A999").status_code, 404)
        self.assertEqual(self.client.patch("/api/alat/A001", json={}).status_code, 405)


if __name__ == "__main__":
    unittest.main()
