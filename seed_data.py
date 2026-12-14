DATA_AWAL = {
    "alat": {
        "A001": {"id": "A001", "nama": "Multimeter Digital", "kategori": "Elektronika", "kondisi": "Baik"},
        "A002": {"id": "A002", "nama": "Arduino Uno", "kategori": "Mikrokontroler", "kondisi": "Baik"},
        "A003": {"id": "A003", "nama": "Osiloskop Digital", "kategori": "Elektronika", "kondisi": "Baik"},
        "A004": {"id": "A004", "nama": "Solder Listrik", "kategori": "Perkakas", "kondisi": "Perawatan"},
    },
    "peminjam": {
        "M001": {"id": "M001", "nama": "Alya Putri", "nim": "900000000001", "email": "alya@example.test"},
        "M002": {"id": "M002", "nama": "Bima Pratama", "nim": "900000000002", "email": "bima@example.test"},
        "M003": {"id": "M003", "nama": "Citra Ayu", "nim": "900000000003", "email": "citra@example.test"},
    },
    "peminjaman": {
        "P001": {"id": "P001", "alat_id": "A001", "peminjam_id": "M001", "tanggal_pinjam": "2026-11-16", "tanggal_kembali_rencana": "2026-11-20", "status": "Dipinjam"},
        "P002": {"id": "P002", "alat_id": "A003", "peminjam_id": "M002", "tanggal_pinjam": "2026-11-10", "tanggal_kembali_rencana": "2026-11-14", "status": "Dikembalikan"},
    },
}
