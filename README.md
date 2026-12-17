<div align="center">

<img src="frontend/static/logo-barbershop.png" alt="Logo BarberShop" width="140">

# Ruang Pangkas

**Sistem Booking Pangkas Rambut Cerdas**

Pilih layanan dan atur jadwal melalui satu aplikasi. Kapster ditugaskan otomatis sesuai ketersediaan.

[Buka Aplikasi](https://sistem-booking-pangkas-rambut-cerda.vercel.app/) · [Mulai Lokal](#menjalankan-secara-lokal) · [Deployment](docs/DEPLOYMENT.md)

**Python 3.12 · Flask · React · SQLite / Turso · Vercel**

</div>

---

Ruang Pangkas membantu pelanggan membuat dan mengelola booking, serta membantu admin mencatat kunjungan dan operasional barbershop. Booking online dan walk-in menggunakan kalender yang sama, dengan pemeriksaan bentrok jadwal per kapster.

## Pratinjau aplikasi

[![Pratinjau halaman utama pada desktop](docs/images/homepage-desktop.png)](https://sistem-booking-pangkas-rambut-cerda.vercel.app/)

<details>
<summary>Lihat pratinjau pada ponsel</summary>

<p align="center">
<img src="docs/images/homepage-mobile.png" width="320" alt="Pratinjau halaman utama pada ponsel">
</p>

</details>

## Navigasi

- [Fitur utama](#fitur-utama)
- [Teknologi](#teknologi)
- [Menjalankan secara lokal](#menjalankan-secara-lokal)
- [Konfigurasi](#konfigurasi)
- [Login Google](#login-google)
- [Aturan booking dan operasional](#aturan-booking-dan-operasional)
- [Struktur proyek](#struktur-proyek)
- [Pengembangan dan pengujian](#pengembangan-dan-pengujian)
- [Dokumentasi lanjutan](#dokumentasi-lanjutan)

## Fitur utama

| Untuk pelanggan | Untuk admin |
| --- | --- |
| Masuk dengan Google atau email dan password | Kalender booking online dan walk-in |
| Pendaftaran dan verifikasi email | Pencatatan hadir, dilayani, selesai, dan no-show |
| Pilihan layanan, harga, dan slot tersedia | Pencatatan pembayaran di tempat |
| Perubahan jadwal dan pembatalan | Pengaturan layanan, kapster, jam kerja, dan blokir waktu |
| Dasbor, profil, dan riwayat booking | Informasi promo dan analisis kunjungan |
| Email operasional dan pengingat opsional | Inbox notifikasi, email, dan Web Push |

Beranda juga menyediakan galeri referensi model rambut dan hero animasi berbasis React. Aplikasi membatasi maksimal satu akun admin; penggantian akun dilakukan melalui alat terminal dengan kode khusus.

Dasbor pelanggan memiliki galeri model rambut sendiri dengan panel squeeze, kontrol sebelumnya/berikutnya, serta dialog detail foto. Tautan inspirasi tetap berada di dasbor; lanjut booking menuju formulir pada halaman yang sama. Di HP, panel dapat digeser. Galeri memakai aset foto lokal dan JavaScript ringan, tanpa runtime React tambahan. Model rambut hanya menjadi referensi konsultasi dan belum disimpan sebagai pilihan booking.

### Analisis berbasis data

- **Perkiraan kedatangan:** rata-rata historis pada hari sejenis, setelah minimal 14 hari pencatatan penuh.
- **Saran jam promo:** peringkat jam dengan kedatangan historis lebih sedikit yang masih memiliki slot tersedia.
- **Risiko no-show:** frekuensi historis pelanggan dengan smoothing terhadap frekuensi keseluruhan, setelah ambang data minimum terpenuhi.

Ketiganya merupakan **baseline statistik**, belum model machine learning terlatih. Skor tidak digunakan untuk menolak atau membatalkan booking secara otomatis. Penjelasan ambang data dan keterbatasan tersedia di [panduan fitur](docs/FEATURES.md#tiga-fitur-sains-data-baseline-bukan-model-terlatih).

## Teknologi

| Bagian | Teknologi |
| --- | --- |
| Backend | Python 3.12, Flask |
| Tampilan utama | Jinja/HTML, CSS, JavaScript |
| Hero animasi | React, TypeScript, Vite, Tailwind CSS |
| Database lokal | SQLite |
| Database online | Turso / libSQL |
| Autentikasi Google | OAuth 2.0 |
| Email dan notifikasi | SMTP, Web Push, service worker |
| Deployment | Vercel |

## Menjalankan secara lokal

### 1. Siapkan kebutuhan

Pasang **Python 3.12** serta **Node.js dan npm** yang kompatibel dengan dependensi pada `package.json`. Buka terminal PowerShell di folder utama proyek.

### 2. Pasang dependensi dan build tampilan

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
npm ci
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.venv\Scripts\python.exe -m scripts.build
```

Jika `py` tidak tersedia, gunakan `python -m venv .venv` setelah memastikan `python --version` menunjukkan versi 3.12. Jika `.venv` sudah ada, periksa versinya dengan `.venv\Scripts\python.exe --version`.

### 3. Jalankan aplikasi

```powershell
.venv\Scripts\python.exe -m backend
```

Buka **http://127.0.0.1:5000/**. Setelah dependensi dan aset siap, aplikasi juga dapat dijalankan melalui `JALANKAN.bat`. Hentikan server dengan **Ctrl+C**.

Tanpa konfigurasi Turso, aplikasi menyimpan data di SQLite lokal pada `instance/`. Tidak perlu MySQL atau XAMPP. Untuk pengembangan lokal yang terpisah dari data online, biarkan `TURSO_DATABASE_URL` kosong.

### Halaman aplikasi

| Halaman | URL lokal |
| --- | --- |
| Beranda | http://127.0.0.1:5000/ |
| Masuk pelanggan | http://127.0.0.1:5000/masuk |
| Daftar pelanggan | http://127.0.0.1:5000/daftar |
| Dasbor pelanggan | http://127.0.0.1:5000/dasbor |
| Masuk admin | http://127.0.0.1:5000/login |
| Dasbor admin | http://127.0.0.1:5000/admin |
| Pembuatan admin pertama | http://127.0.0.1:5000/setup |

`/setup` hanya menerima akses lokal dan hanya dapat membuat admin pertama. Setelah akun dibuat, masuk melalui `/login`, lalu sesuaikan layanan, harga, kapster, dan jam kerja contoh sebelum digunakan.

## Konfigurasi

### Mode demo website

Aktifkan `DEMO_MODE=1` di Environment Variables Vercel, lalu redeploy. Alternatifnya, pengelola database dapat menyimpan `settings.demo_mode=1`; nilai `DEMO_MODE` dari environment atau `.env` memiliki prioritas. Mode dibaca saat aplikasi mulai, sehingga perubahan memerlukan restart/redeploy.

- Pengunjung memilih **Coba akun demo** tanpa memasukkan email atau password. Setiap sesi mendapat identitas sintetis sendiri, bukan akun publik bersama.
- Booking tersimpan di database yang sedang dikonfigurasi dan menggunakan kalender bersama; maksimal 10 booking per akun demo. Keluar akan mengakhiri akses ke akun demo tersebut. Data tidak dihapus otomatis.
- Banner menandai booking sebagai percobaan. Profil demo tidak dapat diubah dan login Google/pendaftaran pribadi dinonaktifkan selama demo.
- Email dan Web Push tidak dikirim selama mode demo. Booking akun demo juga tidak membuat antrean pengiriman eksternal yang akan terkirim saat demo dimatikan.
- Akun dan akses admin tetap memakai login admin yang ada. Jangan membagikan password admin sebagai kredensial demo.

Untuk mengembalikan login pribadi, set `DEMO_MODE=0` lalu redeploy. Akun demo tidak dapat masuk pada mode biasa. Gunakan database produksi terpisah saat mulai menerima booking sungguhan.

`DEMO_MODE` berbeda dari `MAIL_MODE=demo`: `MAIL_MODE` hanya menyimulasikan email, tanpa mengubah cara login atau mematikan push.

Gunakan [.env.example](.env.example) sebagai acuan. Simpan konfigurasi lokal di `.env`; untuk Vercel, gunakan **Environment Variables** pada lingkungan yang sesuai dan lakukan **Redeploy** setelah mengubah nilainya.

| Kebutuhan | Variabel | Keterangan |
| --- | --- | --- |
| Sesi aplikasi | `SECRET_KEY` | Kunci tetap di Vercel; lokal dapat membuat kunci privat otomatis |
| Database online | `TURSO_DATABASE_URL`, `TURSO_AUTH_TOKEN` | Wajib untuk Vercel |
| Alamat aplikasi | `PUBLIC_BASE_URL` | Alamat utama website, termasuk protokol |
| Login Google | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` | Opsional; tombol Google disembunyikan jika kredensial belum diisi |
| Email | `MAIL_MODE`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `MAIL_FROM` | `demo` untuk simulasi; `smtp` untuk kiriman nyata |
| Penggantian admin | `ADMIN_CHANGE_CODE` | Kode pribadi minimal 32 karakter |
| Scheduler online | `CRON_SECRET` | Autentikasi pemanggilan pengingat terjadwal |

**Jangan unggah `.env`, token, password SMTP, kunci privat, atau database pelanggan ke repository.** Untuk Gmail, gunakan sandi aplikasi pada `SMTP_PASSWORD`.

## Login Google

Alamat callback adalah **alamat utama website + `/auth/google/callback`**. Daftarkan alamat lengkap tersebut pada **Authorized redirect URIs** di OAuth Client Google yang sesuai dengan `GOOGLE_CLIENT_ID` aplikasi.

Contoh lokal:

```dotenv
PUBLIC_BASE_URL=http://127.0.0.1:5000
GOOGLE_REDIRECT_URI=http://127.0.0.1:5000/auth/google/callback
```

Contoh untuk alamat Vercel proyek ini:

```dotenv
PUBLIC_BASE_URL=https://sistem-booking-pangkas-rambut-cerda.vercel.app
GOOGLE_REDIRECT_URI=https://sistem-booking-pangkas-rambut-cerda.vercel.app/auth/google/callback
```

Jika memakai domain sendiri, ganti domain pada kedua nilai tersebut dan daftarkan callback domain itu di Google. Gunakan domain yang sama untuk memulai dan menyelesaikan login agar sesi tetap tersedia.

### Mengatasi `Error 400: redirect_uri_mismatch`

1. Buka **detail error** Google dan periksa nilai `redirect_uri` yang dikirim aplikasi.
2. Samakan nilainya dengan **Authorized redirect URIs** pada OAuth Client Google yang dipakai.
3. Periksa `GOOGLE_REDIRECT_URI` di konfigurasi aplikasi. Protokol, domain, port, path, dan garis miring akhir harus cocok persis; `localhost` berbeda dari `127.0.0.1`.
4. Simpan perubahan. Jika mengubah variabel di Vercel, lakukan **Redeploy**, lalu mulai login kembali dari website.

Tambahkan callback pada **Authorized redirect URIs**, bukan hanya pada **Authorized JavaScript origins**. Lihat [aturan resmi Google OAuth](https://developers.google.com/identity/protocols/oauth2/web-server).

## Aturan booking dan operasional

| Aturan | Perilaku |
| --- | --- |
| Zona waktu | WIB (UTC+7) |
| Slot mulai | Setiap 15 menit; durasi mengikuti layanan |
| Batas pemesanan | Maksimal 60 hari ke depan |
| Bentrok jadwal | Diperiksa sepanjang interval layanan pada kapster yang sama |
| Perubahan oleh pelanggan | Minimal 60 menit sebelum jadwal; admin dapat membantu setelah tenggat |
| Harga dan durasi | Disalin saat booking dibuat agar transaksi lama tidak berubah saat tarif diperbarui |
| Pembayaran | Dicatat manual; belum terhubung ke payment gateway |
| Cakupan | Satu lokasi barbershop |

Email konfirmasi, perubahan jadwal, dan pembatalan booking online tetap dibuat meskipun pengingat tidak dipilih. Pengingat dua jam sebelum jadwal merupakan pilihan terpisah. Kegagalan pengiriman email tidak menghapus booking; periksa status di **Admin → Pesan Email**.

Worker pengingat lokal berjalan selama `python -m backend` aktif. Di Vercel, pengingat terjadwal membutuhkan scheduler eksternal yang mengakses `/api/cron/messages` dengan autentikasi `CRON_SECRET`. Detail tersedia pada [panduan deployment](docs/DEPLOYMENT.md).

## Struktur proyek

```text
backend/
├── web.py              Factory Flask, autentikasi, dan route
├── booking.py          Validasi slot dan siklus booking
├── database.py         Skema serta adapter SQLite / Turso
├── messaging.py        Verifikasi email dan antrean SMTP
├── notifications.py    Inbox admin/pelanggan dan Web Push
├── analytics.py        Baseline analisis kunjungan
├── paths.py            Lokasi folder proyek
├── __main__.py         Peluncur lokal
└── wsgi.py             Entry point Vercel
frontend/
├── templates/          Template HTML/Jinja
├── static/             CSS, JavaScript, logo, dan foto model rambut
├── hero/               Sumber React, CSS, dan foto hero
└── loading/            Entry React untuk indikator proses formulir
components/ui/          Komponen React: hero, tombol, dan LoaderGrid
lib/                    Utilitas TypeScript
scripts/                Build aset dan alat administrasi
tests/                  Pengujian aplikasi dan adapter database
docs/                   Panduan, catatan pemeriksaan, dan screenshot
public/static/          Aset hasil build untuk Vercel
instance/               Database dan kunci lokal privat
work/                   File privat dan hasil sementara
```

`instance/`, `work/`, dan aset hasil build dikecualikan dari Git. Lokasi folder aplikasi ditentukan melalui `backend/paths.py`.

## Pengembangan dan pengujian

### Build aset

Ubah sumber tampilan di `frontend/` atau `components/`, lalu jalankan:

```powershell
.venv\Scripts\python.exe -m scripts.build
```

Perintah ini memeriksa TypeScript, membangun hero melalui Vite, lalu menyalin aset yang diizinkan ke `public/static/`. Edit aset sumber, bukan salinan hasil build.

Hero React digunakan pada beranda `/` dan halaman `/hero` melalui `components/ui/hero-3.tsx`. Tailwind tanpa preflight dibatasi ke `#hero-root`. Sumber foto tercatat di `frontend/hero/images/sources.json` dan `frontend/static/hairstyles/sources.json`.

### Komponen LoaderGrid

Struktur shadcn sudah dikonfigurasi lewat `components.json`, dengan komponen pada `components/ui/` dan alias `@/components/ui`. Proyek memakai TypeScript dan Tailwind CSS **3**, sehingga tidak memerlukan pemasangan ulang shadcn, Tailwind 4, atau `tw-animate-css` untuk loader ini.

- Komponen: `components/ui/loader-grid.tsx`; contoh pemakaian: `components/ui/demo.tsx`.
- Animasi dan gaya komponen: `components/ui/loader-grid.css`. Gaya Tailwind utama tetap berada di `frontend/hero/hero.css`; gaya halaman Flask di `frontend/static/style.css`.
- Entry `frontend/loading/main.tsx` menghasilkan `hero/loader.js` dan `hero/loader.css`. Komponen React tersedia untuk dipakai ulang. Layar proses Flask memakai markup dan CSS animasi yang sama secara langsung, tanpa menunggu unduhan runtime React atau menunda navigasi.
- `frontend/static/loading.js` menampilkan layar tunggu untuk navigasi internal, masuk, keluar, Google, serta pengiriman formulir POST/GET yang valid. Tidak ada jeda buatan sebelum navigasi. Tombol Kembali memulihkan halaman tanpa layar tunggu. Pengambilan slot dan aksi notifikasi memakai LoaderGrid kecil di area terkait; pembaruan otomatis di latar tidak menutupi halaman.
- Loader tidak memerlukan props, state, provider, ikon, atau gambar tambahan. Ukurannya mengikuti `em`, mendukung pengurangan gerakan, dan didampingi teks status yang dapat dibaca pembaca layar.

```tsx
import LoaderGrid from "@/components/ui/loader-grid";

export default function LoadingExample() {
  return <LoaderGrid />;
}
```

### Pemeriksaan kode

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -v
npm run typecheck
```

Tes backend memakai database sementara dan tidak mengirim email sungguhan. Jika muncul `No module named flask`, pasang dependensi menggunakan interpreter `.venv` yang sama dengan perintah pengujian.

### Pengelolaan admin

```powershell
.venv\Scripts\python.exe -m scripts.admin_account
```

Alat ini mengganti akun admin pada database yang dikonfigurasi dan membatalkan sesi lama. Pastikan target database SQLite atau Turso sudah benar. Lihat [panduan penggantian admin](docs/FEATURES.md#satu-akun-admin-dan-penggantian-akun).

## Dokumentasi lanjutan

| Panduan | Isi |
| --- | --- |
| [Fitur dan operasional](docs/FEATURES.md) | Akun pelanggan, booking, email, notifikasi, analisis, dan admin |
| [Deployment](docs/DEPLOYMENT.md) | Vercel, Turso, konfigurasi produksi, dan scheduler |
| [Catatan pemeriksaan proyek](docs/PROJECT_REVIEW.md) | Hasil pemeriksaan terdahulu dan prioritas pengembangan |

Untuk penggunaan rutin, siapkan backup dan uji pemulihan database. Jika database lokal berada di folder OneDrive, gunakan satu komputer pada satu waktu; hindari membuka file SQLite yang sama melalui sinkronisasi di beberapa mesin.

## Booking otomatis, QR, dan laporan Excel

- Form booking pelanggan dan walk-in tidak meminta pilihan kapster. Sistem memilih kapster aktif yang tersedia, mendahulukan jumlah jadwal lebih sedikit pada tanggal yang sama. Pemeriksaan bentrok dan penugasan dilakukan dalam transaksi yang sama. Penugasan tetap terlihat pada detail booking; perubahan jadwal mempertahankan penugasan tersebut.
- **Admin → Laporan & QR** menyediakan QR barbershop untuk membuka `/book` dan ekspor Excel berdasarkan rentang tanggal jadwal (WIB, kedua tanggal termasuk, maksimal 366 hari).
- Bukti booking menampilkan QR pribadi. Admin memindainya melalui kamera HP, masuk bila diperlukan, kemudian kembali ke detail booking. Pemindaian tidak otomatis menandai hadir; admin tetap mengonfirmasi tindakan.
- QR dibuat oleh server aplikasi, tanpa layanan QR eksternal. Tujuan tautan mengikuti `PUBLIC_BASE_URL`; pastikan nilainya sesuai alamat website. QR pribadi memiliki akses yang sama dengan tautan booking dan tidak boleh dipublikasikan.
- Excel berisi tab **Ringkasan** dan **Detail booking**: status kunjungan, layanan, kapster bertugas, harga yang tersimpan, serta pembayaran tercatat. Total pembayaran hanya menjumlahkan layanan selesai dalam periode jadwal, bukan laporan arus kas berdasarkan tanggal pembayaran. Teks pelanggan diekspor sebagai teks, bukan formula. Berkas hanya dapat diunduh admin, dibuat di memori, dan tidak disimpan di direktori publik.

### QR pembayaran demo

Menu **Admin → Pembayaran demo** menyediakan QR simulasi, berlabel **DEMO — tidak untuk pembayaran nyata**. QR membuka halaman `/pembayaran-demo` yang menjelaskan bahwa tidak ada transaksi. QR ini bukan QRIS aktif, tidak terhubung ke bank/dompet digital, dan tidak mengubah nominal atau status booking. Pencatatan pembayaran tetap melalui tindakan admin pada detail booking setelah pembayaran sungguhan diverifikasi. Label simulasi tetap tampil meskipun `DEMO_MODE` dimatikan.
