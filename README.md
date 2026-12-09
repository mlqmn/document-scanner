# Peningkatan Kualitas dan Keterbacaan Citra Dokumen Hasil Pemindaian Berbasis Kamera

Program Python untuk mengubah foto dokumen menjadi citra halaman yang diratakan dan diperjelas. Masukannya satu foto halaman. Keluaran dapat berupa citra hitam-putih atau grayscale.

## Menjalankan program

Jalankan perintah ini dari folder repo dengan Python 3.10 atau yang lebih baru. Ganti `data/dokumen.jpg` dengan path foto Anda.

```powershell
python -m pip install -e .
python -m dokumen_kamera data/dokumen.jpg hasil/dokumen.png --stages hasil/tahapan
```

Sisakan bingkai di sekitar halaman agar keempat sisinya terlihat. Opsi `--stages` menyimpan `01-perspektif.png` dan `02-normalisasi.png` untuk dibandingkan dengan foto asli serta `hasil/dokumen.png`.

## Pemilihan halaman

Mode otomatis mencari batas halaman yang dominan. Untuk foto dengan tepi halaman yang samar, masukkan empat sudut dalam urutan kiri atas, kanan atas, kanan bawah, kiri bawah. Koordinat `x,y` dihitung dalam piksel dari kiri atas foto setelah orientasi EXIF diterapkan. Sesuaikan angka pada contoh dengan foto Anda.

```powershell
python -m dokumen_kamera data/dokumen.jpg hasil/manual.png --corners 122,85 981,110 950,1328 155,1300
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
