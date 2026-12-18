# IELTS Studio Tutor — Mulai di sini

Ini satu aplikasi offline yang menggabungkan dua panel Reading, Matching Headings, koreksi lokal Writing, dan autosave ke SQLite. Tidak perlu akun, paket Python tambahan, atau koneksi internet untuk berlatih.

## Mulai di Windows

1. Ekstrak semua berkas ke folder baru. Dengan **Python 3.11+** terpasang, jalankan `run.bat`. Biarkan konsol terbuka. Jika browser tidak terbuka, buka alamat numerik `http://127.0.0.1:…` yang tercetak.
2. Di **Coach**, ikuti satu tugas yang dipilih berdasarkan riwayat yang sudah dikonfirmasi, fase, dan waktu yang tersedia. **Pengaturan → Target waktu harian** mengubah batas waktu pilihan tugas (bukan timer paksa). Untuk memilih jenis latihan sendiri, ubah **Fokus Coach**.
3. Saat mengerjakan, edit jawaban dan catat waktu. Tunggu **Draf tersimpan di database lokal** sebelum tutup tab. Autosave terjadi saat jeda mengetik; ketikan yang belum sempat dikirim/diakui bisa hilang jika proses berhenti mendadak.
4. **Kirim untuk ditinjau** menyimpan jawaban asli sebelum memeriksa. Tinjau satu koreksi atau bukti. **Konfirmasi lokal** menutup sesi hari itu dan menampilkan rencana berikutnya. Jika melewatkan hari, Coach hanya memilih satu tugas berikutnya, bukan menumpuk tugas yang terlewat. Bank ini terbatas; jika prompt baru habis, aplikasi meminta tinjau ulang, bukan mengklaim penguasaan. Tanggal ujian yang dikonfigurasi: **10 Januari 2027**.
5. Jika evaluasi tertunda, jawaban asli masih tersimpan; buka kembali dan gunakan **Coba evaluasi lagi** bila tersedia. Hentikan aplikasi dengan **Ctrl+C** di konsol.

## Cara belajar di dalam aplikasi

- **Reading:** bacaan di kiri, pertanyaan di kanan. Di HP, gunakan **Bacaan / Soal**. Gunakan nomor soal, tanda untuk ditinjau, dan lembar jawaban sebelum submit. Setelah submit, **Lihat bukti** menyorot kutipan persis. Untuk *Not Given*, tautan menunjukkan konteks. Matching Headings membahas pilihanmu lalu menawarkan bacaan lain; hasil tidak dikonversi menjadi band.
- **Writing:** QW1 menunjukkan koreksi subjek–verba yang bisa diverifikasi tanpa menimpa jawaban asli. Task 1/2 menampilkan hitungan, petunjuk struktur, dan pengecekan klaim angka yang didukung sumber Task 1. Belum ada penilaian kualitas esai penuh, revisi AI, atau band. Listening dan Speaking tidak dinilai di paket ini.
- **AI:** live AI **tidak aktif**. Simulasi kegagalan/kuota dalam demo adalah respons buatan, bukan panggilan model atau jaminan biaya. Tidak ada jawaban dikirim ke luar aplikasi. Persetujuan terpisah, transport yang berfungsi di PC, bukti penggunaan kuota/biaya, dan aturan privasi diperlukan sebelum mengaktifkan model.

## Data dan kembali ke versi lama

Paket menggunakan folder baru `%LOCALAPPDATA%\IELTS Studio Tutor` (`studio.sqlite3` untuk latihan; `demo.sqlite3` untuk simulasi). Jangan arahkan ke folder Foundation atau paket lama. Paket menolak database dengan skema lama; tidak melakukan migrasi saat diluncurkan. Jika ingin kembali, hentikan Tutor dan buka launcher lama dengan database asalnya. Jangan bertukar database. Gunakan `WINDOWS_SMOKE_TEST.md` untuk uji terpisah sebelum menjadikan Tutor versi harian.
