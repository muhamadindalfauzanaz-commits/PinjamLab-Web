# PinjamLab

Aplikasi web untuk mencatat alat laboratorium, peminjam, serta transaksi peminjaman dan pengembalian. Flask menyajikan halaman dan API, lalu JavaScript memanggil API tersebut untuk membaca dan memperbarui data.

## Menjalankan di Mac

Gunakan Python 3.10 atau lebih baru dan Node.js 22 atau lebih baru. Buka Terminal di folder yang berisi `app.py`, kemudian jalankan:

```bash
npm ci
npm run build
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp -n .env.example .env
open -e .env
```

Isi `PINJAMLAB_INVITE_CODE` di `.env` dengan kode uji pilihanmu, lalu simpan. Jalankan server dengan perintah berikut:

```bash
python app.py
```

Buka <http://127.0.0.1:8000>, pilih **Daftar**, lalu buat akun demo dengan kode undangan tadi. Gunakan **Control+C** di Terminal untuk menghentikan server. Data demo tersimpan di memori dan kembali ke keadaan awal setelah restart.

## Penerapan Tugas 13

| Prinsip | Frontend | Backend |
| --- | --- | --- |
| Codebase | HTML di `templates/` serta JavaScript dan CSS di `static/` dilacak dengan Git. | `app.py`, `seed_data.py`, dan pengujian ada di repositori yang sama. |
| Dependencies | `package.json` dan `package-lock.json` mengatur versi paket Gravity UI dari Iconify. `npm run build` membuat `static/icons.svg`. | `requirements.txt` mengunci versi pustaka Python. Pemasangan dilakukan di `.venv`. |
| Development Configuration | Formulir menerima zona waktu dari halaman untuk menentukan tanggal pinjam maksimum. | Flask membaca pengaturan dari `.env` atau environment sistem. |

## Pengaturan lokal

Salin `.env.example` sebagai titik awal. Git mengabaikan `.env`. Pengaturan yang sudah ada di environment sistem didahulukan.

| Variabel | Kegunaan |
| --- | --- |
| `PORT` | Port server lokal, bawaan `8000`. |
| `PINJAMLAB_TIME_ZONE` | Zona waktu untuk formulir dan validasi tanggal, bawaan `Asia/Jakarta`. |
| `PINJAMLAB_TRUSTED_HOSTS` | Daftar host yang diizinkan, dipisahkan dengan koma. |
| `PINJAMLAB_INVITE_CODE` | Kode pendaftaran petugas. Pendaftaran tertutup jika kosong. |
| `PINJAMLAB_SECRET_KEY` | Kunci sesi. Flask memakai kunci sementara jika kosong. |

## Pengujian

Jalankan perintah berikut setelah memasang dependensi:

```bash
npm run check
python -m unittest discover -s tests -v
```

Untuk uji manual, buat satu transaksi dengan alat yang tersedia. Cek statusnya menjadi **Dipinjam**, lalu ubah transaksi menjadi **Dikembalikan** dan pastikan alat kembali **Tersedia**.

Lisensi ikon Gravity UI dan font Inter berada di `static/licenses/`.
