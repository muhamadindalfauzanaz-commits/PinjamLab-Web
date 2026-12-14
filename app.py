import argparse
from copy import deepcopy
from datetime import date, datetime
from math import ceil
import os
from pathlib import Path
import re
from secrets import compare_digest, token_hex
from threading import RLock
from time import monotonic
import unicodedata
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import load_dotenv
from flask import Flask, jsonify, redirect, render_template, request, session, url_for
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

from seed_data import DATA_AWAL

load_dotenv(Path(__file__).with_name(".env"))


class APIError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(
        MAX_CONTENT_LENGTH=32 * 1024,
        SECRET_KEY=os.environ.get("PINJAMLAB_SECRET_KEY") or token_hex(32),
        LAB_TIME_ZONE=os.environ.get("PINJAMLAB_TIME_ZONE", "Asia/Jakarta"),
        SESSION_COOKIE_SAMESITE="Lax",
        AUTH_REQUIRED=True,
        INVITE_CODE=os.environ.get("PINJAMLAB_INVITE_CODE"),
        TRUSTED_HOSTS=[host.strip() for host in os.environ.get(
            "PINJAMLAB_TRUSTED_HOSTS", "localhost,127.0.0.1"
        ).split(",") if host.strip()],
    )
    if test_config:
        app.config.update(test_config)
    try:
        lab_time_zone = ZoneInfo(app.config["LAB_TIME_ZONE"])
    except (ValueError, ZoneInfoNotFoundError) as error:
        raise ValueError("PINJAMLAB_TIME_ZONE harus berupa zona waktu IANA yang valid.") from error
    app.json.sort_keys = False

    data = deepcopy(DATA_AWAL)
    accounts = {}
    auth_attempts = {}
    lock = RLock()
    prefixes = {"alat": "A", "peminjam": "M", "peminjaman": "P"}
    counters = {key: max(int(i[1:]) for i in records) for key, records in data.items()}

    def require_record(entity, record_id):
        if record_id not in data[entity]:
            raise APIError("Data tidak ditemukan.", 404)
        return data[entity][record_id]

    def active_loan(tool_id, exclude_id=None):
        return next((p for p in data["peminjaman"].values()
                     if p["alat_id"] == tool_id and p["status"] == "Dipinjam"
                     and p["id"] != exclude_id), None)

    def tool_status(tool):
        if active_loan(tool["id"]):
            return "Dipinjam"
        return "Perawatan" if tool["kondisi"] == "Perawatan" else "Tersedia"

    def serialize(entity, record):
        result = dict(record)
        if entity == "alat":
            result["status"] = tool_status(record)
        elif entity == "peminjaman":
            result["alat_nama"] = data["alat"][record["alat_id"]]["nama"]
            borrower = data["peminjam"][record["peminjam_id"]]
            result["peminjam_nama"] = borrower["nama"]
            result["peminjam_nim"] = borrower["nim"]
        return result

    def text_field(body, name, label, maximum=100):
        value = body.get(name)
        if not isinstance(value, str) or not value.strip():
            raise APIError(f"{label} wajib diisi.")
        if any(unicodedata.category(char) == "Cc" for char in value):
            raise APIError(f"{label} tidak boleh mengandung karakter kontrol.")
        value = value.strip()
        if len(value) > maximum:
            raise APIError(f"{label} maksimal {maximum} karakter.")
        return value

    def validate(entity, body, record_id=None):
        if not isinstance(body, dict):
            raise APIError("Kirim data sebagai objek JSON.")
        if entity == "alat":
            record = {
                "nama": text_field(body, "nama", "Nama alat"),
                "kategori": text_field(body, "kategori", "Kategori", 60),
                "kondisi": text_field(body, "kondisi", "Kondisi", 20),
            }
            if record["kondisi"] not in ("Baik", "Perawatan"):
                raise APIError("Kondisi harus Baik atau Perawatan.")
            if record["kondisi"] == "Perawatan" and active_loan(record_id):
                raise APIError("Selesaikan peminjaman sebelum alat masuk perawatan.", 409)
            return record

        if entity == "peminjam":
            record = {
                "nama": text_field(body, "nama", "Nama peminjam"),
                "nim": text_field(body, "nim", "NIM", 20),
                "email": text_field(body, "email", "Email", 120).lower(),
            }
            if not re.fullmatch(r"[0-9]{5,20}", record["nim"]):
                raise APIError("NIM harus berisi 5 sampai 20 digit angka.")
            if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", record["email"]):
                raise APIError("Format email tidak valid.")
            for existing in data["peminjam"].values():
                if existing["id"] != record_id:
                    if existing["nim"] == record["nim"]:
                        raise APIError("NIM sudah terdaftar.", 409)
                    if existing["email"].lower() == record["email"]:
                        raise APIError("Email sudah terdaftar.", 409)
            return record

        record = {
            "alat_id": text_field(body, "alat_id", "Alat", 20),
            "peminjam_id": text_field(body, "peminjam_id", "Peminjam", 20),
            "tanggal_pinjam": text_field(body, "tanggal_pinjam", "Tanggal pinjam", 10),
            "tanggal_kembali_rencana": text_field(body, "tanggal_kembali_rencana", "Rencana kembali", 10),
            "status": text_field(body, "status", "Status", 20),
        }
        if record["alat_id"] not in data["alat"]:
            raise APIError("Alat yang dipilih tidak ditemukan.")
        if record["peminjam_id"] not in data["peminjam"]:
            raise APIError("Peminjam yang dipilih tidak ditemukan.")
        if record["status"] not in ("Dipinjam", "Dikembalikan"):
            raise APIError("Status harus Dipinjam atau Dikembalikan.")
        for field in ("tanggal_pinjam", "tanggal_kembali_rencana"):
            try:
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", record[field]):
                    raise ValueError
                date.fromisoformat(record[field])
            except ValueError:
                raise APIError("Tanggal harus valid dengan format YYYY-MM-DD.") from None
        if record["tanggal_kembali_rencana"] < record["tanggal_pinjam"]:
            raise APIError("Rencana kembali tidak boleh sebelum tanggal pinjam.")
        today = app.config.get("LAB_TODAY") or datetime.now(lab_time_zone).date()
        if date.fromisoformat(record["tanggal_pinjam"]) > today:
            raise APIError(f"Tanggal pinjam tidak boleh melewati hari ini ({lab_time_zone.key}).")
        if record["status"] == "Dipinjam":
            tool = data["alat"][record["alat_id"]]
            if tool["kondisi"] != "Baik":
                raise APIError("Alat dalam perawatan tidak dapat dipinjam.", 409)
            if active_loan(record["alat_id"], exclude_id=record_id):
                raise APIError("Alat sedang dipinjam. Pilih alat lain atau catat pengembalian lebih dahulu.", 409)
        return record

    @app.errorhandler(APIError)
    def api_error(error):
        return jsonify(error=error.message), error.status

    @app.errorhandler(HTTPException)
    def http_error(error):
        if request.path.startswith("/api/"):
            return jsonify(error="Permintaan tidak dapat diproses: " + error.name), error.code
        return error

    @app.before_request
    def check_origin():
        if request.path.startswith("/api/") and request.method in ("POST", "PUT", "DELETE"):
            origin = request.headers.get("Origin")
            if origin and origin.lower() != request.host_url.rstrip("/").lower():
                raise APIError("Permintaan dari situs lain tidak diizinkan.", 403)

    @app.before_request
    def check_session():
        if app.config["AUTH_REQUIRED"] and request.endpoint in {"dashboard", "collection", "resource"}:
            if "petugas" not in session:
                raise APIError("Sesi berakhir. Silakan masuk kembali.", 401)

    @app.before_request
    def limit_auth_attempts():
        if request.method != "POST" or request.endpoint not in {"create_account", "start_session"}:
            return
        now = monotonic()
        key = (request.endpoint, request.remote_addr)
        with lock:
            expired = [client for client, (until, _) in auth_attempts.items() if until <= now]
            for client in expired:
                del auth_attempts[client]
            until, attempts = auth_attempts.get(key, (now + 60, 0))
            if attempts < 10:
                auth_attempts[key] = until, attempts + 1
                return
        message = "Terlalu banyak percobaan. Tunggu sebelum mencoba lagi."
        return jsonify(error=message), 429, {"Retry-After": str(ceil(until - now))}

    @app.after_request
    def headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self'; font-src 'self'; connect-src 'self'; object-src 'none'; "
            "base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
        )
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        if request.path.startswith("/api/") or request.endpoint in {"index", "profile", "login", "register"}:
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/")
    def index():
        if app.config["AUTH_REQUIRED"] and "petugas" not in session:
            return redirect(url_for("login"))
        return render_template(
            "index.html",
            signed_in="petugas" in session,
            is_profile=False,
            lab_time_zone=lab_time_zone.key,
        )

    @app.get("/profil.html")
    def profile():
        if app.config["AUTH_REQUIRED"] and "petugas" not in session:
            return redirect(url_for("login"))
        return render_template("profil.html", is_profile=True)

    @app.route("/login", methods=["GET"])
    def login():
        if "petugas" in session:
            return redirect(url_for("index"))
        return render_template("auth.html", register=False)

    @app.route("/register", methods=["GET"])
    def register():
        if "petugas" in session:
            return redirect(url_for("index"))
        return render_template("auth.html", register=True)

    def credentials():
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            raise APIError("Kirim data sebagai objek JSON.")
        email = text_field(body, "email", "Email", 120).lower()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
            raise APIError("Format email tidak valid.")
        password = body.get("password")
        if not isinstance(password, str) or not 8 <= len(password) <= 128:
            raise APIError("Kata sandi harus berisi 8–128 karakter.")
        return body, email, password

    @app.post("/api/auth/register")
    def create_account():
        invite = app.config["INVITE_CODE"]
        if not invite:
            raise APIError("Pendaftaran belum dibuka. Hubungi pengelola laboratorium.", 403)
        body, email, password = credentials()
        name = text_field(body, "name", "Nama lengkap")
        code = text_field(body, "invite", "Kode undangan", 128)
        if not compare_digest(code.encode(), invite.encode()):
            raise APIError("Kode undangan tidak valid.", 403)
        if body.get("confirmation") != password:
            raise APIError("Konfirmasi kata sandi tidak sama.")
        password_hash = generate_password_hash(password)
        with lock:
            if email in accounts:
                raise APIError("Email petugas sudah terdaftar.", 409)
            accounts[email] = {"name": name, "password_hash": password_hash}
        return jsonify(message="Akun berhasil dibuat. Silakan masuk."), 201

    @app.post("/api/auth/login")
    def start_session():
        _, email, password = credentials()
        with lock:
            account = accounts.get(email)
        if account is None or not check_password_hash(account["password_hash"], password):
            raise APIError("Email atau kata sandi tidak sesuai.", 401)
        session.clear()
        session["petugas"] = email
        return jsonify(message="Berhasil masuk.")

    @app.post("/api/auth/logout")
    def end_session():
        session.clear()
        return jsonify(message="Berhasil keluar.")

    @app.get("/api/health")
    def health():
        return jsonify(status="ok", storage="in-memory DICT", database=False)

    @app.get("/api/dashboard")
    def dashboard():
        with lock:
            return jsonify(data={
                "total_alat": len(data["alat"]),
                "alat_tersedia": sum(tool_status(a) == "Tersedia" for a in data["alat"].values()),
                "peminjaman_aktif": sum(p["status"] == "Dipinjam" for p in data["peminjaman"].values()),
                "total_peminjam": len(data["peminjam"]),
                "terbaru": [serialize("peminjaman", p) for p in
                            sorted(data["peminjaman"].values(), key=lambda p: (p["tanggal_pinjam"], p["id"]), reverse=True)[:5]],
            })

    @app.route("/api/<entity>", methods=["GET", "POST"])
    def collection(entity):
        if entity not in data:
            raise APIError("Entitas tidak ditemukan.", 404)
        with lock:
            if request.method in ("GET", "HEAD"):
                return jsonify(data=[serialize(entity, r) for r in data[entity].values()])
            record = validate(entity, request.get_json(silent=True))
            counters[entity] += 1
            record_id = f"{prefixes[entity]}{counters[entity]:03d}"
            record = {"id": record_id, **record}
            data[entity][record_id] = record
            return jsonify(data=serialize(entity, record), message="Data berhasil ditambahkan."), 201

    @app.route("/api/<entity>/<record_id>", methods=["GET", "PUT", "DELETE"])
    def resource(entity, record_id):
        if entity not in data:
            raise APIError("Entitas tidak ditemukan.", 404)
        with lock:
            record = require_record(entity, record_id)
            if request.method in ("GET", "HEAD"):
                return jsonify(data=serialize(entity, record))
            if request.method == "PUT":
                updated = {"id": record_id, **validate(entity, request.get_json(silent=True), record_id)}
                data[entity][record_id] = updated
                return jsonify(data=serialize(entity, updated), message="Perubahan berhasil disimpan.")
            if request.method != "DELETE":
                raise APIError("Metode tidak diizinkan.", 405)
            if entity == "peminjaman" and record["status"] == "Dipinjam":
                raise APIError("Catat pengembalian sebelum transaksi aktif dihapus.", 409)
            if entity in ("alat", "peminjam"):
                foreign_key = "alat_id" if entity == "alat" else "peminjam_id"
                if any(p[foreign_key] == record_id for p in data["peminjaman"].values()):
                    raise APIError("Data masih digunakan oleh transaksi. Hapus transaksi terkait terlebih dahulu.", 409)
            del data[entity][record_id]
            return jsonify(message="Data berhasil dihapus.")

    return app


app = create_app()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Jalankan PinjamLab untuk demonstrasi lokal.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=int(os.environ.get("PORT", "8000")), type=int)
    args = parser.parse_args()
    app.run(host=args.host, port=args.port, debug=False)
