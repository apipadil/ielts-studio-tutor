# IELTS Studio Tutor — Windows smoke test

Target: Windows 10/11, Python 3.11+, Edge atau Chrome. Gunakan folder ekstrak dan database demo terpisah. Jangan gunakan database atau jawaban pribadi. Jika folder demo sudah ada, ubah `-01` pada semua perintah terkait. Hentikan server dengan Ctrl+C di konsol antara perintah.

## 1. Tutor, autosave, koreksi dan konfirmasi [Windows-sensitive]

```bat
run.bat --demo --port 0 --data-dir "%TEMP%\IELTS-Tutor-01"
```

Di **Pengaturan**, pilih **Tutor · Pilihkan satu tugas**, simpan, lalu buka **Coach → Mulai QW1**. Ketik tiga baris ini dan isi waktu `93` detik:

```
One employee work from home.
Many employees work remotely.
Working from home saves time.
```

Tunggu **Draf tersimpan di database lokal** tanpa klik simpan; hentikan server, jalankan perintah yang sama, dan cek teks/waktu. Kirim lalu konfirmasi; Riwayat harus membuka jawaban asli serta versi dengan `works` dan menampilkan **Latihan hari ini selesai**. Rencana sesi berikutnya: **RD-01**. Buka Coach dan cek tidak ada tombol mulai tugas kedua hari itu.

## 2. Sesi berikutnya dan Reading [Windows-sensitive]

```bat
run.bat --demo --demo-day 2026-12-06 --port 0 --data-dir "%TEMP%\IELTS-Tutor-01"
```

Di Coach pilih **Mulai RD-01**. Cek bacaan kiri, soal kanan; klik nomor soal untuk lompat. Pilih satu opsi dan isi waktu, tunggu autosave, muat ulang, cek isian. Kirim, lalu klik **Lihat bukti** pada soal yang diisi dan pastikan kutipannya disorot di bacaan. Uji panel sempit dengan memperkecil browser. Setelah konfirmasi, hasil harus bisa dibuka kembali dari Riwayat. Untuk mengecek Matching Headings, pilih **Reading · Matching Headings** di pengaturan terpisah dan konfirmasi MH-01; Coach menawarkan MH-02, bukan mengulang MH-01.

## 3. Evaluasi macet/tertunda [Windows-sensitive]

```bat
run.bat --demo --demo-stall-evaluation --port 0 --data-dir "%TEMP%\IELTS-Tutor-Fail-01"
```

Kirim QW1 dengan contoh di atas. Harus terlihat jawaban sudah tersimpan, lalu pesan waktu evaluasi habis, tanpa hasil atau nilai palsu. Hentikan lalu jalankan perintah yang sama **tanpa** `--demo-stall-evaluation`. Klik **Coba evaluasi lagi**; cek jawaban asli dan durasi masih sama. Tidak diperlukan WSL, akun AI, konfigurasi Hermes, atau koneksi ke layanan lain.

## 4. Batas kalender [Bukan Windows-sensitive]

`--demo --demo-day 2027-01-09` hanya menawarkan latihan singkat di mode Tutor. `--demo --demo-day 2027-01-10` tidak menawarkan latihan baru. Gunakan direktori demo berbeda bila perlu. Laporkan nomor langkah dan pesan persis jika gagal.
