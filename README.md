# Document Scanner

## Unduh aplikasi

[Windows EXE dan Linux AppImage](https://github.com/mlqmn/document-scanner/releases/latest) untuk x86-64. Pada Linux, beri izin eksekusi dengan `chmod +x document-scanner-x86_64.AppImage` sebelum menjalankan aplikasi.


Peningkatan kualitas dan keterbacaan citra dokumen hasil pemindaian berbasis kamera.

Program Python untuk mengubah foto dokumen menjadi citra halaman yang diratakan dan diperjelas. Masukannya satu foto halaman. Keluaran dapat berupa citra hitam-putih atau grayscale.

## Antarmuka desktop

```powershell
python -m pip install -e ".[gui]"
python -m dokumen_kamera gui
```

Pilih **Buka foto** untuk memindai halaman secara otomatis. Batas yang terdeteksi ditandai pada foto asli. Untuk mengoreksinya, pilih **Pilih empat sudut**, lalu klik sudut kiri atas, kanan atas, kanan bawah, dan kiri bawah pada foto. Gunakan **Urungkan sudut** jika perlu, lalu pilih **Pindai halaman**.

Menu pada panel hasil menampilkan citra setelah koreksi perspektif, normalisasi pencahayaan, atau hasil akhir. **Simpan PNG** mengekspor tahap yang sedang ditampilkan dalam resolusi penuh.

## Baris perintah

Jalankan perintah ini dari folder repo dengan Python 3.10 atau yang lebih baru. Sediakan foto dokumen Anda di `data/note.jpeg` atau sesuaikan path sumber.

```powershell
python -m pip install -e .
python -m dokumen_kamera data/note.jpeg hasil/note-otomatis.png --stages hasil/note-otomatis
```

Sisakan bingkai di sekitar halaman agar keempat sisinya terlihat. Opsi `--stages` menyimpan `01-perspektif.png` dan `02-normalisasi.png` untuk dibandingkan dengan foto asli serta hasil biner. Periksa keempat batas halaman hasil deteksi, terutama pada foto buku terbuka.

## Pemilihan halaman

Mode otomatis mencari batas halaman yang dominan. Untuk foto dengan tepi halaman yang samar, masukkan empat sudut dalam urutan kiri atas, kanan atas, kanan bawah, kiri bawah. Koordinat `x,y` dihitung dalam piksel dari kiri atas foto setelah orientasi EXIF diterapkan. Sesuaikan angka pada contoh dengan foto Anda.

```powershell
python -m dokumen_kamera data/note.jpeg hasil/note-manual.png --corners 173,356 946,373 968,1567 106,1565 --stages hasil/note-manual
```

Gunakan `--full-frame` untuk dokumen yang sudah rata atau sudah dipotong. Pilih `--mode gray` bila hasil perlu mempertahankan gradasi, misalnya pada foto atau ilustrasi di halaman.

```powershell
python -m dokumen_kamera data/halaman.jpg hasil/grayscale.png --full-frame --mode gray
python -m dokumen_kamera --help
```

## Metode

1. Cari kontur segi empat dari tepi dan daerah terang, lalu petakan sudut halaman ke persegi panjang dengan transformasi perspektif. [Dokumentasi transformasi geometris OpenCV](https://docs.opencv.org/4.x/da/d54/group__imgproc__transform.html)
2. Perkirakan pencahayaan latar dari citra grayscale menggunakan *closing* dan penghalusan Gaussian. Bagi intensitas citra dengan estimasi latar untuk mengurangi bayangan.
3. Terapkan ambang Gaussian adaptif untuk memperoleh teks gelap di atas latar putih. Sesuaikan jendela ganjil melalui `--block-size` dan konstanta pengurang melalui `--offset` (nilai awal 10). Gunakan PNG agar nilai piksel hasil biner tersimpan persis. [Dokumentasi ambang adaptif OpenCV](https://docs.opencv.org/4.x/d7/d4d/tutorial_py_thresholding.html)

Untuk evaluasi, gunakan foto uji dengan variasi sudut kamera, tingkat bayangan, dan jenis huruf. Periksa apakah tepi halaman lengkap, garis teks lurus, dan guratan huruf tipis tetap terbaca pada hasil normalisasi dan biner.
