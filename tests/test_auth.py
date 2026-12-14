import unittest
from unittest.mock import patch

from app import create_app


class PetugasAuthTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app({"TESTING": True, "INVITE_CODE": "lab-test-only"})
        self.client = self.app.test_client()
        self.account = {
            "name": "Petugas Uji",
            "email": "petugas@example.com",
            "password": "Sandi-uji-lab",
            "confirmation": "Sandi-uji-lab",
            "invite": "lab-test-only",
        }

    def test_register_login_access_and_logout(self):
        self.assertTrue(self.client.get("/").location.endswith("/login"))
        self.assertEqual(self.client.get("/api/alat").status_code, 401)
        self.assertEqual(self.client.post("/api/auth/register", json=self.account).status_code, 201)
        self.assertEqual(self.client.post("/api/auth/login", json=self.account).status_code, 200)
        self.assertEqual(self.client.get("/api/alat").status_code, 200)
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.app.test_client().get("/api/alat").status_code, 401)
        self.assertEqual(self.client.post("/api/auth/logout").status_code, 200)
        self.assertEqual(self.client.get("/api/alat").status_code, 401)

    def test_profile_navigation_requires_login(self):
        profile_url = "/profil.html"
        self.assertTrue(self.client.get(profile_url).location.endswith("/login"))
        self.assertEqual(self.client.post("/api/auth/register", json=self.account).status_code, 201)
        self.assertEqual(self.client.post("/api/auth/login", json=self.account).status_code, 200)

        dashboard = self.client.get("/")
        profile = self.client.get(profile_url)
        self.assertIn(b'href="/profil.html"', dashboard.data)
        self.assertEqual(profile.status_code, 200)
        self.assertIn(b'data-page=', dashboard.data)
        self.assertIn(b'href="/#peminjaman"', profile.data)
        self.assertIn(b'aria-current="page"', profile.data)
        self.assertIn(b'<h1>Profil Kelompok</h1>', profile.data)
        self.assertEqual(profile.headers["Cache-Control"], "no-store")

    def test_reject_wrong_invite_and_password(self):
        self.assertEqual(self.client.post("/api/auth/register", json={
            **self.account, "invite": "salah"
        }).status_code, 403)
        self.assertEqual(self.client.post("/api/auth/register", json={
            **self.account, "confirmation": "berbeda"
        }).status_code, 400)
        self.assertEqual(self.client.post("/api/auth/register", json=self.account).status_code, 201)
        self.assertEqual(self.client.post("/api/auth/register", json=self.account).status_code, 409)
        self.assertEqual(self.client.post("/api/auth/login", json={
            **self.account, "password": "Sandi-salah"
        }).status_code, 401)

    def test_login_attempts_reset_after_window(self):
        path = "/api/auth/login"
        with patch("app.monotonic", return_value=100):
            for _ in range(10):
                self.assertEqual(self.client.post(path, json=self.account).status_code, 401)
            blocked = self.client.post(path, json=self.account)
            self.assertEqual(blocked.status_code, 429)
            self.assertEqual(blocked.headers["Retry-After"], "60")
        with patch("app.monotonic", return_value=160):
            self.assertEqual(self.client.post(path, json=self.account).status_code, 401)

    def test_attempt_limit_is_scoped_to_address_and_action(self):
        path = "/api/auth/register"
        invalid_account = {**self.account, "invite": "salah"}
        for _ in range(10):
            self.assertEqual(self.client.post(path, json=invalid_account).status_code, 403)
        self.assertEqual(self.client.post(path, json=invalid_account).status_code, 429)
        self.assertEqual(self.client.post("/api/auth/login", json=self.account).status_code, 401)
        self.assertEqual(self.client.post(
            path, json=invalid_account, environ_overrides={"REMOTE_ADDR": "127.0.0.2"}
        ).status_code, 403)
