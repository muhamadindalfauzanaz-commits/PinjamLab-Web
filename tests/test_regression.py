from datetime import date
from concurrent.futures import ThreadPoolExecutor
import unittest

from app import create_app


class RegressionTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app({"TESTING": True, "AUTH_REQUIRED": False, "LAB_TODAY": date(2026, 11, 16)})
        self.client = self.app.test_client()

    def snapshot(self):
        return {name: self.client.get("/api/" + name).json["data"]
                for name in ("alat", "peminjam", "peminjaman")}

    def tool(self, **changes):
        return {"nama": "Breadboard", "kategori": "Elektronika", "kondisi": "Baik", **changes}

    def loan(self, **changes):
        return {"alat_id": "A002", "peminjam_id": "M003", "tanggal_pinjam": "2026-11-16",
                "tanggal_kembali_rencana": "2026-11-20", "status": "Dipinjam", **changes}

    def test_head_collections_are_successful_and_read_only(self):
        before = self.snapshot()
        for entity in before:
            with self.subTest(entity=entity):
                response = self.client.head("/api/" + entity)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data, b"")
        self.assertEqual(self.snapshot(), before)

    def test_head_details_never_delete_records(self):
        before = self.snapshot()
        for path in ("alat/A002", "peminjam/M003", "peminjaman/P001", "peminjaman/P002"):
            with self.subTest(path=path):
                response = self.client.head("/api/" + path)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data, b"")
        self.assertEqual(self.snapshot(), before)

    def test_options_and_unsupported_methods_do_not_mutate(self):
        before = self.snapshot()
        for path in ("/api/alat", "/api/alat/A002", "/api/peminjaman/P001"):
            self.assertEqual(self.client.options(path).status_code, 200)
            for method in ("PATCH", "TRACE"):
                self.assertEqual(self.client.open(path, method=method).status_code, 405)
        self.assertEqual(self.snapshot(), before)

    def test_untrusted_host_is_rejected(self):
        self.assertEqual(self.client.get("/api/dashboard", base_url="http://evil.example").status_code, 400)
        self.assertEqual(self.client.get("/", base_url="http://evil.example").status_code, 400)

    def test_default_local_hosts_and_port_work(self):
        for origin in ("http://localhost:8000", "http://127.0.0.1:8000"):
            self.assertEqual(self.client.get("/api/health", base_url=origin).status_code, 200)

    def test_custom_host_configuration(self):
        client = create_app({"TESTING": True, "AUTH_REQUIRED": False, "TRUSTED_HOSTS": ["lab.example.com"]}).test_client()
        self.assertEqual(client.get("/api/health", base_url="https://lab.example.com").status_code, 200)
        self.assertEqual(client.get("/api/health", base_url="https://evil.example").status_code, 400)

    def test_cross_origin_mutations_rejected_without_data_changes(self):
        before = self.snapshot()
        for method, path, body in (
            ("POST", "/api/alat", self.tool()),
            ("PUT", "/api/alat/A002", self.tool()),
            ("DELETE", "/api/peminjaman/P002", None),
        ):
            with self.subTest(method=method):
                response = self.client.open(path, method=method, json=body, headers={"Origin": "https://evil.example"})
                self.assertEqual(response.status_code, 403)
        self.assertEqual(self.snapshot(), before)

    def test_same_origin_mutation_is_allowed(self):
        response = self.client.post("/api/alat", json=self.tool(), base_url="http://127.0.0.1:8000",
                                    headers={"Origin": "http://127.0.0.1:8000"})
        self.assertEqual(response.status_code, 201)

    def test_control_characters_are_rejected(self):
        before = self.snapshot()
        for char in ("\x00", "\n", "\t", "\x7f", "\x85"):
            with self.subTest(char=repr(char)):
                self.assertEqual(self.client.post("/api/alat", json=self.tool(nama="Alat" + char)).status_code, 400)
                body = {"nama": "Dina", "nim": "900000000099", "email": "dina" + char + "@example.com"}
                self.assertEqual(self.client.post("/api/peminjam", json=body).status_code, 400)
        self.assertEqual(self.snapshot(), before)

    def test_whitespace_normalization_and_unicode_names(self):
        response = self.client.post("/api/alat", json=self.tool(nama="  Sensor Suhu  ", kategori="  Elektronika  "))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json["data"]["nama"], "Sensor Suhu")
        self.assertEqual(response.json["data"]["kategori"], "Elektronika")
        person = {"nama": "José O’Neil", "nim": "900000000099", "email": "JOSE@example.com"}
        response = self.client.post("/api/peminjam", json=person)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json["data"]["email"], "jose@example.com")

    def test_length_boundaries_and_wrong_types(self):
        response = self.client.post("/api/alat", json=self.tool(nama="A" * 100, kategori="K" * 60))
        self.assertEqual(response.status_code, 201)
        for body in (self.tool(nama="A" * 101), self.tool(kategori="K" * 61),
                     self.tool(nama=5), self.tool(nama=True), self.tool(kategori={}), self.tool(kondisi="Rusak")):
            self.assertEqual(self.client.post("/api/alat", json=body).status_code, 400)

    def test_oversized_payload_rejected(self):
        before = self.snapshot()
        response = self.client.post("/api/alat", json=self.tool(nama="A" * 40000))
        self.assertEqual(response.status_code, 413)
        self.assertIsInstance(response.json["error"], str)
        self.assertEqual(self.snapshot(), before)

    def test_invalid_update_does_not_overwrite_original(self):
        before = self.snapshot()
        self.assertEqual(self.client.put("/api/alat/A002", json=self.tool(nama="")).status_code, 400)
        self.assertEqual(self.client.put("/api/peminjaman/P001", json=self.loan(status="Selesai")).status_code, 400)
        self.assertEqual(self.snapshot(), before)

    def test_duplicate_borrower_on_update_preserves_original(self):
        before = self.snapshot()
        body = {"nama": "Citra Ayu", "nim": "900000000001", "email": "citra@example.test"}
        self.assertEqual(self.client.put("/api/peminjam/M003", json=body).status_code, 409)
        self.assertEqual(self.snapshot(), before)

    def test_id_and_computed_status_cannot_be_overwritten(self):
        response = self.client.put("/api/alat/A002", json=self.tool(id="A999", status="Dipinjam"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["data"]["id"], "A002")
        self.assertEqual(response.json["data"]["status"], "Tersedia")
        self.assertEqual(self.client.get("/api/alat/A999").status_code, 404)

    def test_future_borrow_date_rejected(self):
        before = self.snapshot()
        for status in ("Dipinjam", "Dikembalikan"):
            self.assertEqual(self.client.post("/api/peminjaman", json=self.loan(
                tanggal_pinjam="2026-11-17", status=status)).status_code, 400)
        self.assertEqual(self.snapshot(), before)

    def test_past_due_active_loan_remains_borrowed(self):
        response = self.client.post("/api/peminjaman", json=self.loan(
            tanggal_pinjam="2026-11-01", tanggal_kembali_rencana="2026-11-02"))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(self.client.get("/api/alat/A002").json["data"]["status"], "Dipinjam")

    def test_markup_is_returned_as_json_text(self):
        payload = '<img src=x onerror="alert(1)">'
        response = self.client.post("/api/alat", json=self.tool(nama=payload))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json["data"]["nama"], payload)
        self.assertEqual(response.mimetype, "application/json")
        self.assertIn("script-src 'self'", response.headers["Content-Security-Policy"])

    def test_security_headers_and_no_store(self):
        response = self.client.get("/api/alat")
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")

    def test_concurrent_duplicate_nim_is_rejected(self):
        def register(_):
            with self.app.test_client() as client:
                return client.post("/api/peminjam", json={
                    "nama": "Dina", "nim": "900000000099", "email": "dina@example.com"
                }).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(register, range(2))), [201, 409])

    def test_leap_dates(self):
        response = self.client.post("/api/peminjaman", json=self.loan(
            tanggal_pinjam="2024-02-29", tanggal_kembali_rencana="2024-03-01", status="Dikembalikan"))
        self.assertEqual(response.status_code, 201)
        response = self.client.post("/api/peminjaman", json=self.loan(
            tanggal_pinjam="2025-02-29", tanggal_kembali_rencana="2025-03-01"))
        self.assertEqual(response.status_code, 400)

    def test_update_and_delete_missing_records(self):
        before = self.snapshot()
        for entity, body in (("alat", self.tool()), ("peminjam", {}), ("peminjaman", self.loan())):
            self.assertEqual(self.client.put(f"/api/{entity}/missing", json=body).status_code, 404)
            self.assertEqual(self.client.delete(f"/api/{entity}/missing").status_code, 404)
        self.assertEqual(self.snapshot(), before)

    def test_empty_collections_and_dashboard(self):
        self.assertEqual(self.client.put("/api/peminjaman/P001", json=self.loan(
            alat_id="A001", peminjam_id="M001", status="Dikembalikan")).status_code, 200)
        for entity in ("peminjaman", "alat", "peminjam"):
            records = self.client.get("/api/" + entity).json["data"]
            for record in records:
                self.assertEqual(self.client.delete(f'/api/{entity}/{record["id"]}').status_code, 200)
            self.assertEqual(self.client.get("/api/" + entity).json["data"], [])
        overview = self.client.get("/api/dashboard").json["data"]
        self.assertEqual(overview, {"total_alat": 0, "alat_tersedia": 0, "peminjaman_aktif": 0,
                                    "total_peminjam": 0, "terbaru": []})


if __name__ == "__main__":
    unittest.main()
