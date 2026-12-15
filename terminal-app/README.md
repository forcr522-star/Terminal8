# Terminal (website via Cloudflare)

Saat dijalankan, program otomatis: menyalakan server website (HTTP), **memuat semua menu & fitur beserta datanya lebih dulu dan menyimpannya di database**, membuka tunnel Cloudflare (tanpa akun/token), lalu mencetak **satu alamat Cloudflare** yang langsung membuka website. Tidak ada Telegram, tidak ada bot.

## Pembaruan Desember 2026 (ringkas)
Tidak ada API key baru yang wajib; semua sumber tambahan gratis & publik.
1. **DASHBOARD · LIVE NEWS TV & GPR Index.** Video selalu memenuhi layarnya di skala browser berapa pun (zoom 67–175%, 1100×600 s.d. 4K): tiap layar memakai *container query* dan video di-*cover* (rasio 16:9 dipertahankan, tidak ada pita hitam/terpotong di dalam panel). Lebar kolom TV dihitung dari tinggi baris (pilihan 2×2 / 4×1 / 1×4 dengan potongan minimum) dan dihitung ulang saat ukuran jendela berubah. Panel **GPR Index** kini penuh: angka besar + level + perubahan, statistik 30H/90H/HI/LO, dan grafik area riwayat 180 hari dengan garis rata-rata & pita level (90/120/150). Di panel pendek, keterangan sekunder disembunyikan otomatis supaya grafik tetap besar.
2. **MARKET PARTICIPANT · Retail Sentiment tanpa menunggu 20 menit.** Saat start, terminal (a) **mengimpor riwayat snapshot Myfxbook dari instalasi/salinan terminal lama** di komputer yang sama (baca-saja, 120 hari terakhir, dedup per simbol & waktu; lokasi tambahan bisa diisi `RETAIL_IMPORT_DB` di `.env`) dan (b) menampilkan **riwayat posisi trader ritel resmi CFTC** ("non-reportable" = trader kecil di bursa berjangka, ±5 tahun mingguan, gratis) untuk EURUSD, GBPUSD, AUDUSD, NZDUSD, USDJPY, USDCAD, USDCHF, Gold, Silver, minyak WTI, Bitcoin & Ethereum (arah otomatis dibalik untuk pasangan USD/xxx). Bila riwayat Myfxbook belum cukup, grafik CFTC langsung tampil dengan banner **RIWAYAT LANGSUNG**; rentang 60/120 hari ditambahkan. Endpoint baru `/api/retail/cftc`.
3. **Status Sumber Data & Data Tersimpan stabil.** Gangguan sesaat tidak lagi tampil merah: sumber baru masuk *Perlu perhatian* bila gagal terus-menerus **≥ 10 menit** (dulu 2× gagal beruntun = merah walau pulih semenit kemudian); selama itu data dilayani dari cache/snapshot terakhir yang baik. Penyebab error berkala yang diperbaiki: **FRED** (sebagian jaringan menahan User-Agent browser → kini UA klien API + cadangan otomatis), **ForexFactory 429** (permintaan dibatasi & dihormati `Retry-After`, hasil gagal tidak menimpa kalender), **ECB yield** (8 tenor dalam 1 permintaan, ±6 dtk), **CSI300/CSI1000** (cadangan resmi Tencent & CSIndex saat Yahoo kosong), **Google News** (maks. 4 feed per putaran + ulang cepat bertahap untuk error sementara), *compare* makro (batas waktu 20 dtk tanpa membatalkan pengambilan). HTTP 429 dicatat sebagai "jeda permintaan", bukan error. Popup **DATA TERSIMPAN** hanya menampilkan data yang benar-benar bermasalah (gagal ≥ 2× dan lebih tua dari 3× TTL); data yang belum dijadwalkan ditulis "menunggu", bukan error.
4. **SIGNAL · satu strategi.** Menu pilihan strategi dan panel info strategi dihapus (hanya ada satu strategi). Cara kerja, setelan & hasil uji strategi **tidak ditampilkan di website** dan tidak dikirim lewat API ke user (rahasia pemilik). Board user kini sama dengan admin untuk **hasil analisa** (list + arah konsensus, gambar zona/struktur/fib di chart, setup & status filter); kontrol bot, INSIDE/ANALISIS, daftar cek keputusan & statistik tetap khusus admin. Setelan strategi diperbarui dari uji replay data asli (win rate naik di ketiga gaya, tetap profit & lolos validasi data baru).
5. **Tampilan baru di semua menu.** Setiap menu desktop (≥ 1100×600) **mengisi satu layar** tanpa ruang kosong: panel membagi tinggi layar (flex/grid), tabel & daftar bergulir di dalam panelnya, grafik ikut membesar. Ukuran huruf & jarak mengikuti lebar layar (`--u`, 0,9–1,2×) sehingga tampak proporsional dari laptop sampai 4K; ponsel/tablet tetap bertumpuk & bergulir. Gaya panel kaca dengan sudut HUD, garis judul beraksen, animasi muncul bertahap, dan grafik ECharts ikut skala layar. Halaman analisa panjang (Supply Chain) tetap bergulir, dengan layar pertama terisi penuh.
6. **Terminal berhenti sendiri setelah beberapa jam — diperbaiki (bukan soal internet).** Proses server berhenti tanpa pesan error (didahului "server tertahan" 12–38 dtk: PC/VPS kekurangan RAM/CPU), atau terhenti oleh satu Ctrl+C tak sengaja saat menyalin link. Sekarang: **penjaga menyalakan ulang server otomatis**, **link Cloudflare tetap sama** setelah restart, berhenti hanya dengan **Ctrl+C dua kali**, sebab setiap berhenti dicatat (`data\server.log`, `data\crash.log`), dan baris **`SISTEM`** di panel menampilkan RAM/CPU PC. Rincian: bagian *Terminal berhenti sendiri* di bawah.
7. **Animasi "Memuat…" dobel & bergeser — diperbaiki.** Dulu kotak memuat menampilkan spinner berputar **sekaligus meluncur ke kanan berulang-ulang** (terlihat jelas di LIVE NEWS TV: teks "…e news…" terpotong di tepi kiri panel). Penyebab: nama animasi `shimmer` dipakai dua kali (`style.css` kilau latar, `ui.css` geser `translateX`), sehingga definisi terakhir menggeser seluruh kotak. Sekarang **satu spinner berputar diam di tengah** (tanpa kilau bergerak), pesan memuat LIVE NEWS TV di tengah seluruh area video, dan saat pindah menu spinner menu lama tidak ikut tampil (tidak ada dua spinner). Grafik COT & Dataset Compare (MARKET PARTICIPANT) tidak lagi terpotong 24 px di layar tinggi (mis. Chrome HP mode "Situs desktop"). Uji: `python -m pytest tests/test_ui_loader.py` (nama `@keyframes` wajib unik).
8. **Analisa `server.log` "terminal mati sendiri" + diagnosa otomatis (versi 2026.12.02).** Log 6 jam dari VPS (21:57–03:50) menunjukkan: (a) yang berjalan masih **versi lama** — tidak ada baris `[sistem]` (versi baru menulisnya tiap 10 mnt) maupun `[penjaga]`; (b) proses **mati di tingkat Windows**, bukan error Python — tanpa traceback, dan rutin penutup program (selalu mencetak 2 baris kosong saat Ctrl+C/error) tidak sempat berjalan; (c) server **membeku 790× = 36% waktu** (105× ≥ 20 dtk, terlama 65 dtk) sejak 30 menit pertama, dan pada ~70% macet ≥ 10 dtk thread pengawas pun nyaris tidak berjalan → **seluruh proses beku** karena kekurangan CPU/RAM, bukan satu fungsi lambat (fungsi yang tercatat di log diukur ulang: ±50 ms). Kini setiap macet ≥ 5 dtk diberi baris **`DIAG:`** berisi CPU PC & server, RAM PC bebas, memori virtual, page fault, jeda GC, **program tersibuk** (mis. `ollama.exe 71%`), dan **dugaan penyebab** (GC Python / RAM habis–paging / CPU PC penuh oleh program lain / server sendiri / VPS ditahan host). Macet yang tak sempat dilihat pengawas (proses beku total) tetap tercatat. Baris `[sistem]` tiap 10 mnt menambah jeda GC terlama serta program lain terberat (CPU & RAM). **Ollama selalu berprioritas CPU rendah**, juga bila dinyalakan aplikasi Ollama sendiri. **Versi** tampil di judul panel, `start.bat`, dan baris kedua log (`[server] versi 2026.12.02 | penjaga AKTIF ...`). Uji: `python -m pytest tests/test_freeze_diag.py`.
9. **MARKET › Chart — chart ala TradingView tanpa batas 30 gambar, untuk admin & user.** Chart kini menjadi tab **Chart** di menu MARKET (**Chart · Heatmap**; tab Overview dihapus, lihat no. 12), bukan menu terpisah di sidebar. Gaya harga dipilih dengan tombol di bilah atas chart (**Candle · Bar · Line · Area · HA**, ditambah ▾ untuk 10 jenis lengkap). Fitur lain: 80 alat gambar (trendline, Fibonacci, pitchfork, Gann, pola harmonik, Elliott, posisi Long/Short, VWAP, volume profile, teks, …), maksimal 4 chart sekaligus, Bar Replay tanpa kebocoran data masa depan, 13 timeframe, layar penuh, tema & warna yang bisa diatur, serta **SAVE** + auto-save ke database.
   - **Semua pair bernilai futures.** Kripto mencakup semua perpetual Binance USDⓈ-M (mis. `BTCUSDT.P`, realtime per transaksi). Forex, emas & logam, energi, pertanian, indeks, dan obligasi AS memakai kontrak berjangka CME/COMEX/NYMEX/CBOT/ICE (mis. EURUSD = 6E, XAUUSD = GC, US500 = ES; tertunda ±10 menit). Pair yang tidak punya futures gratis tetap tersedia dengan label **SPOT**.
   - **Gambar tiap user terpisah, tanpa login tambahan.** Gambar, template, dan tata letak tersimpan di database **per alamat IP** (lihat no. 13). Contoh: Fibonacci yang digambar user di IP A tidak pernah terlihat oleh user di IP B. Admin memakai data admin sendiri dan bisa mengunduh / menghapus data per IP.
   - Rincian ada di bagian *MARKET › Chart* di bawah. Uji: `python -m pytest tests/test_chart.py`.
10. **Chart · DATA: unduh / impor cadangan & template gambar (seperti TradingView; per alamat IP).** Tombol **Data** di sebelah SAVE: **unduh cadangan** (.json: semua gambar beserta setelan tiap gambar, template, tata letak; semua pair / pair di layar / pair aktif), **impor** (upload atau seret-lepas file ke chart; pratinjau dulu, lalu *GABUNGKAN* yang aman atau *GANTI* dengan konfirmasi + cadangan otomatis), dan **template gambar** per alat (mis. Fibonacci "Setelan 1" & "Setelan 2": simpan, pakai, jadikan bawaan ★, ganti nama, hapus, unduh & impor). Folder versi baru otomatis mengambil data CHART dari instalasi sebelumnya. Juga diperbaiki: dialog pengaturan Fibonacci yang bertumpuk (baris level tertutup kotak 360 px). Rincian: bagian *MARKET › Chart → DATA*. Uji: `python tests/ui_chart_data_check.py ./shots`.
11. **Chart · tampilan penuh di semua ukuran layar.** Tab Chart selalu mengisi seluruh sisa area konten di bawah tab MARKET tanpa scroll halaman (1024 px s.d. 4K, tablet, HP tegak & mendatar). Tombol, teks, menu & dialog ikut skala UI terminal (`--u`): tidak lebih kecil dari ukuran dasar, membesar hingga 1,2× di 2K/4K. Toolbar tetap satu baris di desktop (label dipadatkan otomatis bila sempit), panel alat gambar punya tombol ▲/▼ bila tidak muat, tombol aksi dialog selalu terlihat, toolbar HP membungkus sehingga semua tombol terlihat, dan HP mendatar otomatis layar penuh. Diperbaiki: kotak chart kosong tertinggal di grid setelah tata letak dikecilkan atau chart ditutup. Menu lain tidak diubah; di MARKET tab Overview digantikan tab Chart (no. 12). Rincian: bagian *MARKET › Chart → Tampilan di semua ukuran layar*. Uji: `python tests/ui_chart_layout_check.py ./shots`.
12. **MARKET: tab Overview dihapus — semuanya ada di tab Chart.** `#market` langsung membuka **Chart** (tab: **Chart · Heatmap**). Isi Overview pindah ke chart:
   - **Gaya harga** Line / Candle / Area / Bar / HA di bilah atas (▾ = 10 jenis: Baseline, Kolom, High-Low, …), tersimpan per chart. Daftar aset per kelas → pemilih pair (cari + tab kelas).
   - **Tabel data historis** (tombol *Tabel*, pengganti mode *Historical*): OHLC, perubahan (+abs & %), volume, terbaru di atas; bar yang masih berjalan ditandai *berjalan*. **Unduh CSV** berisi **bar tertutup saja** (`time_utc,open,high,low,close,volume`, waktu buka bar UTC), siap untuk backtest. Saat Bar Replay tabel hanya sampai titik replay.
   - **Bandingkan** (pengganti mode *Overlay*): sampai 3 pair lain sebagai garis % di chart yang sama; legenda menampilkan % sejak bar pertama yang terlihat dan tombol × per pair. Nilai pembanding di setiap bar = close bar pembanding terakhir yang sudah dibuka pada waktu bar itu (timeframe sama), jadi **tanpa data masa depan**, juga saat replay. Ikut realtime dan tersimpan di tata letak.
   - **Aset dari menu lain** (klik ticker atas, baris dashboard, pencarian Ctrl+K, watchlist) terbuka sebagai pair setara di chart: US500 → ES, Gold → GC (XAUUSD), EURUSD → 6E, US 10Y → ZN, Bitcoin → BTCUSDT.P. Hanya US 13W yang tidak punya pair chart (muncul pemberitahuan).
   - Tombol rentang Overview (1D … ALL) digantikan timeframe + zoom/geser; riwayat lama dimuat otomatis saat chart digeser ke kiri.
   - Uji: `python -m pytest tests/test_chart.py` dan `python tests/ui_chart_check.py ./shots`.
13. **Chart tanpa login: data disimpan per alamat IP (user & admin).** Masuk terminal cukup dengan kunci akses; tab Chart langsung terbuka tanpa profil nama + PIN. Gambar, template, tata letak, tema, dan favorit tersimpan di database **per alamat IP** pengunjung (IPv6 per jaringan /64). Perangkat lain di IP yang sama melihat data yang sama; IP lain tidak pernah melihatnya. **Admin**: semua perangkat admin berbagi satu data (termasuk data CHART lama); `CHART_ADMIN_PER_IP=1` membuat admin juga per IP. Bila IP berganti saat halaman terbuka (HP pindah Wi-Fi ↔ data seluler), halaman itu tetap menyimpan ke data IP semula (token halaman bertanda tangan), jadi data dua IP tidak pernah tercampur. Data profil nama + PIN versi sebelumnya tidak hilang: admin bisa mengunduh / menghapusnya di **Data → Data chart per IP…**. Rincian & batasan: bagian *MARKET › Chart → Data per alamat IP*.
14. **SIGNAL: SELL LIMIT tetap "Menunggu E1/E2" padahal harga sudah melewati SL — diperbaiki.** Penyebab (ditelusuri dari jurnal order): status order hanya diperbarui bila putar ulang engine menghasilkan setup dengan **kunci yang sama**. Setup bisa hilang dari putar ulang karena (a) sumber data merevisi bar sesudah order terbit (kunci memuat harga E1) dan (b) di KOMBINASI rezim & profil volume dihitung ulang tiap 12 bar *dari awal jendela 4000 bar*, sehingga arah konsensus bar lama berubah setiap ada bar baru (repaint). Order seperti itu dibiarkan: limit "Menunggu" selamanya, dan setup yang sama bisa terbit lagi (dua SELL LIMIT B di GBPUSD). Perbaikan:
   - order yang tidak lagi cocok dilacak dari **level jurnalnya sendiri** bar demi bar, **hanya bar tertutup**, dengan aturan order engine yang sama: kena SL, kedaluwarsa 36 bar, MISSED bila TP1 tersentuh sebelum entry, C3/C4/C5;
   - setup yang sama (strategi, tipe, arah, bar pembuatan) tidak diterbitkan dua kali; K3 "satu setup aktif per pair" berlaku di tingkat jurnal;
   - titik hitung ulang rezim & profil volume memakai jangkar waktu absolut (nilai bar lama tidak berubah lagi).
   - Uji: `python -m pytest tests/test_one_orphan_orders.py`.
15. **SIGNAL: limit pindah ke TERTUTUP saat pasar tutup, analisa 24 jam, alasan batal terlihat, alat uji replay.**
   - **Temuan 1 (limit tetap "Menunggu" sesudah jam trading habis)**: batas sesi lama (07:00–23:00 UTC+7) hanya menahan setup *baru*; tidak ada aturan yang membatalkan limit yang sudah terpasang saat sesi/pasar tutup, dan bot tidak tahu kapan pasar tutup. Limit tetap di tab LIMIT sampai kedaluwarsa, atau terisi harga pembukaan berikutnya.
   - **Sekarang tanpa batas jam sesi**: analisa & entry baru **24 jam selama pasar buka**. **Pasar tutup dibaca dari data aset itu**: ≥ 30 menit tanpa perdagangan sesudah bar terakhir, *dan* sumber data terbukti segar (sumber yang gagal / tertunda tidak dianggap pasar tutup). Saat pasar tutup, limit yang belum terisi (gaya M5/H1) **dibatalkan dan pindah ke TERTUTUP** dengan status **"Batal: pasar tutup"** + jam tutupnya; posisi yang sudah terisi tetap dipantau; gaya D1 tetap berlaku melewati akhir pekan. Putar ulang (uji replay) membatalkan limit yang sama pada celah data, jadi hasil uji = live. Entry baru ditahan bila pasar diperkirakan tutup sebentar lagi (pola penutupan aset itu 6 minggu terakhir), supaya tidak memasang limit yang pasti batal. Berlaku juga untuk order 10 METODE.
   - **Temuan 2 (backtest bagus, live buruk; order "batal tanpa alasan")** — yang terbukti di kode dan diperbaiki: (a) bar terakhir dari sumber yang tertunda dianggap final hanya karena jamnya sudah lewat, sehingga setup live bisa lahir dari bar setengah jadi yang tidak pernah ada di uji replay (lalu batal / hilang). Kini hanya **bar final** yang dianalisa: bar yang sudah disusul bar berikutnya, atau pasar sudah sepi ≥ 30 menit. (b) Alasan batal dulu hanya di tooltip; kini tertulis di kolom Status: "Batal: TP1 tersentuh sebelum entry", "Batal: tidak terisi sampai kedaluwarsa", "Batal: harga tembus SL sebelum entry", "Batal: BOS berlawanan arah", "Batal: pasar tutup", dst. Rugi beruntun (mis. 3× SL) dijelaskan dengan angka oleh alat uji replay (peluang beruntun dari win rate).
   - **Alat uji replay** `tools/signal_replay.py` (lihat *Menu SIGNAL → Uji replay*): menjalankan mesin & biaya yang sama dengan bot pada data nyata (sumber bot, CSV dari Chart, atau ekspor bar MT5), lalu melaporkan frekuensi, fill rate, win rate, rata-rata R, PF, drawdown, rugi beruntun, alasan batal, dampak tiap filter, per jam UTC, dan pembagian in-sample / out-of-sample. Varian (`--variant`) diberi verdict otomatis: *lebih sering tanpa win rate turun* diukur di data out-of-sample.
   - Uji: `python -m pytest tests/test_market_hours.py tests/test_signal_replay.py`.
16. **LIVE TV & WEBCAM dunia + Market Hotspot Index: webcam otomatis pindah ke zona yang sedang mengguncang pasar.**
   - **Menu baru LIVE TV & WEBCAM** (sidebar, tepat di bawah DASHBOARD): dinding **Live Cam** + dinding **Live News TV** (masing-masing 1 / 2 / 4 layar), **Market Hotspot Index** 24 zona, detail **Zona** dan **Katalog Live** (WEBCAM / TV DUNIA) — satu layar penuh tanpa scroll.
   - **Webcam publik seluruh dunia**: katalog **271 titik di 201 negara** (6 wilayah; tiap negara minimal satu titik: ibu kota, pelabuhan, selat, kota besar). Gratis tanpa API key: siaran webcam LIVE dicari & diverifikasi otomatis (ID siaran webcam sering berganti), opsional webcam Windy (`WINDY_API_KEY`).
   - **AUTO (bawaan ON)**: Live Cam menampilkan webcam zona **HOTSPOT terpanas** dan berpindah sendiri saat zona lain memanas (mis. berita Selat Hormuz melonjak → webcam pindah ke Selat Hormuz). **AUTO OFF** = Anda memilih sendiri lewat **KAMERA ▾** (tab HOTSPOT atau SEMUA NEGARA); layar pilihan Anda dipin dan tidak diganti otomatis. Maksimal **4 siaran**, sama seperti Live News TV.
   - **TV berita 24 jam dunia**: **146 channel dari 47 negara** (+ 12 channel ekonomi bawaan) di **CHANNEL ▾ → KATALOG TV DUNIA** (filter wilayah, cari, BISNIS saja); status live diperiksa bertahap di server.
   - **DASHBOARD**: tombol **LIVE: TV · CAM · TV+CAM** (bawaan TV+CAM: TV & webcam berdampingan; sejak no. 17 TV tetap 4 layar + webcam maks. 2 layar). **GEOPOLITICAL RISK**: panel **Live Cam · Hotspot** di atas feed, cincin zona hotspot di globe, dan **gempa signifikan USGS** (globe + kotak *GEMPA SIGNIFIKAN* di feed Risk).
   - **Penyesuaian menu lama**: penanda zona (chip berwarna level) di Live Feed dashboard, SQUAWK, feed GEOPOLITICAL RISK, kartu SIGNAL (pair yang terkena kejadian mendadak) dan THINKING (baris *Hotspot pasar* + log agent BERITA saat zona naik/turun level). Klik chip = webcam zona itu.
   - **Hotspot hanya konteks** (tampilan, AUTO webcam, log THINKING): **tidak mengubah keputusan sinyal** — belum ada bukti uji replay bahwa skor ini menaikkan win rate. Rincian: bagian *LIVE TV & WEBCAM*. Uji: `python -m pytest tests/test_live_world.py` + `python tests/ui_livetv_check.py ./shots`.
17. **Live cam per area di globe GEO, CCTV resmi multi-sumber, Pentagon Pizza Index, dan 8 sumber dunia baru — semuanya tanpa API key baru.**
   - **DASHBOARD**: mode **TV+CAM** kini menampilkan **LIVE NEWS TV tetap 4 layar** (2×2) dan **LIVE CAM** maks. 2 layar bertumpuk di sampingnya (dulu TV ikut turun ke 2 layar). Jarak antar panel dirapatkan di semua menu. Header *Market Overview* menampilkan **Crypto Fear & Greed** (angka berwarna sesuai zona; label lengkap di tooltip).
   - **GEOPOLITICAL RISK → layer RISK: perbesar globe = live cam publik di area yang terlihat.** Mulai zoom ±1,9× muncul tombol status *LIVE CAM · N kamera di area ini* dan penanda kamera: **CCTV resmi** (biru muda), **webcam YouTube katalog** (merah), **Windy** (hijau, bila ada kunci gratis), **tautan webcam OpenStreetMap** (krem, hanya saat sangat diperbesar). Area padat dikelompokkan (lingkaran berangka; klik = dekati). Klik kamera = tampil di panel **Live Cam** di kanan (dipin). Zoom globe RISK sampai 40× (layer lain tetap 9×). Tombol status = matikan/nyalakan penanda kamera.
   - **CCTV resmi 11 sumber** (gambar diam dari operator jalan/kota, diperbarui otomatis 10–300 dtk): TfL London, LTA Singapura, Fintraffic Finlandia, Transport Dept. Hong Kong, NYC DOT, Caltrans (California), DriveBC, 511 Ontario, 511 Alberta, NZTA Selandia Baru, Autobahn Jerman. Gambar diambil server **hanya dari host resmi sumber itu** (`/api/camsnap`), URL gambar sumber tidak dikirim ke browser. Tab baru **CCTV RESMI** di **KAMERA ▾** / Katalog Live (per sumber + cari jalan/kota).
   - **Katalog webcam 493 titik** (dulu 271; tetap 201 negara, kota-kota besar tambahan per negara). **Cari tempat bebas**: ketik kota/kawasan/landmark mana pun di tab **SEMUA NEGARA** → baris **Cari live cam "…"** (pencarian siaran LIVE di mana saja) + kamera CCTV resmi yang namanya cocok.
   - **Pentagon Pizza Index** (PizzINT, publik): keramaian gerai pizza dekat Pentagon vs biasanya → level **NORMAL / RAMAI / LONJAKAN / EKSTREM** dan **hipotesis lembur** (KUAT bila melonjak pada jam lembur Washington 19:00–06:00 ET / akhir pekan). Pembanding: jam-minggu yang sama pada **minggu-minggu sebelumnya** (riwayat disimpan terminal, tanpa data masa depan). Tampil sebagai belah ketupat di Pentagon pada globe + kartu di feed Risk.
   - **Sumber baru lain**: data **bencana alam** (NASA EONET: kebakaran/badai/gunung api/banjir; **GDACS** PBB–Komisi Eropa: siklon, banjir, gunung api, kekeringan; **cuaca antariksa NOAA SWPC** skala G/S/R; sejak no. 19 tampil di layer **RISK** — layer HAZARD terpisah dihapus), **travel advisory AS** level 1–4 + perubahan level (feed Risk), **status bandara AS FAA** (ground stop/delay/penutupan; layer Airplane), **gangguan internet per negara IODA** (layer Cyber, cincin di globe) dan **CVE yang dieksploitasi aktif CISA KEV** (feed Cyber). Peringatan GDACS oranye/merah ikut menjadi kejadian mendadak di **Market Hotspot Index** (webcam AUTO & log THINKING).
   - **Konteks saja**: tidak satu pun sumber baru dipakai keputusan SIGNAL (belum ada bukti uji replay). Uji: `python -m pytest tests/test_world_sources.py`.
18. **DASHBOARD: tombol Pentagon Pizza Index berlogo pizza di bar atas** (gagasan dari indikator header World Monitor, tampilan sendiri).
   - Di bar atas, di samping jam dunia: **logo irisan pizza + rasio keramaian (mis. 1.75×) + level berwarna** (NORMAL hijau · RAMAI kuning · LONJAKAN oranye · EKSTREM merah) + **LEMBUR KUAT / SEDANG** saat hipotesis lembur aktif (titik kecil berdenyut). Data belum ada / gagal = logo abu-abu dengan "—" (dicoba lagi otomatis). Disegarkan tiap 10 menit (sama dengan cache sumber).
   - **Klik tombol** = panel: penjelasan singkat (*apakah Pentagon sedang lembur?*), level, rasio vs biasa, gerai melonjak, hipotesis lembur, jam Washington (ET) + z-score / riwayat pembanding, **skala level** (level sekarang disorot), keramaian per gerai, grafik 72 jam, dan tombol **LIHAT DI GLOBE GEO RISK**. Tutup: Esc, klik di luar panel, atau ×.
   - Hanya tampil di **DASHBOARD** (dilepas otomatis saat pindah menu). Layar lebih sempit: label dipendekkan bertahap tanpa scroll dan kotak cari tetap lebar; ponsel: ikon pizza saja + titik warna hipotesis, panel pas layar.
   - Kartu Pizza Index di feed **GEOPOLITICAL RISK** kini memakai logo & isi yang sama persis dengan panel ini.
   - Konteks saja, tidak dipakai SIGNAL. Uji: `python tests/ui_dashboard_check.py ./shots`.
19. **Layer HAZARD digabung ke RISK: globe kembali 4 layer (RISK · MARITIME · AIRPLANE · CYBER), semua data bencana tampil di RISK.**
   - Tombol **HAZARD** dihapus dari globe **GEOPOLITICAL RISK** dan **DASHBOARD** (pilihan layer yang sudah tidak ada otomatis kembali ke RISK).
   - **Globe RISK** kini juga memuat **peringatan bencana GDACS** (segitiga merah / oranye / hijau; MERAH berdenyut), **peristiwa alam NASA EONET** (bintang 4 sudut; warna = jenis: kebakaran, badai, gunung api, banjir, es laut, debu) dan **gempa USGS M5.5+** (sudah ada sejak no. 16). Arahkan kursor = rincian; tooltip negara ikut menyebut peringatan GDACS oranye/merah di negara itu. Legenda RISK punya bagian **BENCANA ALAM**.
   - **Feed GEOPOLITICAL RISK**: kartu **BENCANA ALAM · GDACS · NASA EONET · NOAA** di bawah *GEMPA SIGNIFIKAN*: baris **CUACA ANTARIKSA** (skala G/S/R NOAA SWPC + level; maks. 24 jam & prakiraan besok di tooltip), 4 peringatan GDACS oranye/merah teratas (urut tingkat & waktu, chip zona hotspot, arahkan = globe berputar ke lokasinya), chip jenis peristiwa EONET. Tombol **SEMUA ▾** = daftar lengkap GDACS + EONET (arahkan ke baris = globe berputar), **RINGKAS ▴** menutupnya. Halaman tetap satu layar tanpa scroll.
   - **DASHBOARD**: layer Risk pada globe memuat titik bencana yang sama; legenda ringkasnya (klik untuk membuka) memuat bagian BENCANA ALAM.
   - **Tetap jalan, tidak diubah**: peringatan GDACS oranye/merah sebagai kejadian mendadak di **Market Hotspot Index** (webcam AUTO & log THINKING) dan gempa USGS di layer RISK.
   - **Server**: karena semua data bencana kini ditampilkan di RISK, tidak ada sumber yang menjadi tak terpakai — EONET, GDACS dan SWPC tetap diambil lewat cache server yang sama (EONET 30 mnt, GDACS 20 mnt, SWPC 15 mnt; satu pengambilan dipakai semua pengguna). Yang dihapus: daftar gempa ganda di `/api/geo/hazard` (gempa sudah dikirim `/api/geo/overview`).
   - **Legenda lipat otomatis**: legenda RISK kini lebih panjang; di layar pendek (mis. 1100×600) legenda yang akan menabrak kotak *CHOKE POINT ALERT* / Live Cam dilipat menjadi judulnya saja (klik = buka/tutup; tetap terbuka saat data disegarkan). Diperiksa 1100×600 s.d. 1920×1080: hanya 1100×600 yang terlipat.
   - Konteks saja, tidak dipakai SIGNAL. Tanpa API key baru. Uji: `python tests/ui_map_globe_check.py ./shots`, `python tests/ui_dashboard_check.py ./shots`, `python -m pytest tests/test_world_sources.py`.
20. **Pizza Index: tulisan "PIZZA INDEX null — null" diperbaiki, dan "TIDAK ADA DATA" kini dijelaskan.**
   - **Penyebab "null"**: tombol menyusun isinya dengan `replaceChildren` bawaan browser, yang menulis nilai kosong sebagai teks "null" saat rasio belum ada. Kini bagian yang kosong dibuang lebih dulu, jadi tombol menulis **PIZZA —** (logo abu-abu).
   - **"TIDAK ADA DATA" memang benar.** Sumber PizzINT dicek langsung pada 9 Des 2026: keenam gerai berstatus buka dan datanya segar, tetapi **angka keramaian live** (`current_popularity` / `percentage_of_usual`) **kosong untuk semua gerai selama 24 jam terakhir**, dengan `data_source: "none"`. Indeks PizzINT sendiri juga 0 ("quiet"). Artinya sumbernya belum mengirim angka; terminal tidak gagal. Level dihitung otomatis begitu angkanya tersedia (dicek tiap 10 menit).
   - **Panel menjelaskan alasannya**, mis. "Gerai buka, tetapi sumber belum mengirim angka keramaian live (0 dari 6 gerai)…". Alasan lain yang mungkin muncul: semua gerai tutup, data lebih lama dari 3 jam, atau baru 1 gerai yang punya angka. Gerai yang buka tetapi belum punya angka ditulis abu-abu dan **tidak dicoret** (coretan hanya untuk gerai tutup atau data lama); tooltip tiap gerai menyebut sebabnya. Alamat yang berupa tautan Google Maps tidak lagi ditampilkan sebagai alamat.
   - **Cap waktu sumber** dengan pecahan detik 2–3 digit (`…41.016Z`, `…27.72+00:00`) kini juga terbaca di Python 3.10, karena dinormalkan dulu ke 6 digit.
   - Uji: `python -m pytest tests/test_world_sources.py -k pizza` (memakai bentuk respons nyata PizzINT tanpa angka live) dan `python tests/ui_dashboard_check.py ./shots` (tombol "—" tanpa "null", alasan tampil di panel).
21. **MARKET › Chart: tombol BEBAS (pergerakan bebas) dan pintasan gambar ala TradingView (Ctrl = titik presisi, Shift = garis lurus).**
   - **BEBAS**: ikon panah empat arah di bilah atas chart, di sebelah tombol *Skala harga*. Pilihan yang sama juga ada di menu *Skala harga* dan di menu klik kanan chart.
     - Chart bisa diseret ke **atas, bawah, kiri, dan kanan** sekaligus, seperti peta. Skala harga tidak lagi menyesuaikan diri otomatis saat digeser atau saat ada bar baru. Rentang harga yang sedang tampil dipertahankan saat BEBAS diaktifkan.
     - Ganti pair/timeframe, **Reset tampilan** (Alt+R), **Ke bar terbaru** (Home), dan **dobel-klik sumbu harga** menyesuaikan rentang harga satu kali; sesudahnya chart tetap bebas digeser. Chart bisa digeser sampai tinggal 1 bar yang terlihat (mode biasa: 3 bar).
     - Setelan ini berlaku per chart (dari 4 chart, masing-masing bisa berbeda) dan tersimpan di tata letak: tetap aktif setelah reload dan di perangkat lain dengan IP yang sama. Untuk mematikan, klik BEBAS lagi atau pilih *Skala otomatis*.
   - **Tahan Ctrl** (Mac: Cmd) saat menempatkan atau menggeser titik gambar = **titik presisi**: titik menempel tepat ke **Open/High/Low/Close candle** di bawah kursor (magnet kuat sementara). Crosshair dan label harga di sumbu ikut menempel, dan lingkaran kecil menandai posisi titik yang akan dipasang. Bila *Magnet kuat* sedang aktif, menahan Ctrl justru melepas magnet sementara, sehingga titik bisa diletakkan bebas.
   - **Tahan Shift** saat membuat atau menggeser titik = **garis lurus**: dikunci **mendatar** (harga sama) atau **tegak** (waktu sama), mengikuti arah gerak mouse yang paling besar.
     - **Shift + geser gambar** memindahkan gambar hanya mendatar atau hanya tegak.
     - Menekan atau melepas Ctrl/Shift langsung memperbarui pratinjau, tanpa perlu menggeser mouse.
     - Shift+klik dengan kursor biasa tetap membuka pengukur.
   - **Bug yang diperbaiki**: saat magnet aktif, atau saat candle lebar karena chart diperbesar, klik pertama kadang langsung menutup garis menjadi satu titik. Penyebabnya, jarak seret diukur dari titik yang sudah ditempelkan magnet, bukan dari posisi kursor.
   - Petunjuk Ctrl/Shift ada di tooltip dan menu tombol Magnet. Menu lain tidak diubah. Uji: `python tests/ui_chart_check.py ./shots` (bagian *free_and_keys*).

22. **SIGNAL: strategi bot diperbarui, order MARKET & batas waktu posisi.** Strategi diperbarui dari uji 10 tahun data asli semua pair (cara kerja, setelan & hasil uji hanya untuk pemilik — tidak di website/README). Yang terlihat di menu SIGNAL:
   - Setup baru bisa berupa **order MARKET**: masuk di harga pembukaan bar berikutnya (tanpa limit E1/E2, lot satu entry). Di tabel & chart tertulis *MARKET*; sebelum bar tutup tertulis "order market terisi di open bar berjalan · dikonfirmasi saat bar tutup". Notifikasi: mis. "US500 BUY MARKET 5,000.00".
   - Posisi punya **batas waktu**: jam tutup paling lambat tertulis di kartu setup & tab TERBUKA ("tutup ≤ …"); bila tercapai, posisi ditutup di harga close dan pindah ke TERTUTUP dengan status baru **"Ditutup (batas waktu)"** (dihitung sebagai trade selesai di jurnal & statistik).
   - Pair yang tidak diperdagangkan strategi tetap dianalisa dan ditampilkan, dengan alasannya di daftar cek (admin).
   - Analisa lebih ringan: satu bagian mesin dulu memeriksa semua swing sejak awal data di setiap bar; kini hanya swing di jendela range (hasil identik, diuji). Order lama tetap dipantau seperti biasa.
   - Uji: `python -m pytest tests/test_orb.py tests/test_combo.py tests/test_signal_replay.py tests/test_strategy_one.py`.
23. **Sumber data yang gagal diperbaiki, arah geser chart sentuh dibetulkan, dan Pizza Index kini berisi angka.**
   - **Panel DATA TERSIMPAN DI SERVER & STATUS SUMBER DATA**:
     - **`geo/cyber`** (ransomware.live, 4 permintaan): dulu satu permintaan yang gagal menggagalkan seluruh layer Cyber. Kini data dari permintaan yang berhasil tetap tampil, dan gangguan sebagian ditulis di kartu Cyber. Menu dianggap gagal hanya bila keempatnya gagal atau kosong.
     - **`etf/holdings`** (mis. KXI): Yahoo kadang mengirim daftar holdings kosong, dan daftar kosong itu dulu ikut disimpan 1 jam ("data kosong/tidak lengkap"). Kini dicoba ulang sekali. Bila tetap kosong, hasilnya dianggap gagal, sehingga data valid terakhir tetap dipakai dan dicoba lagi pada siklus berikutnya.
     - **Live cam tanpa siaran sendiri** (mis. **Fujairah**): kini memakai kamera live terdekat dari katalog (maks. 400 km, mis. Dubai ±107 km). Judulnya ditandai, mis. `[Dubai ±107 km]`. Mode AUTO hotspot tetap melewati titik tanpa siaran sendiri, seperti sebelumnya.
     - **`api.binance.com`** tidak terjangkau DNS jaringan: harga & chart sudah otomatis memakai cermin resmi `data-api.binance.vision`. Kini host itu ditampilkan **CADANGAN AKTIF**, bukan PERLU PERHATIAN.
     - **DNS-over-HTTPS cadangan** kini juga lewat alamat IP resolver (`1.1.1.1`, `8.8.8.8`). Host yang namanya tidak dijawab DNS lokal (mis. `www.coindesk.com`) tetap bisa dihubungi bila jaringan mengizinkan.
     - **CNBC Indonesia** (LIVE TV): handle lama `@CNBCIndonesia` sudah tidak ada (HTTP 404 berulang). Kini memakai kanal resmi `@CNBC_ID` lewat ID kanalnya.
     - `asianbondsonline.adb.org` (timeout di sebagian jaringan) tetap **feed opsional**: tidak ada menu yang bergantung padanya.
   - **MARKET › Chart: arah geser sesuai jari/mouse.** Geser ke kanan = candle ikut ke kanan (melihat data lebih lama); geser ke kiri = ikut ke kiri. Berlaku untuk sentuhan, mouse, dan geser horizontal touchpad (arahnya sama dengan Shift+roda). Tombol panah keyboard tidak diubah.
   - **Pizza Index tidak lagi "TIDAK ADA DATA".** PizzINT masih belum mengirim angka keramaian **LIVE** untuk gerai mana pun (dicek 10 Des 2026: `data_source: "none"`, 24 jam terakhir kosong). Tidak ada sumber keramaian live yang gratis tanpa key: Google Maps tidak punya API publik untuk itu, dan layanan pihak ketiga butuh API key berbayar. Karena itu terminal memakai data lain dari sumber yang sama:
     - **DOUGHCON resmi PizzINT** (1–5; 5 = normal) di tombol bar atas, panel, kartu GEO, dan penanda globe.
     - **x/n gerai buka**, dan **keramaian NORMAL jam ini** per gerai (Google popular times untuk hari & jam yang sama, waktu Washington). Batang abu-abu menunjukkan keramaian normal itu.
     - Begitu angka live tersedia lagi, tampilan otomatis kembali ke indeks lonjakan (rasio ×), tanpa perubahan apa pun.
   - Uji: `python -m pytest tests/test_source_fixes.py tests/test_live_world.py`, `python tests/ui_chart_check.py ./shots` (bagian *arah geser*), `python tests/ui_dashboard_check.py ./shots`, `python tests/ui_livetv_check.py ./shots`.

## Jalankan (Windows)
1. **Klik `install.bat`** (sekali, atau kapan pun ada yang kurang). Ia memeriksa semua bahan dan **hanya memasang yang belum ada**; yang sudah ada dilewati (`[SKIP]`):
   Python 3.10+ (via winget bila belum ada) → virtualenv `.venv` → semua modul `requirements.txt` → `cloudflared` → **Ollama** + model AI ringan → file `.env`.
2. **Klik `start.bat`**. Bila instalasi belum lengkap, `start.bat` menjalankan `install.bat` lebih dulu. Semuanya berjalan di **SATU terminal** (jendela `start.bat` = **TERMINAL SERVER (UTAMA)**): website, tunnel Cloudflare, info server, **dan ke-6 agent** (NEWS, TEKNIKAL, FUNDAMENTAL, VOLUME, QUANT, FEBRIAN). Status agent ada di baris `AGENT` panel dan di menu THINKING.
   Dulu tiap agent membuka jendela & proses Python sendiri (7 jendela): ±600 MB RAM tambahan, analisa & unduhan berita dikerjakan ganda (agent NEWS mengunduh 42 feed tiap ±6 dtk), dan 7 proses berebut satu database — membuat RDP berat, sumber berita membatasi akses, dan server sesekali macet ("Host Error"). Agent di proses yang sama juga berbagi hasil analisa server (VOLUME & QUANT tidak lagi selalu "idle"). `AGENTS_INPROCESS=0` mematikan agent di dalam server.
3. Lihat jendela **TERMINAL SERVER**. Bagian atasnya adalah panel tetap (tidak ikut bergulir, link tidak pernah tertimbun log):
   ```
   == TERMINAL SERVER (UTAMA) == jam 07:30 | hidup 12 mnt
   CF    : AKTIF | cek OK 07:29:41 (tiap 30s) | edge sin01 | ulang 0x
   ADMIN >> https://xxxx.trycloudflare.com/?key=AbC...
   USER  >> https://xxxx.trycloudflare.com/?key=XyZ...
   WEB   : ONLINE :8787 | DATA SIAP 110/110
   AGENT : NEWS ok TEK ok FUND ok VOL ok QUANT ok FEB ok (6/6)
   SINYAL: ON | intraday | 6 pair | BE ON | AI aktif
   HEATM : WS OK | trade 6/6 live | BTC ETH SOL XRP TRX XAUT
   SISTEM: RAM server 640 MB | PC bebas 2.1 GB/8.0 GB | CPU PC 35% | thread 104
   FILE  : data\LINK.txt (link) | data\server.log (log)
   --- LOG ----------------------------------------------------
   ```
   **Buka link hanya setelah `CF : AKTIF`.** Link yang sama juga selalu ditulis ke `data\LINK.txt` (buka dengan Notepad), log lengkap ke `data\server.log`.
   Status sumber data/AI ada di website: klik **DATA** di bilah atas (data tersimpan) atau tombol "N sumber bermasalah".

### Terminal berhenti sendiri setelah beberapa jam / Cloudflare ikut putus — diperbaiki
Gejala (VPS Windows): setelah berjalan beberapa jam jendela menulis `TERMINAL SERVER berhenti` **tanpa pesan error**, website & link Cloudflare mati, dan setelah `start.bat` dijalankan ulang link berganti.

**Bukan soal internet.** Internet putus tidak menghentikan program: `cloudflared` menyambung ulang sendiri dan panel hanya menulis status tunnel. Yang terjadi, **proses Python server berhenti**. Dua penyebab yang cocok dengan gejala itu (versi lama tidak mencatat apa pun, jadi keduanya kini ditangani dan dicatat):
1. **PC/VPS kehabisan RAM/CPU** lalu server crash. Tandanya puluhan baris `[watchdog] server tertahan 12–38 dtk` di `_poll` / `do_handshake` sebelum berhenti: seluruh PC tersendat (Windows menukar memori ke disk), bukan satu baris kode yang lambat. Chrome, Ollama, dan terminal di VPS yang sama berebut RAM.
2. **Satu Ctrl+C tak sengaja** di jendela server, mis. saat menyalin link (panel menggambar ulang layar sehingga blok pilihan hilang, lalu Ctrl+C berarti "berhenti"). Versi lama langsung berhenti tanpa pesan apa pun.

Perbaikan:
- **Penjaga (restart otomatis).** `start.bat` → `main.py` kini menjalankan server sebagai proses anak dari penjaga kecil di jendela yang sama. Bila server berhenti tidak normal, penjaga menulis sebabnya, mis. `[penjaga] server BERHENTI MENDADAK setelah 5 jam 12 mnt - kode keluar -1073741819: crash native: ACCESS VIOLATION ...`, lalu **menyalakannya ulang dalam 10 dtk** (20/40/60/120 dtk bila mati lagi < 3 mnt setelah start; Ctrl+C selama hitung mundur = batal). Kesalahan konfigurasi (mis. port sudah dipakai) tidak diulang. `TERMINAL_SUPERVISOR=0` mematikan penjaga (perilaku lama).
- **Link Cloudflare TIDAK berganti setelah restart.** `cloudflared` berjalan terpisah dari proses server (keluaran ke `data\cloudflared-*.log`, dicatat di `data\tunnel.json`), jadi tetap hidup saat server crash. Server yang baru **mengambil alihnya**: panel menulis `MEMVERIFIKASI link LAMA ...`, lalu log `link LAMA tetap dipakai (TIDAK berganti)`. Link ADMIN/USER yang sudah dibagikan tetap berlaku. Bila link lama ternyata sudah mati, dibuat link baru seperti biasa.
- **Berhenti = Ctrl+C DUA KALI** (dalam 5 dtk). Ctrl+C sekali hanya memunculkan `Tekan Ctrl+C SEKALI LAGI dalam 5 dtk untuk menghentikan server`. Ctrl+C 2× atau menutup jendela (X) menghentikan semuanya termasuk `cloudflared`, dan start berikutnya membuat link baru (seperti dulu).
- **Setiap berhenti tercatat.** Baris terakhir log berbunyi mis. `[server] berhenti - dihentikan pengguna (Ctrl+C) (kode keluar 0)`, dan `start.bat` menampilkan kode keluarnya. Bila sesi sebelumnya berhenti mendadak, start berikutnya menulis `[server] sesi sebelumnya berhenti MENDADAK (...) | kondisi terakhir: RAM server ..., RAM PC bebas ...`.
- **`data\crash.log`**: tumpukan semua thread saat crash native **dan** saat server tertahan ≥ 20 dtk (ditulis thread C, tetap jalan walau Python tertahan). **`data\run.json`**: kondisi terakhir sesi (RAM, lama hidup), diperbarui tiap menit.
- **Baris `SISTEM` di panel**: RAM server, RAM PC bebas, CPU PC, jumlah thread. Ringkasan ditulis ke `data\server.log` tiap `SYSMON_LOG_MIN` menit (bawaan 10). Bila RAM PC bebas < 10%: peringatan `!! RAM PC HAMPIR HABIS` dan cache server dibersihkan.
- **Penjaga RAM**: bila RAM server melewati `MEM_LIMIT_MB` (bawaan otomatis: 60% RAM PC, min. 1.500 MB) pada 3 pengukuran berturut-turut, atau memori virtual PC ≥ 95% terpakai dengan server sebagai pemakai besar, server di-restart **terencana** (paling cepat 20 mnt setelah start, paling sering 1× per 2 jam, link tetap sama) sebelum Windows membuatnya crash. `MEM_GUARD=0` mematikannya.
- Beban event loop dikurangi: baca database untuk sentimen retail & riset AI dipindah ke thread, dan data kapal AIS Digitraffic (JSON beberapa MB) diambil tiap 2 mnt, bukan tiap menit.

**Memastikan versi baru yang berjalan** (log VPS 2 Des 2026 ternyata masih dari versi lama, sehingga semua perlindungan di atas belum aktif): judul panel `== TERMINAL SERVER (UTAMA) v2026.12.02 ==`, ada baris `SISTEM:` di panel, `data\server.log` memuat `[server] versi 2026.12.02 | penjaga AKTIF ...` setiap start dan `[sistem] ...` tiap 10 mnt, dan saat berhenti `start.bat` menulis `TERMINAL SERVER berhenti (kode keluar N)`. Bila salah satu tidak ada, file lama masih terpakai: hentikan terminal (Ctrl+C 2×), buka `Terminal.zip` → folder `Terminal\terminal-app`, salin **seluruh isinya** ke folder terminal yang dipakai (mis. `C:\Users\Administrator\Downloads\terminal-app`) dan pilih **Replace** — `.env`, `data\` dan `.venv\` tidak ikut tertimpa karena tidak ada di zip. Jangan ekstrak ke folder baru di dalam folder lama (`terminal-app\Terminal\terminal-app\...`).

**Membaca baris `DIAG:`** (macet ≥ `WATCHDOG_DIAG_SEC` dtk, bawaan 5), contoh: `[watchdog] server tertahan 35.2 dtk - ... | DIAG: PROSES BEKU (pengawas jalan 4/170x), CPU PC 98% (server 9%), RAM PC bebas 410 MB/4.0 GB, memori virtual 93%, page fault +125k, GC 0.0 dtk, tersibuk: ollama.exe 71% => RAM PC hampir habis: Windows menukar memori ke disk (paging)`. Bagian setelah `=>` adalah dugaan penyebab: **GC Python** (heap server sangat besar), **RAM PC hampir habis** (tutup program lain / tambah RAM VPS / `LLM_ENABLED=0`), **CPU PC penuh oleh program lain (nama)** (program itulah yang merebut CPU), **CPU PC penuh oleh server sendiri** atau **kerja server sendiri** (kirimkan log-nya), **VPS ditahan host** (jatah CPU VPS habis / tetangga sibuk — hubungi penyedia VPS atau naikkan paket). `PROSES BEKU` = thread pengawas pun tidak berjalan selama macet.

Bila masih berhenti: kirimkan `data\server.log` dan `data\crash.log`, dan lihat **Task Manager → Performance → Memory** di VPS. Tutup program berat yang tidak dipakai (mis. tab Chrome) atau pakai VPS dengan RAM lebih besar; AI lokal bisa dimatikan dengan `LLM_ENABLED=0`.

### Terminal SERVER & Cloudflare (mengatasi error 1033)
Error 1033 ("Cloudflare Tunnel error ... unable to resolve it") berarti link trycloudflare sudah ada tetapi `cloudflared` belum/tidak lagi tersambung ke Cloudflare. Terminal SERVER sekarang mengawasinya:
- Link baru **diverifikasi dulu**: menunggu `Registered tunnel connection`, lalu membuka sendiri `<link>/healthz` lewat Cloudflare. Selama itu status `MEMVERIFIKASI - JANGAN dibuka dulu`; link ADMIN/USER baru muncul setelah `AKTIF`.
- Link diperiksa tiap `TUNNEL_CHECK_EVERY` detik (bawaan 30). **Link dipertahankan selama mungkin**: link quick tunnel melekat pada proses `cloudflared`, dan selama proses itu hidup ia menyambung ulang ke Cloudflare sendiri dengan link yang SAMA. Tunnel baru (link BERGANTI, tampil di panel + `data\LINK.txt`) hanya dibuat bila proses `cloudflared` mati, atau tunnel benar-benar putus (Cloudflare membalas 530/error 1033, atau `cloudflared` tanpa koneksi) **terus-menerus selama `TUNNEL_DOWN_MIN` menit** (bawaan 5). Tidak dihitung sebagai putus: pemeriksaan yang gagal saat server sendiri sedang tertahan (watchdog), saat server lokal tidak menjawab, 502/503/504 selagi `cloudflared` masih tersambung (server lambat, bukan tunnel), dan gangguan jaringan PC ini sendiri. Dulu 3× 502 atau 6× timeout berturut-turut sudah cukup untuk mengganti link — itulah penyebab link berganti beberapa kali selama 10 jam berjalan.
- Link quick tunnel gratis tetap bisa berganti bila Cloudflare sendiri mengakhiri tunnel itu atau program dihentikan lalu dijalankan ulang (restart otomatis oleh penjaga TIDAK mengganti link). Untuk link yang **tidak pernah** berganti: named tunnel (akun Cloudflare gratis + domain sendiri) dan isi `PUBLIC_URL`.
- Bila server lokal yang tidak menjawab, link tidak diganti (masalahnya bukan tunnel).

### "502 Bad gateway / Host Error" sesekali lalu normal lagi (sudah diperbaiki)
Penyebab utama: **balapan keep-alive**. `cloudflared` menyimpan koneksi ke server lokal hingga 90 dtk untuk dipakai ulang, sedangkan uvicorn (bawaan) menutup koneksi diam setelah 5 dtk. Bila Cloudflare memakai koneksi tepat saat server menutupnya, browser mendapat 502 sesaat lalu normal lagi. Kini server membiarkan koneksi diam terbuka 120 dtk (`KEEPALIVE_SEC`, min. 30) → lebih lama dari batas `cloudflared`, sehingga koneksi tidak pernah diputus dari sisi server.
- **Aset web dikompres sekali saja**: dulu setiap kunjungan baru membuat server mengompres ulang echarts (1 MB), peta dunia (0,7 MB), dsb. dengan gzip level 9 **di event loop** (±350 ms per kunjungan, selama itu permintaan lain ikut antre). Kini hasil gzip dihitung sekali di thread saat start, disimpan di memori, dan dipakai ulang (otomatis dihitung ulang bila berkas berubah). Uji: 10 kunjungan baru serentak, `/healthz` tetap median 2,7 ms. Respons API memakai gzip level 6 (hampir sama kecil, 2–3× lebih cepat).
- Yang **tidak** bisa diperbaiki dari kode: *quick tunnel* gratis (`*.trycloudflare.com`) tidak punya jaminan uptime dan kadang diputus/dibatasi Cloudflare (pengawas tunnel akan membuat link baru otomatis). Untuk akses yang paling stabil & cepat gunakan **named tunnel** (akun Cloudflare gratis + domain sendiri) dan isi `PUBLIC_URL`. Waktu PING 300–500 ms di panel adalah jarak jaringan lewat Cloudflare, bukan waktu kerja server (server menjawab dalam beberapa milidetik).
- Bila 502 masih muncul, lihat jendela terminal: baris `[watchdog] server tertahan …` menunjukkan bagian kode yang menahan server; baris `[tunnel] …` menunjukkan tunnel yang dibuat ulang.

### Belasan sumber "ConnectTimeout" bersamaan (BBC, Al Jazeera, FRED, CoinDesk, ...) — sudah diperbaiki
Sumbernya sehat; yang antre adalah **resolusi DNS** di komputer server. httpx mencari alamat setiap host baru lewat thread pool bawaan Python, yang juga dipakai unduhan yfinance dan jalur TLS Chrome (curl_cffi) — masing-masing bisa menahan satu thread hingga 25 dtk. Di RDP 2 core pool itu hanya 6 thread: begitu 6 unduhan panjang berjalan, DNS ikut antre dan batas connect 10 dtk habis sebelum koneksi dimulai. Uji: pool 6 thread penuh → DNS `localhost` pun gagal dalam 10 dtk; sesudah perbaikan → 0 dtk.
- Pool bawaan diperbesar ke 64 thread (`IO_THREADS`) dan panggilan jaringan sinkron yang lama (yfinance, curl_cffi, Web Push) memakai pool sendiri (`NET_THREADS`, bawaan 16) — `terminal/threads.py`.
- FRED `A191RL1Q225SBP` (404 berulang, "dinonaktifkan sementara") adalah salah ketik: seri PDB riil AS QoQ yang benar `A191RL1Q225SBEA`.
- GDELT GEO API (`api.gdeltproject.org/api/v2/geo/geo`) kini 404 permanen → diganti **file ekspor resmi GDELT 2.0** tiap 15 menit (`data.gdeltproject.org`): event konflik berkoordinat (protes, postur militer, serangan, pertempuran), lokasi setingkat negara dibuang, dijumlah 24 jam. Data GDELT dikodekan mesin dan berisik, jadi sumbangannya ke skor negara dibatasi (GDELT saja paling tinggi "ELEVATED"; HIGH/CRITICAL tetap dari berita).

### `[watchdog] … importlib _path_stat <- httpcore … current_async_library`, `shocks.py classify`, `annual.py _imf_parse` — sudah diperbaiki
Dari log RDP 10 jam (versi sebelum perbaikan thread di bawah):
- **httpcore mengimpor `sniffio` di setiap operasi koneksi**, tetapi anyio versi baru tidak lagi memasangnya. Impor yang gagal
  tidak di-cache Python, sehingga setiap kali seluruh folder `sys.path` dicari ulang di disk (di Windows + antivirus lambat;
  terlihat sebagai `importlib … _path_join/_path_stat` 23–27 dtk). Kini kegagalan itu dicatat sekali saat start → seketika
  (uji: 19,5 µs → 0,7 µs per panggilan, ±4 panggilan per permintaan HTTP; di Windows selisihnya jauh lebih besar).
- Klasifikasi kejadian mendadak (shock) + pencarian lokasinya, pemindaian berita siber, penguraian data IMF dan CSV suku
  bunga BIS dulu berjalan di event loop; kini di jalur komputasi/parse.
- Jalankan ulang dengan paket terbaru: baris watchdog kini juga menyebut `thread sibuk: …` (thread lain yang memakan CPU
  saat server tertahan) — bila masih ada yang tertahan, kirimkan baris lengkapnya.

### `[watchdog] server tertahan 20–29 dtk` di `futures/thread.py submit` / `threading.py wait <- getaddrinfo` — sudah diperbaiki
Dari log RDP (Python 3.11, Windows): event loop **menunggu thread baru dibuat**. `ThreadPoolExecutor` membuat thread
saat dibutuhkan, di dalam `submit()`, sambil memegang kunci global modulnya lalu menunggu thread itu mulai; thread baru
butuh GIL untuk mulai, dan saat preload tahap 2 membuat CPU sibuk itu bisa puluhan detik. Selama itu setiap `submit()`
di proses — termasuk DNS (`getaddrinfo`), `to_thread`, dan parser dari event loop — ikut menunggu. Pemicu terbesar:
`yfinance.download(threads=True)` membuat **pool baru di setiap panggilan**. Uji (2 core, 12 thread pengurai JSON):
submit dari event loop terlama **4,5 dtk → 0 ms** bila thread sudah dibuat. Perbaikan (`terminal/threads.py`):
- **Semua pool dibuat lengkap saat start** (io 64, net 16, yf 6, cpu 1, parse 2; ±20 ms) — sesudahnya tidak ada thread
  yang dibuat saat server sibuk. `PRESTART_THREADS=0` mematikannya.
- **yfinance tanpa thread sendiri**: simbol dibagi beberapa kelompok dan diunduh paralel di pool `yf` bersama
  (`YF_THREADS`, bawaan 6), tiap panggilan `threads=False`.
- **Pekerja anyio** (dipakai Starlette untuk berkas statis) dibuat 8 saat start dan tidak dibuang setelah 10 dtk
  menganggur (`ANYIO_THREADS`) — dulu setiap kunjungan sesudah sepi membuat thread baru dari thread event loop.
- **Windows**: thread event loop berprioritas "di atas normal" sehingga OS menjadwalkannya lebih dulu begitu GIL
  dilepas (`MAIN_THREAD_BOOST=0` mematikannya).
- **Pekerjaan latar mengalah**: sesudah server tertahan, preload tahap 2 dan pembaruan otomatis menunggu sampai
  3 dtk tenang (paling lama 20 dtk) sebelum menambah pekerjaan baru.
- **Watchdog menyebut tersangka**: baris log kini ditambah thread lain yang sedang menjalankan kode selama macet, mis.
  `[watchdog] server tertahan 3.1 dtk - … | thread sibuk: net …/yfinance/… (12), parse providers/news.py:… (4)`.
  Bila masih ada yang tertahan, kirimkan baris ini — bagian "thread sibuk" menunjukkan penyebabnya.

### `[watchdog] server tertahan 10–19 dtk` (`_poll`, `country_at`) dan `geo/overview 41 dtk` — sudah diperbaiki
Penyebabnya bukan satu baris kode yang lambat, tetapi **perebutan GIL**: thread event loop (yang melayani website) harus
bergantian dengan semua thread Python lain. Sejak pool bawaan diperbesar ke 64 thread (perbaikan DNS di atas), puluhan
parser berita RSS/CSV/JSON bisa berjalan **bersamaan** saat preload, dan event loop kalah antre — terlihat sebagai
`asyncio/windows_events.py _poll` (menunggu GIL) atau tertahan di tengah kode biasa (`geo.py country_at`). Perbaikan:
- **Jalur PARSE terbatas** (`cpu.parse`, bawaan 2 thread, `PARSE_THREADS`): semua parser umpan (berita, X/Telegram/Bluesky,
  GDELT, FRED, yield bank sentral, GPR, Polymarket, siber) lewat jalur ini; pool 64 thread tetap untuk I/O (DNS, database).
  Uji data nyata (60 umpan RSS asli diurai serentak, CPU dibatasi 2 core seperti VPS RDP): jeda event loop terburuk
  **952–1.139 ms → 84–200 ms**, median 15 → 5 ms, waktu total sama (±8 dtk).
- `geo.country_at` di-memo per sel 0,01° (event & titik panas GDELT berulang di koordinat sama; satu pencarian baru memindai
  1.428 poligon dunia). Skor risiko per negara (`risk_map`) serta jumlah pesawat militer per negara dihitung di jalur
  komputasi, bukan di event loop. Penyaringan arsip COT CFTC (pandas) juga dipindah dari event loop.
- **GC**: 4 menit setelah start, objek jangka panjang (modul, peta dunia, cache awal) dibekukan (`gc.freeze`) sehingga koleksi
  generasi tua berikutnya tidak menelusurinya lagi (tanda di watchdog: `_weakrefset.py _remove` di tengah kode biasa).
- `supply/overview [cc=EU]` "kosong": jawaban kosong sesaat dari OEC (kueri EU 20 anggota paling berat) dulu tersimpan
  sehari di cache permanen. Kini jawaban kosong tidak disimpan dan dicoba lagi; hasil kosong lama di database diabaikan.
- Garis kuning tipis di atas layar (indikator jaringan yang berkedip setiap pembaruan latar) **dihapus**; status memuat tetap
  terlihat di panel masing-masing.
- THINKING → peta agent: bola biru/kuning yang kadang diam di kiri atas peta (animasi SVG `<animateMotion>` dengan `<mpath>`
  salah namespace & waktu mulai dihitung dari awal halaman) diganti animasi JS di sepanjang kabel; bola tidak terlihat
  sebelum waktunya dan dihapus begitu sampai.

### Server macet / "Host Error" / banyak "sumber bermasalah" sekaligus (sudah diperbaiki)
Gejala: website lambat (PING detik-an), Cloudflare menampilkan **Host Error** padahal terminal jalan, dan tiba-tiba belasan sumber gagal bersamaan dengan `ConnectTimeout` / `PoolTimeout`. Penyebabnya bukan sumbernya, melainkan server yang **macet**: semua baca/tulis database memakai satu kunci; bila satu tulis besar (atau proses agent lain) sedang menulis, setiap baca dari server ikut menunggu (hingga 30 dtk), sehingga semua koneksi yang sedang berjalan habis waktunya bersamaan. Perbaikan:
- **Baca database tanpa kunci** (koneksi baca per thread, mode WAL): baca tidak pernah menunggu tulis; tulis besar dipecah per 300 baris.
- Parsing CSV besar (SNB, BoE, RBA, MOF, FRED, GPR) dipindah ke thread — dulu satu CSV SNB menahan server 2,7–3,8 dtk.
- Satu terminal (lihat di atas): tidak ada lagi 7 proses yang berebut database.
- **Watchdog**: bila server tertahan > 1 dtk, log menulis lokasinya, mis. `[watchdog] server tertahan 4.2 dtk - providers/yields.py:162 parse_snb_csv ...` (ringkasan juga di `/api/health`). Ambang: `WATCHDOG_SEC` (bawaan 1; 0 = mati).
- **Kegagalan lokal tidak dihitung sebagai sumber bermasalah**: `PoolTimeout` dan timeout yang terjadi saat server sempat macet dicatat terpisah (bukan "Perlu perhatian"). Sumber baru dihitung bila gagal **2× berturut-turut** tanpa berhasil; gagal sekali tampil di bagian "Gagal sekali (dicoba ulang otomatis)".
- Hasil watchdog di Windows/RDP (sudah diperbaiki): status agent ditulis ke DB dari event loop (2,9–7,6 dtk) → kini oleh thread latar; katalis berita dihitung ulang di event loop (5,4 dtk) → disimpan sampai feed berubah & dihitung di thread; jalur TLS Chrome (`curl_cffi` AsyncSession) memproses soket di event loop (hingga 34 dtk) → kini sesi sinkron di thread; kompresi websocket dimatikan.
- **Satu jalur komputasi**: analisa sinyal, model likuidasi, backfill, dan katalis berjalan di SATU thread pekerja (`terminal/cpu.py`) sehingga event loop tidak antre GIL di belakang banyak thread berat; jeda tukar GIL 2 ms. Saat start, analisa sinyal & backfill heatmap menunggu preload selesai (tidak berebut CPU).
- **AI lokal (Ollama)** memakai paling banyak setengah core (`OLLAMA_THREADS`) dan, bila dinyalakan terminal, berprioritas di bawah normal — AI tidak lagi merebut CPU dari website/tunnel.
- **Sumber yang diblokir DNS** (mis. `gamma-api.polymarket.com`: "All connection attempts failed"): alamat asli dicari lewat DNS-over-HTTPS (Cloudflare/Google) lalu disambung ke IP itu dengan verifikasi sertifikat TLS tetap atas nama host aslinya (status: "via DoH").
- Gagal membuat tunnel (mis. batas permintaan Cloudflare) → dicoba lagi dengan jeda bertahap 5 dtk → 2 mnt; 2× gagal berturut-turut → protokol berganti `http2` ↔ `quic`.
- `cloudflared` dari `bin\` paket dipakai lebih dulu, baru yang ada di PATH.
- Port sudah dipakai (server lama masih jalan) → pesan jelas, bukan crash diam-diam.
- `SERVER_PANEL=0` di `.env` mengembalikan tampilan log biasa (banner gaya lama).

Linux/macOS: `./install.sh` lalu `./start.sh`. Hanya memeriksa tanpa memasang: `python tools/installer.py --check`.
Alamat Cloudflare gratis **berganti bila program dihentikan (Ctrl+C 2× / jendela ditutup) lalu dijalankan ulang**; restart otomatis oleh penjaga tetap memakai link yang sama (isi `PUBLIC_URL` bila memakai named tunnel/domain sendiri).

## Tampilan & alat (berlaku di semua menu)
Tema **"instrument panel"**: graphite gelap, aksen amber, angka memakai huruf mono bertabel (IBM Plex Mono) dan label memakai IBM Plex Sans Condensed. Font dibundel di `terminal/web/vendor/fonts` (lisensi OFL, ±125 KB) — tidak memuat CDN, jadi tetap tampil di RDP/VPS tanpa akses Google Fonts. Warna grafik semua menu ikut tema (hijau-teal = naik, coral = turun, amber = aksen).
- **Sidebar berikon & berkelompok** (Overview, Trading, Markets, Macro, Intelligence). Di desktop melebar saat disorot (label terlihat) tanpa menggeser konten; di ponsel menjadi laci menu dengan label.
- **Command palette** — tekan **Ctrl+K** (Mac: ⌘K) atau **/**, atau klik kotak cari: lompat ke menu mana pun, cari simbol (harga & % hari ini langsung terlihat, ★ untuk watchlist), cari berita, atau jalankan alat. Navigasi ↑ ↓ Enter, tutup Esc.
- **Watchlist & price alert** (ikon ★ di bar atas): simbol pilihan dengan sparkline, harga diperbarui tiap 60 dtk. Ikon lonceng memasang alert harga; arah ditentukan otomatis (di atas harga sekarang = tembus ke atas, di bawah = tembus ke bawah). Alert terpicu → notifikasi di layar + notifikasi browser (bila diizinkan). Disimpan **per browser** (tidak memengaruhi pengguna lain) dan aktif selama tab terminal terbuka.
- **Kalkulator ukuran posisi** (ikon kalkulator di bar atas): saldo + **mata uang akun** (USD, IDR, EUR, GBP, JPY, AUD, CAD, CHF, SGD), risiko %, entry, stop loss, take profit opsional → lot, lot sebelum dibulatkan, jarak SL (pip untuk FX, emas, perak, minyak; poin untuk indeks), nilai per pip/poin, ukuran posisi dalam satuannya (oz, barel, bushel, …), rugi bila kena SL, profit di TP & rasio R. Lot dibulatkan **ke bawah** ke 0,01 sehingga risiko nyata tidak pernah melebihi batas; bila hasilnya < 0,01 lot ditampilkan berapa rugi dengan lot minimum 0,01 (dulu tampil "0 unit / rugi $0.00").
  - Mata uang kuotasi **otomatis dari instrumen** (tidak bisa diisi sembarang lagi, mis. IDR untuk Gold): pair FX = 3 huruf terakhir; indeks = mata uang bursanya (Nikkei225 JPY, SSEC/CSI300/CSI1000 CNY, KOSPI KRW, TWII TWD, SENSEX/NIFTY50 INR, HK50 HKD, BOVESPA BRL, STI SGD, DAX/CAC/EU50/AEX/IBEX EUR, FTSE GBP, …). Kurs dari harga FX terkini; HKD/KRW/TWD/BRL dari endpoint `tools/fx` (Yahoo, gratis).
  - Ukuran kontrak bawaan per instrumen (bisa diubah sesuai broker): FX 100.000; Gold 100 oz; Silver 5.000 oz; Platinum 50 oz; Palladium 100 oz; Copper 25.000 lb; WTI/Brent 1.000 barel; Natural Gas 10.000 MMBtu; Gasoline/Heating Oil 42.000 galon; Corn/Wheat/Soybeans 5.000 bushel; Coffee 37.500 lb; Cotton 50.000 lb; Sugar 112.000 lb (harga ketujuh komoditas pertanian itu dalam **sen** di Yahoo/CME → 1,0 harga = 0,01 USD); Cocoa 10 ton; Aluminium 25 ton; USD Index 1.000; indeks & kripto 1.
  - Peringatan: risiko > 5% saldo, jarak SL > 20% dari entry, entry jauh (> 30%) dari harga sekarang, ukuran kontrak berbeda > 10× dari bawaan. Risiko > 100% ditolak.
- Ticker atas bisa diklik (membuka simbol di MARKET); jam sesi NY/London/Tokyo menyala saat sesi buka; PING berwarna (hijau < 250 ms, oranye < 800 ms, merah).
- Sisa item Polymarket lama di feed berita & snapshot dibersihkan otomatis saat start (Polymarket kini hanya data pendukung bot).

### DASHBOARD FULLSCREEN (satu layar, tanpa scroll)
Di desktop (lebar ≥ 1100 px, tinggi ≥ 600 px) seluruh dashboard **memenuhi satu layar** tanpa scroll halaman:
```
[ Notifikasi (ringkas) ...................... LIVE: TV · CAM · TV+CAM ... ⛶ LAYAR PENUH ]
[ LIVE NEWS TV | LIVE CAM (webcam hotspot) | Global Monitor (globe) | Live Feed          ]
[ Market Overview | COT Positions | Upcoming Macro Events | Latest Catalysts            ]
[ Commodities     | Bond Yields   | GPR Index             | Macro Regime                ]
```
- **LIVE: TV · CAM · TV+CAM** memilih isi baris atas: hanya Live News TV (1 / 2 / 4 layar), hanya Live Cam (1 / 2 / 4 layar), atau keduanya berdampingan (**TV+CAM**, bawaan; LIVE NEWS TV tetap 4 layar 2×2 + LIVE CAM maks. 2 layar bertumpuk di sampingnya). Dinding yang tidak dipilih tidak memutar video (hemat kuota). Pilihan disimpan per browser.
- Panel data dibuat lebih ringkas (huruf & baris lebih rapat); isi panel yang panjang bisa digulir di dalam panelnya.
- Tombol **LAYAR PENUH** menyembunyikan bilah browser (Fullscreen API; keluar dengan Esc).
- **Bar atas** (khusus DASHBOARD): tombol berlogo pizza **PENTAGON PIZZA INDEX** (rasio + level + hipotesis lembur, atau **DOUGHCON** resmi saat sumber belum punya angka live; klik = penjelasan & detail). Lihat no. 18 & 23 di atas.
- Tablet: 2 kolom bertumpuk; ponsel: 1 kolom (scroll biasa).

### LIVE NEWS TV (DASHBOARD) — siaran berita ekonomi YouTube, GRATIS tanpa API key
- **Channel bawaan** (berita ekonomi/bisnis besar): Bloomberg Television, Yahoo Finance, CNBC Television, CNBC Indonesia, Reuters, CNBC-TV18, Sky News, DW News, Al Jazeera English, FRANCE 24, The Wall Street Journal, Financial Times. Empat layar pertama: Bloomberg, Yahoo Finance, CNBC, CNBC Indonesia.
- **Cara kerja gratis**: server membuka halaman publik `youtube.com/channel/<id>/live` (atau `/@handle/live`) → bila channel sedang LIVE didapat ID video siarannya; bila tidak live dipakai **video terbaru** dari RSS publik channel (`youtube.com/feeds/videos.xml`). Dicek tiap 15 menit (`LIVETV_TTL`), disimpan di snapshot (`/api/livetv`). Pemutar = embed resmi YouTube + IFrame Player API.
- **1 / 2 / 4 layar** sekaligus. Klik judul layar untuk memilihnya, lalu **CHANNEL ▾** → klik channel untuk menampilkannya di layar itu. Titik merah = LIVE, abu = video terbaru.
- **Audio**: tombol **AUDIO MATI / AUDIO NYALA** (bisukan / nyalakan) + slider volume. Hanya **satu layar yang bersuara** (ikon speaker di tiap layar memindahkan suara) sehingga suara tidak bertabrakan. Video mulai dalam keadaan bisu (aturan autoplay browser); suara menyala setelah ada klik.
- **Ducking otomatis**: saat notifikasi masuk dan **dibacakan** (pusat notifikasi aktif), suara live news **mengecil** (bawaan 20% dari volume, pilihan *Notif: diam/10%/20%/35%*), muncul lencana **↓ NOTIFIKASI**, lalu volume kembali normal setelah bacaan selesai.
- Siaran yang **tidak boleh diputar di luar YouTube** (kode 101/150) → otomatis video terbaru channel itu; bila tidak ada cadangan muncul tombol **Tonton di YouTube ↗**.
- **Channel/video sendiri**: tempel URL YouTube, `@handle`, ID channel `UC…`, atau URL video di kolom *Tambah* (disimpan per browser). Server hanya mengambil URL `www.youtube.com` yang tervalidasi. Admin dapat menambah channel untuk semua pengguna lewat `.env`: `LIVETV_EXTRA=Nama|UCxxxxxxxx, Nama Lain|@handle`.
- **Sembunyikan** menghentikan semua pemutar (hemat kuota internet); pindah menu juga menghentikan pemutar.

### LIVE TV & WEBCAM (menu baru) — webcam publik dunia + TV berita 24 jam, GRATIS tanpa API key
```
[ LIVE CAM · HOTSPOT (1 / 2 / 4, AUTO ON/OFF, KAMERA ▾) | LIVE NEWS TV (1 / 2 / 4, CHANNEL ▾)              ]
[ Market Hotspot Index (24 zona) | Zona: skor, komponen, dampak, aset, TV zona, berita | Katalog Live (WEBCAM / TV DUNIA) ]
```
- **Satu layar tanpa scroll**: lebar kedua dinding dihitung dari tinggi baris sehingga tiap layar mendekati 16:9 (susunan 2×2 / 4×1 / 1×4 dipilih otomatis). Tautan `#live/<zona>` (mis. `#live/hormuz`) langsung membuka webcam zona itu.
- **Katalog webcam**: **493 titik di 201 negara**, 6 wilayah (Asia, Timur Tengah, Eropa, Afrika, Amerika, Oseania); tiap negara minimal satu titik. 24 zona penting pasar (Selat Hormuz & Teluk, Laut Merah/Suez, Bosporus, Malaka, Panama, Selat Taiwan, Laut China Selatan, Baltik, Ukraina, …) masing-masing punya 2–8 titik di sekitarnya.
- **Cara kerja gratis** (dimuat hanya saat titik itu ditampilkan): (1) video katalog dicek lewat halaman publik YouTube: masih LIVE dan boleh diputar di website lain? (2) bila tidak, pencarian YouTube dengan filter *Live* "<tempat> <negara> live cam" → siaran webcam yang live sekarang (judul berita/game/musik disaring). Hasil di-cache **30 menit per tempat** (`LIVECAM_TTL`), maks. 1 permintaan YouTube bersamaan dengan jeda. (3) Opsional `WINDY_API_KEY` di `.env` → webcam Windy di sekitar titik (pelengkap tempat tanpa siaran YouTube); tanpa kunci fitur ini mati tanpa error. Server hanya memakai ID katalog / ID video tervalidasi (regex), tidak pernah URL bebas. Titik yang sedang tidak punya siaran live ditandai dan dilewati AUTO.
- **AUTO (bawaan ON)**: layar diisi webcam zona panas di Market Hotspot Index, **terpanas lebih dulu**: putaran pertama satu webcam per zona panas (urut skor); layar tambahan hanya untuk zona yang skornya ≥ 50% zona teratas; sisa layar = titik strategis bawaan. **Histeresis**: webcam yang sedang tampil dipertahankan selama zonanya masih termasuk zona teratas dengan ambang lebih rendah (skor ≥ 10), jadi tidak berganti-ganti karena skor naik-turun tipis. Berita CRITICAL baru (stream realtime) memicu pemeriksaan segera.
- **Pilih sendiri**: klik judul layar → **KAMERA ▾** → tab **HOTSPOT** (zona panas & titik-titiknya) atau **SEMUA NEGARA** (per wilayah, cari tempat/negara; ketik nama tempat mana pun → baris **Cari live cam "…"** untuk tempat di luar katalog) atau **CCTV RESMI** (11 operator resmi, per sumber + cari jalan/kota) → kamera tampil di layar itu dan **dipin** (AUTO otomatis OFF). Tombol **AUTO** menyalakan lagi (pin dilepas). Pilihan, jumlah layar & AUTO disimpan per browser, terpisah untuk DASHBOARD, GEOPOLITICAL RISK dan menu LIVE.
- **Market Hotspot Index** (0–100 per zona; hanya data yang sudah terbit, jendela mundur 24 jam — tanpa data masa depan): **KEJADIAN** 0–45 (kejadian mendadak di zona: rudal, kapal diserang, selat ditutup, … + gempa signifikan USGS; bobot = keparahan × jumlah sumber × peluruhan), **BERITA** 0–30 (judul yang menyebut zona; CRITICAL ×3, HIGH ×2, sumber tier-1 ×1,25, paruh-hidup 3 jam), **TREN** 0–10 (lonjakan sebutan 2 jam terakhir vs 22 jam sebelumnya), **CHOKE** 0–10 (level choke point dari GEOPOLITICAL RISK), **NEGARA** 0–5 (risk map negara), STRATEGIS 0–3 (pemecah seri saat tenang). Level: ≥ 60 CRITICAL, ≥ 35 HIGH, ≥ 15 ELEVATED.
- **Panel Zona**: skor & level, jumlah berita 2 jam / 24 jam, ▲ TREN, komponen skor, **DAMPAK KEJADIAN** (arah aset dari kejadian mendadak), **ASET DIPANTAU** (klik = buka aset), **TV ZONA** (klik = putar di Live News TV), berita pemicu; tombol **▶ WEBCAM ZONA** / **AUTO**.
- **TV DUNIA**: 146 channel berita 24 jam dari 47 negara (6 wilayah) + 12 channel ekonomi bawaan, di **CHANNEL ▾ → KATALOG TV DUNIA** (dashboard & menu LIVE) atau tab **TV DUNIA** di Katalog Live: filter wilayah, cari nama/negara/bahasa, **BISNIS** saja. Klik = channel diperiksa lalu diputar di layar TV yang terpilih. Status live dicek bertahap di latar belakang (`LIVETV_WORLD_TTL`, bawaan 2700 dtk) supaya tidak membanjiri YouTube.
- **Penanda zona di menu lain**: chip berwarna level muncul pada berita yang menyebut zona panas (≥ ELEVATED) — Live Feed dashboard, SQUAWK, feed GEOPOLITICAL RISK (Risk & Maritime), kartu SIGNAL (pair yang terkena kejadian mendadak), THINKING (baris *Hotspot pasar*). Klik chip = webcam zona itu (di panel Live Cam pada menu yang sama bila ada; selain itu membuka menu LIVE). Agent BERITA mencatat di log THINKING saat zona naik/turun level (mis. *HOTSPOT Selat Hormuz: ELEVATED -> HIGH (skor 41) · … · webcam AUTO mengikuti zona ini*).
- **GEOPOLITICAL RISK**: panel **Live Cam · Hotspot** di atas feed kanan (klik label zona di layar webcam → globe terbang ke zona itu); layer Risk menampilkan cincin zona hotspot dan **gempa signifikan USGS 24 jam** (M ≥ 5,5; warna = tingkat, cincin berdenyut bila CRITICAL; tooltip: magnitudo, kedalaman, PAGER USGS, peringatan tsunami). Feed Risk punya kotak **GEMPA SIGNIFIKAN · USGS 24 JAM** (maks. 4 gempa, tautan ke halaman USGS). Klik zona/gempa = webcam zona itu.
- **Batas penting**: hotspot & gempa **hanya konteks** (tampilan, AUTO webcam, log THINKING) dan **tidak mengubah keputusan sinyal** — tanpa bukti uji replay, menambah filter dari skor ini berisiko menurunkan win rate. Tingkat gempa: PAGER oranye/merah → CRITICAL, kuning → HIGH (CRITICAL bila M ≥ 7), hijau atau sangat dalam (> 300 km) diabaikan kecuali M ≥ 7; tanpa PAGER: M ≥ 7 CRITICAL, M ≥ 6 HIGH. Gempa hanya dihitung di **satu** zona terdekat.

### GPR Index: data resmi + tanggalnya + GPR LIVE (realtime dari berita)
- **Resmi (AI-GPR, Iacoviello)** adalah indeks **harian** yang dihitung dari artikel koran dan dirilis **dengan jeda** — bukan data realtime. Sebelumnya tanggal data tidak ditampilkan dan nilai lama di cache permanen bisa tampil berminggu-minggu bila pengambilan gagal. Kini: panel menampilkan **"Resmi AI-GPR · per <tanggal> (N hari lalu)"**, lencana **TERLAMBAT** bila > 7 hari, sumber dicek ulang **tiap jam** (dulu 6 jam), dan kolom CSV dipilih dengan validasi (nama mengandung *gpr*, bukan komponen act/threat/rata-rata/jumlah artikel, nilai wajar; tanggal ISO atau YYYYMMDD; baris masa depan dibuang). Kolom yang tidak dikenali → error jelas (bukan menampilkan seri yang salah). `python -m terminal.selfcheck` menampilkan tanggal, umur & kolom yang dipakai.
- **GPR LIVE (estimasi realtime)**: porsi berita **geopolitik** (perang, militer, rudal, nuklir, teror, invasi, gencatan senjata, … — frasa ekonomi seperti *trade war* tidak dihitung) dalam **24 jam terakhir** dari 110 feed terminal. Dikalibrasi ke skala GPR resmi dengan **regresi harian** (porsi berita vs GPR resmi di hari yang sama, ≥ 20 hari, r ≥ 0,2); bila riwayat belum cukup dipakai rasio terhadap rata-rata 30 hari. Butuh ≥ 40 berita/24 jam; hanya berita yang sudah terbit (tanpa data masa depan). Diperbarui tiap 10 menit. Ditandai jelas sebagai estimasi (bukan angka resmi).
- **Bot**: driver fundamental *GPR* memakai nilai resmi bila segar (≤ 7 hari); bila resmi terlambat memakai **GPR LIVE**; bila keduanya tidak ada, driver GPR tidak dipakai (tidak lagi memakai data basi).

### DASHBOARD: globe 4 layer, regime per negara, kalender "HIGH saja"
- **Global Monitor** (pengganti peta datar Global Maritime): globe 3D yang **sama** dengan menu GEOPOLITICAL RISK (komponen bersama `T.geoGlobe`), dengan pemilih layer **Risk · Maritime · Airplane · Cyber**, legenda ringkas (klik untuk membuka) dan tautan *Menu Geo ↗*. Pilihan layer dashboard terpisah dari pilihan di menu Geo Risk. Data kapal tidak lagi ikut di payload dashboard (lebih ringan); tiap layer mengambil datanya sendiri.
- **Macro Regime**: tombol negara US · CN · EU · JP · GB · CA · AU · ID · CH · NZ (warna tombol = regime negara itu); klik untuk melihat regime, growth/inflasi dan key drivers negara tersebut (`/api/macro/regime?cc=`).
- **Upcoming Macro Events**: tombol **HIGH saja** di kiri atas panel menampilkan hanya rilis berdampak TINGGI terdekat (server mengirim daftar HIGH terpisah, sehingga tetap terisi walau 14 rilis terdekat semuanya LOW).
- Pilihan regime negara & tombol HIGH saja disimpan per browser.

### Notifikasi: SATU pusat untuk semua update (tombol di DASHBOARD)
Semua pengaturan notifikasi ada di **DASHBOARD → Aktifkan notifikasi / Atur** (pengaturan bunyi & bacaan di tab SQUAWK sudah dihapus dan pindah ke sini). Tiap notifikasi: **kartu berwarna → nada → isinya dibacakan** (Web Speech bawaan browser; bahasa Indonesia, headline berbahasa Inggris dibacakan dengan suara Inggris). Log informasi (log bot, status sumber) tidak pernah dinotifikasi.

| Jenis | Kapan | Tingkat / warna |
|---|---|---|
| **Berita penting** | berita kritis (perang/serangan/krisis) & HIGH dari sumber tier-1, ≤ 20 menit | kritis merah · high kuning |
| **Headline cepat (Squawk)** | tiap headline baru Walter Bloomberg, FinancialJuice, Bloomberg, kabar kilat | kritis merah · penting/FLASH kuning · biasa biru |
| **Kalender ekonomi** | 15 menit sebelum rilis, lalu saat angka actual keluar: "Rilis CPI, Amerika Serikat: 3,3 persen, di atas perkiraan. Perkiraan 3,1 persen…" (negara terminal; di jam rilis angka diambil langsung dari sumber **tiap 3 dtk** — lihat *Berita realtime*; USDA/lelang tidak ikut) | dampak tinggi merah · sedang kuning |
| **Suku bunga bank sentral** | suku bunga kebijakan berubah: "Bank Indonesia menurunkan suku bunga dari 6 persen ke 5,75 persen" | merah |
| **Yield & kurva obligasi** | yield 10Y bergerak ≥ 10 bp sejak notifikasi terakhir negara itu ("naik dari 4,91 ke 5,03 persen, 12 basis poin"); kurva 2s10s berubah ≥ 15 bp atau berbalik (inverted ↔ normal) | kuning · ≥ 25 bp / berbalik merah |
| **Sinyal** | order LIMIT baru, order terisi, posisi selesai (TP/SL/batal) | baru/terisi merah · untung hijau · rugi merah · batal biru |
| **Likuiditas heatmap** | harga menyapu *Key Liquidation Level* besar di HEATMAP | merah |
| **Price alert (watchlist)** | alert harga yang Anda pasang tersentuh | kuning |

- **Per pengguna**: pengaturan milik *akun yang login + browser/perangkat itu*. Pengguna yang tidak mengaktifkan tidak dikirimi apa pun (tidak ada kartu, suara, maupun notifikasi Chrome); mengubah pengaturan tidak memengaruhi pengguna lain. Admin dan user di browser yang sama pun punya pengaturan sendiri-sendiri; langganan Chrome browser itu otomatis mengikuti akun yang sedang login. Pengiriman Chrome juga menghormati jenis & tingkat minimal pilihan masing-masing. (Semua pemegang kunci USER berbagi peran yang sama, jadi "pengguna" dibedakan per browser/perangkat.)
- Pengaturan: pilih jenis, **tingkat minimal** (semua / sedang & tinggi / tinggi saja), bunyi, bacakan, kecepatan bacaan, tetap dibacakan saat tab di belakang. Tombol **Uji (4 tingkat)** memutar contoh merah, kuning, biru, hijau.
- Bacaan berurutan (antrean) sehingga tidak saling menimpa; bila menumpuk lebih dari 6, yang tingkatnya paling rendah diringkas ("ada N notifikasi lain") — kartunya tetap tampil.
- Browser menahan suara sampai ada klik pertama di halaman: bila notifikasi masuk sebelum itu, muncul petunjuk "Klik di mana saja untuk menyalakan suara notifikasi".
- Pengamatan pertama kalender/suku bunga/yield sesudah server menyala hanya menjadi acuan (restart tidak mengirim ulang); acuan disimpan di database.
- **Website di tab lain / diminimalkan / ditutup** → **notifikasi Chrome** (Web Push lewat service worker `/sw.js`; klik → membuka menu terkait). Bekerja selama Chrome berjalan, termasuk di HP Android.
- **Per browser**: pengaturan & izin milik browser yang mengaktifkan; pengguna/perangkat lain tidak ikut aktif. Tombol *Kirim notifikasi uji* hanya mengirim ke browser itu.
- Syarat Web Push: website dibuka lewat **https** (alamat Cloudflare Tunnel) atau localhost, dan paket `pywebpush` (dipasang otomatis dari `requirements.txt`). Tanpa itu, notifikasi tetap berbunyi & muncul selama website terbuka.
- Kunci VAPID dibuat sekali di `data/webpush_vapid.json`; status pengiriman (jumlah pelanggan per jenis, terkirim/gagal) ada di `/api/health` (admin).

### SQUAWK: berita tercepat (Walter Bloomberg, FinancialJuice, Bloomberg)
Menu **MARKET INTELLIGENCE → ⚡ Squawk** menampilkan arus headline tercepat, urut saat pertama kali terlihat oleh terminal:
| Sumber | Jalur | Jeda | Akun / key |
|---|---|---|---|
| **Walter Bloomberg — GRATIS** | Telegram `@Walter_Bloomberg` (halaman publik `t.me/s/`, channel **pihak ketiga** yang memposting ulang headline Walter; jedanya terhadap X tidak diketahui) + Bluesky resmi `walterbloomberg.bsky.social` (API publik; akun jarang aktif) | Telegram **10 dtk** (`TG_FAST_SEC`), Bluesky **push ±1 dtk** (Jetstream) | tidak perlu (`TG_CHANNELS`, `BSKY_ACCOUNTS` untuk menambah channel/akun) |
| Walter Bloomberg (@DeItaone, X) — **opsional berbayar**, langsung dari X | X API v2 resmi (hanya posting baru, `since_id`) atau feed RSS akun itu milik Anda | `X_POLL_SEC` (60 dtk) | `X_BEARER_TOKEN` (paket baca X API berbayar) atau `X_RSS_URLS` |
| FinancialJuice — squawk real-time (data ekonomi aktual vs forecast, geopolitik, pernyataan bank sentral) | RSS publik | 60 dtk (server membatasi ~1/menit; `Retry-After` dihormati) | tidak perlu |
| Bloomberg Markets / Economics / Politics / Technology / Industries | RSS resmi `feeds.bloomberg.com` | **15–30 dtk** (permintaan bersyarat ETag/304) | tidak perlu |
- X tidak menyediakan feed publik tanpa login, jadi terminal **tidak** mengikis situs X. Jalur gratis memakai halaman publik Telegram & API publik Bluesky; jalur X API hanya bila Anda mengisi token sendiri. Bila X menolak token (401/403) terminal berhenti mencoba selama 1 jam dengan pesan jelas; kuota habis (429) → menunggu waktu reset dari X.
- Tab SQUAWK: filter sumber, kata kunci & hanya FLASH. **Bunyi & dibacakan** (squawk box) kini diatur di pusat notifikasi DASHBOARD (jenis *Headline cepat*), berlaku di semua menu.
- Headline baru **didorong** ke browser lewat stream realtime (`/api/stream`, SSE) — tampil ±5 ms setelah server menerimanya; indikator **● REALTIME** di panel. Bila stream terputus, halaman kembali meminta `/api/squawk?since=<terakhir>` (cadangan, indikator *polling*).
- Headline dari sumber cepat juga bertanda ⚡ di Live Feed dashboard dan masuk kolom FAST NEWS menu Feeds.
- Diuji: FXStreet menolak program (403) sehingga tidak dipakai.

### Berita REALTIME — hitungan detik dari rilis sampai layar
| Tahap | Dulu | Sekarang |
|---|---|---|
| Bluesky (Walter Bloomberg + akun media: Reuters, AP, Bloomberg, WSJ, FT, The Economist, NYT, CNBC, Axios, Politico) | polling 2 menit | **push WebSocket Jetstream ±1 dtk** (gratis, tanpa akun) |
| Telegram `@Walter_Bloomberg` | 30 dtk | **10 dtk** (jeda 60 dtk otomatis bila Telegram membatasi/429) |
| Bloomberg RSS | 45–90 dtk | **15–30 dtk** di loop cepat 3 dtk, permintaan bersyarat (ETag/If-Modified-Since → 304 tanpa isi) |
| FinancialJuice | 60 dtk | 60 dtk (batas server sumber ±1 permintaan/menit — tidak bisa lebih cepat secara wajar) |
| Angka rilis data ekonomi (CPI, NFP, GDP, PMI, suku bunga, …) | dicek tiap 60 dtk | **burst tiap 3 dtk** mulai 5 dtk sebelum jadwal sampai angka keluar (maks. 3 menit); angka langsung jadi **notifikasi** + **headline SQUAWK** ("US CPI YoY: 3.4% vs 3.1% forecast, above forecast (prev 3%)") + bahan katalis bot |
| Server → browser (SQUAWK / notifikasi / Live Feed dashboard) | polling 5 dtk / 8 dtk / 60 dtk | **stream SSE `/api/stream` ±5 ms** (diukur di Chromium); polling tetap sebagai cadangan |
- **Akun media Bluesky** memposting banyak hal di luar pasar: semua masuk gudang berita bot, tetapi hanya judul yang relevan pasar (kategori pasar/forex/komoditas/kripto, prioritas HIGH/CRIT, FLASH) yang menjadi headline cepat (SQUAWK & notifikasi). Akun squawk (`BSKY_ACCOUNTS`) selalu menjadi headline cepat.
- Jetstream tersambung ulang otomatis (berpindah host) dan melanjutkan dari posisi terakhir sehingga posting selama putus tidak hilang. Handle yang tidak ditemukan dilewati dan terlihat di panel *Sumber* SQUAWK (admin).
- Acara tanpa angka (pidato pejabat) tidak memicu burst kalender. Bila sumber kalender membatasi, burst mundur bertahap.
- Stream ditutup pertama saat server dimatikan (Ctrl+C), jadi server tetap berhenti seketika walau browser masih terbuka.
- Pengaturan `.env`: `TG_FAST_SEC` (bawaan 10; `TG_POLL_SEC` lama tidak dipakai lagi), `BSKY_STREAM=0` untuk mematikan Jetstream, `BSKY_STREAM_ACCOUNTS` (daftar akun media), `BSKY_JETSTREAM` (host).
- Batas yang tidak bisa dihindari: kecepatan tetap bergantung pada sumbernya (mis. channel Telegram pihak ketiga, jeda publikasi RSS, kapan TradingView memasukkan angka). Akun Bluesky bawaan belum diverifikasi dari lingkungan pengembangan (jaringan diblokir).

### Kecepatan website lewat Cloudflare Tunnel
Setiap permintaan dari browser menempuh perjalanan pulang-pergi ke komputer/RDP ini lewat Cloudflare (sering 200–800 ms di tunnel gratis), jadi yang paling berpengaruh adalah **jumlah** permintaan yang harus ditunggu, bukan besarnya.
- **Aset statis disimpan permanen di browser.** Dulu setiap buka/muat ulang website memeriksa ulang ~30 berkas (`no-cache`). Kini `index.html` menautkan JS/CSS dengan `?v=<versi isi berkas>` → disimpan browser (`immutable`) dan tidak diperiksa lagi; versi berganti otomatis saat program diperbarui. Uji dengan latensi 150 ms: muat ulang 2,4 → 1,0 dtk, isi dashboard tampil 1,8 → 0,6 dtk.
- **Peran (admin/user) disisipkan ke halaman** → menu langsung digambar tanpa menunggu `/api/me`.
- **Prefetch menu**: saat kursor menyentuh (atau jari menekan) item menu, data menu itu diambil lebih dulu → ketika diklik langsung tampil tanpa menunggu jaringan. Endpoint tiap menu dipelajari otomatis per browser.
- **Garis progres tipis** di atas layar + efek tekan tombol seketika: klik terasa direspons walau jawaban server masih di jalan.
- Peta dunia disederhanakan (432 → 232 KB), harga watchlist hanya diambil bila ada alert aktif / laci watchlist terbuka (dulu 35 KB tiap menit), sumber yang selalu gagal (CDS & tabel yield worldgovernmentbonds - kini JavaScript) tidak diminta lagi.
- **Gzip aset statis dihitung sekali** (lihat bagian 502 di atas): kunjungan pertama tidak lagi menahan server ±350 ms.
- Bila masih terasa lambat: *quick tunnel* gratis (`*.trycloudflare.com`) memang lebih lambat & dibatasi dibanding **named tunnel** (akun Cloudflare gratis + domain sendiri, isi `PUBLIC_URL`). CPU RDP yang penuh (AI lokal) juga memperlambat jawaban — lihat `[watchdog]` di jendela terminal.

### SUPPLY CHAIN → pasangan dagang untuk SEMUA mitra
- **Bilateral pair intelligence** dulu hanya berisi "—" untuk mitra di luar 10 negara utama (France, India, Germany, Vietnam, ...): kode mitra hanya dikenali untuk 10 negara itu. Kini semua mitra di daftar bisa dibuka.
- Isinya diganti dengan yang benar-benar dapat dihitung dari BACI: ekspor & impor (+ pangsa, peringkat mitra, perubahan tahunan), net, turnover, **ketergantungan dua arah** (mis. "France: 10,3% impornya dari CN" vs "CN: 2,1% ekspornya ke France" → France lebih bergantung, +8,2 pp), tren 5 tahun, dan produk HS2 utama tiap arah. "Selisih mirror" dihapus: BACI sudah merekonsiliasi laporan ekspor & impor menjadi satu angka (ekspor CN→FR = impor FR dari CN), jadi selisihnya selalu nol.
- **Heatmap mitra salah nama** diperbaiki: mitra di luar 10 negara dulu diberi kode menurut urutan baris, yang berbeda antara data ekspor dan impor → baris seperti "Yemen $158B" (sebenarnya Vietnam) dan impor Hong Kong $0. Kode kini berbasis ISO3 (stabil); 109 negara punya koordinat sehingga rute ke France, Brazil, dll. tergambar.
- **Euro Zone** dulu kosong; kini perdagangan extra-euro area (20 anggota dijumlahkan, perdagangan antar-anggota dibuang).

### MARKET INTELLIGENCE → Catalyst Map (layar penuh)
Peta transmisi lintas aset dengan 4 kolom: **01 Katalis** (kelompok berita, diurutkan menurut kekuatan) → **02 Tesis** (bullish/bearish) → **03 Dampak** (kelas aset) → **04 Instrumen** (dengan % perubahan harga hari ini). Tebal garis & laju arus beranimasi = kekuatan relatif, warna = bias. Arahkan kursor ke node mana pun → seluruh jalurnya menyala, sisanya meredup; klik katalis → panel detail (ringkasan, kekuatan/headline/kritis, instrumen terdampak, headline pemicu); klik instrumen → menu MARKET. Tombol ⛶ membuka layar penuh. Di layar lebar panel detail menjadi kolom kanan (kolom instrumen tidak tertutup); tablet: panel melayang saat diklik; ponsel: tiap katalis menjadi kartu jalur (katalis → tesis → dampak → instrumen) dan detailnya terbuka di dalam kartu yang diketuk.

### GEOPOLITICAL RISK → 4 layer di globe (satu pemilih, data langsung)
Pemilih di atas globe: **RISK · MARITIME · AIRPLANE · CYBER** (tab lama "Geo Map / Maritime" dihapus — layer Maritime sudah memuat isinya). Tiap layer punya legenda, ringkasan dan panel kanan sendiri, diperbarui otomatis selama dibuka (titik hijau LIVE + umur data).
- **Risk**: negara berwarna menurut skor risiko berita, event (CRITICAL berdenyut), titik panas GDELT 24 jam, choke point, pelabuhan PortWatch, indeks GPR, **Pentagon Pizza Index** (belah ketupat di Pentagon, berdenyut saat LONJAKAN/EKSTREM). Feed: **PENTAGON PIZZA INDEX · HIPOTESIS LEMBUR** berlogo pizza, isinya sama dengan panel tombol pizza di bar atas DASHBOARD (level, rasio keramaian, gerai melonjak, hipotesis, z-score vs minggu-minggu sebelumnya bila riwayat ≥ 3 minggu, sparkline 72 jam, daftar gerai; gerai tutup/data basi dicoret) dan **TRAVEL ADVISORY AS** (negara Level 4/3, perubahan level terbaru).
- **Risk → LIVE CAM saat globe diperbesar**: lihat *Live cam per area* di bawah.
- **Risk → BENCANA ALAM** (dulu layer HAZARD terpisah, digabung sejak no. 19): peringatan **GDACS** (segitiga; merah berdenyut; tooltip negara menyebut peringatan oranye/merah di negara itu), peristiwa **NASA EONET** (bintang 4 sudut: kebakaran ≤ 72 jam, badai, gunung api, banjir, es laut, debu) dan gempa USGS di globe yang sama. Feed: kotak *GEMPA SIGNIFIKAN* + kartu **BENCANA ALAM** (baris **CUACA ANTARIKSA · NOAA SWPC**: skala G badai geomagnet / S radiasi / R gangguan radio sekarang, maks. 24 jam & prakiraan di tooltip; GDACS oranye/merah teratas dengan chip zona hotspot; jenis peristiwa EONET; **SEMUA ▾** = daftar lengkap GDACS + EONET).
- **Maritime**: 2.071 pelabuhan dunia (IMF PortWatch; ukuran = kunjungan kapal/hari, warna = naik/turun ≥10% vs 28 hari), negara diwarnai menurut perubahan kunjungan kapal (7 hari vs 28 hari, data resmi harian), jaringan rute pelayaran global, 28 choke point PortWatch + 8 choke point berita, kapal AIS langsung (siluet searah haluan saat diperbesar) dan insiden maritim dari berita 48 jam. Panel kanan: negara/pelabuhan yang naik & turun paling tajam, pelabuhan tersibuk. Kapal live bawaan Baltik/Eropa Utara (Digitraffic); global bila `AISSTREAM_API_KEY` diisi (gratis di aisstream.io).
- **Airplane**: pesawat **militer** ADS-B dari adsb.lol (siluet searah lintasan, warna = peran), 9.331 bandara dunia, negara diwarnai menurut jumlah pesawat militer di wilayah udaranya, squawk darurat 7700 (sipil & militer), berita penerbangan & wilayah udara 48 jam, hitungan per kawasan pantauan. Batas gratis adsb.lol 500 permintaan/hari → militer tiap 4 menit (`AIR_POLL_SEC`) + darurat tiap 20 menit, hanya saat layer dibuka. Lalu lintas sipil global (OpenSky) tidak dipakai: layanan itu memutus koneksi dari jaringan pusat data.
- **Airplane** juga menampilkan **status bandara AS (FAA)**: ground stop, ground delay program, keterlambatan, penutupan (belah ketupat di bandara; penutupan sempit untuk GA tak terjadwal diabaikan) + kartu di feed.
- **Cyber**: 1 titik = 1 korban ransomware yang diumumkan dalam 45 hari (ransomware.live, ±1.800 titik; sumber hanya mencatat negara, jadi posisi titik diacak-tetap **di dalam** negara korban), negara diwarnai menurut jumlah korban, serangan yang **diberitakan pers** (negara dari domain korban — kode negara sumber kadang ambigu, mis. "CH" untuk Chile & Swiss), berita siber. Panel: 24 jam / 7 hari / 45 hari, negara & sektor paling terdampak, kelompok paling aktif. Tidak ada "garis serangan" A→B karena sumber terbuka tidak memberi asal serangan yang dapat dipercaya.
- **Cyber** juga menampilkan **gangguan internet tingkat negara (IODA, 24 jam; cincin di ibu kota, BERAT berdenyut)** dan **CVE yang dieksploitasi aktif (CISA KEV, 30 hari; vendor teratas, tanda RANSOMWARE)**.
- Data yang jarang berubah (pelabuhan, rute, bandara) dimuat sekali per sesi lewat endpoint terpisah; yang langsung (kapal, pesawat) diperbarui berkala — hemat kuota tunnel. Di ponsel legenda bisa dilipat (ketuk judulnya); di layar pendek legenda yang akan menabrak kotak lain terlipat otomatis (klik judulnya untuk membuka).

### GEOPOLITICAL RISK → Globe 3D interaktif
Peta datar diganti **globe 3D** (kanvas, proyeksi ortografik): seret untuk memutar (dengan inersia), roda mouse / cubit dua jari untuk zoom (0,8–9×; layer RISK di menu GEO sampai 40× untuk live cam), klik dua kali untuk mendekati titik, tombol + − ⟲ (atur ulang) dan ▶/⏸ (putar otomatis; berhenti sendiri saat kursor di atas globe). Negara diwarnai menurut level risiko, event CRITICAL berdenyut, hotspot/choke point/pelabuhan PortWatch tampil sebagai penanda — yang berada di balik bola disembunyikan. Arahkan kursor (atau ketuk di ponsel) → tooltip negara/event; arahkan ke berita di feed → globe berputar ke lokasinya. Kinerja: detail garis pantai menyesuaikan zoom (3 tingkat), negara di balik bola tidak diproyeksikan, lapisan atmosfer/laut disimpan sebagai bitmap, dan resolusi kanvas turun otomatis di perangkat lambat; loop gambar berhenti saat menu ditinggalkan atau tab disembunyikan.

### GEOPOLITICAL RISK → Live cam per area (perbesar globe, layer RISK)
Perbesar globe (gulir / cubit / + / klik 2×) di area mana pun → kamera publik **di area yang sedang terlihat** dimuat dari banyak sumber sekaligus (server menghitung kotak lintang/bujur dari tudung bola yang terlihat; termasuk area yang melintasi garis tanggal dan kutub):
| Sumber | Cakupan | Tampil sebagai |
|---|---|---|
| **CCTV resmi** (11 operator: TfL London, LTA Singapura, Fintraffic Finlandia, TD Hong Kong, NYC DOT, Caltrans, DriveBC, 511 Ontario, 511 Alberta, NZTA, Autobahn Jerman) | kota & jalan raya di 8 negara/wilayah | gambar diam resmi, diperbarui 10–300 dtk |
| **Webcam katalog** (YouTube live) | 493 titik, **201 negara** (tiap negara ≥ 1 titik) | siaran live (dicari & diverifikasi saat ditampilkan) |
| **Windy Webcams** (opsional, `WINDY_API_KEY` gratis) | seluruh dunia, area terlihat ≤ 12°×16° | pemutar Windy |
| **OpenStreetMap** (Overpass) | seluruh dunia, hanya saat sangat diperbesar (area ≤ 4,5°×6,5°) | **tautan** ke halaman webcam pemiliknya (dibuka di tab baru) |
| **Cari tempat bebas** (katalog → SEMUA NEGARA) | kota/kawasan/landmark mana pun | siaran live hasil pencarian |
- Lebih dari 350 kamera di area → dikelompokkan per sel grid (lingkaran berangka; klik = dekati). Tooltip: nama, sumber, atribusi, interval pembaruan.
- Klik kamera → tampil & dipin di panel **Live Cam** di kanan. CCTV: gambar terbaru lewat server (`/api/camsnap`), keterangan sumber + jam pembaruan; bila gambar gagal 3× → tombol **Buka halaman resmi ↗**.
- **Keamanan & etika**: hanya kamera resmi operator publik atau webcam yang dipublikasikan pemiliknya. Server menolak host gambar di luar daftar putih tiap sumber, alamat IP mentah, port tak standar, antarmuka perangkat (`cgi-bin`, `mjpg`, …) dan agregator kamera tak-terlindungi (mis. insecam). Tautan OSM tidak di-embed.
- Hemat kuota: daftar CCTV tiap sumber diambil server paling sering tiap 6 jam (Singapura 75 dtk karena URL gambarnya berganti), gambar dipakai bersama semua penonton (cache 8 dtk), dan gambar hanya diperbarui saat tab terlihat. Batas sopan pencarian tempat bebas: 60 pencarian / 10 menit untuk seluruh server.

### Motion saat pindah menu
Konten lama meluncur keluar (View Transitions API, dikerjakan GPU), panel & kartu baru muncul berurutan, indikator menu di sidebar bergeser ke item terpilih, judul berganti dengan animasi. Otomatis mati bila Windows/HP diset "kurangi animasi" (`prefers-reduced-motion`). Pembaruan data berkala tidak ikut beranimasi.

### Arti "n/a" dan sel redup
Tanda "—" dulu mudah disangka minus. Kini: sel kosong di tabel tampil redup dengan keterangan saat disorot ("data tidak tersedia, bukan nilai negatif"); kolom obligasi menulis **n/a** + alasannya. Penyebab nilai kosong yang sudah diperbaiki: (1) permintaan FRED tertahan sampai timeout (yield AS sering belum siap dalam batas 12 dtk dashboard), (2) kolom 2Y kosong untuk negara tanpa 2Y — kini memakai tenor pendek yang tersedia (label tenor ditampilkan), (3) harga Yahoo yang sesekali gagal (429) — kini memakai yield Treasury FRED untuk 13W/5Y/10Y/30Y AS dan **harga terakhir yang valid** (maks. 5 hari, ditandai tanggalnya) untuk simbol lain. Yang tetap n/a memang tidak tersedia dari sumber terbuka.

### MACRO → Economic Overview: panel COT hanya untuk mata uang yang dilaporkan CFTC
Posisi spekulan (CFTC Traders in Financial Futures) tersedia untuk USD (Dollar Index), EUR, JPY, GBP, CAD, AUD, NZD, CHF. CFTC tidak menerbitkan COT untuk IDR, dan kontrak CNH (CME) terakhir dilaporkan April 2024 — panel COT untuk **Indonesia & China tidak ditampilkan** (dulu: panel kosong berisi pesan "tidak menerbitkan").

### CENTRAL BANK: tampilan per negara kini setara
Setiap negara punya **kartu dan tab yang sama** (Multi-asset overview · Yield curve · Benchmark yields · Policy rate · Yield spread · Balance sheet + riwayat keputusan). Bila sebuah data memang tidak tersedia dari sumber terbuka, tempatnya tetap ada dan menjelaskan alasannya (tanpa angka rekaan). Spread kurva memakai aturan yang sama untuk semua negara: 2s10s bila 2Y ada; jika tidak, 10Y dikurangi tenor terpendek yang punya riwayat (Inggris 5Y–10Y, Selandia Baru 3M–10Y), hanya pada tanggal yang sama di kedua tenor.
- **China & Indonesia kini lengkap** (gratis, tanpa key): yield obligasi pemerintah 10Y harian dan spread 2s10s dari **ADB AsianBondsOnline** (Asian Development Bank, data publik); yield 2Y = 10Y − spread pada tanggal yang sama. Hasilnya Govt 10Y yield, Yield spread 2s10s, Yield curve (3M/2Y/10Y) dan grafik 2s10s spread terisi seperti negara lain. Bila ADB tidak terjangkau, tampil yield pasar uang 3M (FRED/OECD) dengan keterangan. Tenor yang datanya sudah basi (> 120 hari dari titik terbaru) tidak dicampur ke kurva hari ini.
- **Perbaikan FRED**: FRED (Akamai) menahan permintaan yang mengaku browser Chrome tetapi bukan Chrome sungguhan sampai timeout (tampil sebagai "FRED bermasalah"). Permintaan FRED kini memakai identitas klien yang jujur → dijawab < 1 dtk.
- **Perbaikan FRED/OECD 10Y**: kode seri dulu memakai kode negara 3 huruf (`IRLTLT01NZLM156N`, selalu 404); kini 2 huruf (`IRLTLT01NZM156N`). Seri yang memang tidak ada (China/Indonesia) tidak diminta lagi sehingga tidak membuat host FRED masuk masa jeda.
- MARKET PARTICIPANT → *Dataset Compare* kini langsung menggambar grafik saat menu dibuka dan memperbarui otomatis setiap pilihan D1/D2 berubah.
- Analisa sinyal & isian riwayat heatmap menunggu muat-awal hanya bila muat-awal memang berjalan (dulu: server tanpa `main.py` menunggu 10 menit sebelum analisa pertama).

## Agent membaca SEMUA informasi website (konteks dunia & kejadian mendadak)
Agent dan menu SIGNAL kini memakai semua data yang tampil di website, tidak hanya suku bunga/COT/katalis:
- **Konteks dunia** (`terminal/analytics/world.py`, diperbarui tiap 60 dtk): risiko negara (berita + GDELT), choke point (berita + transit harian PortWatch), kunjungan kapal per negara (7 hari vs 28 hari), serangan siber terkait kripto, pesawat militer per kawasan (dari cache layer Airplane — tidak memakai kuota adsb.lol; hanya informasi karena belum ada baseline). Menjadi driver **WORLD** pada skor fundamental, mis. Hormuz/Laut Merah CRITICAL + transit turun → minyak ▲, emas ▲, CAD menguat; kunjungan kapal China naik → tembaga & AUD ▲; risiko negara lebih tinggi → mata uang/indeksnya lebih lemah.
- **Kejadian mendadak** (`terminal/analytics/shocks.py`): tiap berita cepat/penting 12 jam terakhir diklasifikasi — MARITIME (kapal diserang/disita, ranjau), CONFLICT, AVIATION (pesawat jatuh / ditembak), TERROR, DISASTER, CYBER, POLITICAL, FINANCIAL, ENERGY, HEALTH. Judul analisis/opini ("why…", "what we know", "economists warn") diabaikan. Laporan yang sama dari beberapa sumber digabung (lebih banyak sumber = lebih yakin), dampak meluruh menurut jenisnya. Menjadi driver **SHOCK** (per jenis diambil dampak terkuat → tidak hitung ganda).
- **Contoh "pesawat jatuh"**: kecelakaan pesawat sipil dicatat agent (log THINKING) tetapi tidak mengubah sinyal EURUSD/Gold/US500 — secara historis tidak menggerakkan pasar makro. Pesawat **ditembak jatuh** diperlakukan sebagai risk-off (emas ▲, yen & franc menguat, indeks ▼). Konflik hanya menaikkan minyak bila terjadi di kawasan produsen/jalur energi; peretasan hanya memukul kripto bila menyangkut bursa/dompet kripto.
- **Diuji dengan reaksi harga (data, bukan teori)**: untuk kejadian CRIT yang baru (jendela scalp 20 mnt, intraday 60 mnt, swing 180 mnt), menu SIGNAL membaca reaksi harga pair itu sejak berita terbit — hanya dari bar yang SUDAH TUTUP, patokan = harga tutup terakhir sebelum berita (tanpa data masa depan). Belum ada bar tutup sesudah berita, atau pasar sudah bergerak ≥ 1 ATR → **entry baru ditahan** sampai pasar tenang. Pasar bergerak berlawanan dengan dugaan → dampak SHOCK diabaikan; pasar tidak bereaksi (< 0,3 ATR) → dikecilkan.
- **Dipicu oleh berita**: agent NEWS memeriksa kejadian baru tiap putaran; bila memengaruhi pair aktif, runner langsung menganalisa ulang pair itu (tidak menunggu jadwal mode), dan log THINKING mencatat "KEJADIAN … -> pair terdampak". Di menu SIGNAL pair terdampak bertanda ⚡ (merah = penahan entry aktif); INSIDE/ANALISIS menampilkan kartu **KEJADIAN MENDADAK** (dampak yang diharapkan, sumber, reaksi pasar, status penahan). THINKING punya panel **KONTEKS DUNIA · SUMBER AGENT**; data lengkap di `/api/agent/world`.
- Fundamental tetap hanya mengatur **ukuran** posisi dan boleh **menahan** entry — tidak membalik arah sinyal teknikal.
- **Bug diperbaiki — arah katalis terbalik**: arah tema dulu diambil dari sentimen judul, sehingga berita eskalasi ("missile strike…", sentimen negatif) membuat Gold BEARISH dan US500 BULLISH, dan "inflasi lebih panas dari perkiraan" membuat yield BEARISH. Kini tiap tema punya kata kunci polaritasnya (eskalasi vs gencatan senjata, hawkish vs dovish, panas vs dingin, gangguan pasokan vs kelebihan pasokan), bobot lebih besar untuk berita penting, sumber tier-1 dan yang lebih baru. Arah BoJ/ECB/BoE terhadap indeks juga dibetulkan (kebijakan ketat → mata uang ▲, indeks ▼).

## Menu SIGNAL (sinyal BUY/SELL multi-pair, tampilan ala MT5)
**Tampilan board (admin & user sama, hasil analisa saja)**:
- Kiri **LIST PAIR** (pair pilihan developer; klik pair untuk mengganti chart) dengan ringkasan analisa terbaru tiap pair (arah konsensus, tren, setup aktif, ⚡ kejadian mendadak). Tengah **CHART** live (timeframe mengikuti mode: scalping → M5, intraday → H1, swing → D1) dengan gambar zona, likuiditas, struktur, level fib, serta garis E1/E2/SL/TP1/TP2 setup aktif. Kanan panel **ANALISA · SETUP · FILTER** (arah konsensus, rezim, tren timeframe besar, fib aktif, setup, status filter berita/volume/quant/risiko).
- Panel bawah: **TERBUKA** (posisi berjalan), **LIMIT** (menunggu harga ke E1/E2), **TERTUTUP** (riwayat), untung/rugi dalam **R**. Tabel kosong menampilkan status bot ("BOT AKTIF · n/n pair dianalisa …") supaya bot diam tidak tertukar dengan bot mati.
- User tetap tidak bisa mengubah kontrol, membuka INSIDE/ANALISIS, alat analisa manual, riwayat jurnal mentah, atau peringatan "sumber bermasalah" (ditolak di server, bukan hanya disembunyikan). Isi analisa pair di board (`/api/signal/detail`) boleh dibaca user, tetapi server membuang cara kerja strategi (daftar cek keputusan, statistik walk-forward, parameter, diagnosa & alasan berambang, lapisan fundamental) sebelum dikirim (`terminal/privacy.py`).

**Tambahan admin** — tombol di atas board:
- **SINYAL ON/OFF**: ON = bot menganalisa semua pair terpilih 24 jam. OFF = bot **dilarang menganalisa** pair mana pun dan tidak menerbitkan sinyal baru. (Order yang sudah berjalan tetap dipantau SL/TP-nya supaya daftar order akurat; itu pelacakan, bukan analisa pasar.)
- **INSIDE/ANALISIS**: halaman terpisah. Tab **PILIH PAIR** (popup di tengah, semua pair terminal tanpa terkecuali: FX, komoditas, indeks, kripto, obligasi), **MODE TRADING** (scalping / intraday / swing), **SINYAL** (kembali ke chart). Kiri: pair yang sedang dianalisa. Tengah: 7 kartu tahapan analisa. Bawah: **HASIL ANALISA** = chart analisa di kiri + rincian kartu terpilih (atau ringkasan konsensus & daftar cek) di kanan.
- Pengaturan kontrol disimpan di database (bertahan setelah restart). Bot latar belakang bisa dimatikan total dengan `SIGNAL_RUNNER=0` di `.env`.

**Sinyal adalah estimasi statistik, bukan jaminan.** Bot hanya membuka order bila semua syarat terpenuhi (dihitung hanya dari data masa lalu); di banyak pair dan gaya, hasilnya memang jarang ada sinyal.

### Tab order bawah (TERBUKA / LIMIT / TERTUTUP) — hasil diagnosa & perbaikan
Diagnosa siklus order dengan data harga sintetis (`tests/test_signal_orders_flow.py`): order baru → **LIMIT**, entry tersentuh → **TERBUKA**, TP/SL/batal → **TERTUTUP** — sudah berpindah dengan benar pada bar yang **tutup**. Dua masalah ditemukan & diperbaiki:
1. **Entry tersentuh di bar yang masih berjalan**: chart sudah menunjukkan posisi berjalan, tetapi tabel tetap di tab LIMIT sebagai "BUY LIMIT" sampai bar tutup (intraday ≤ 1 jam, swing ≤ 24 jam). Kini pelacak juga menghitung keadaan **sementara** dari data terbaru (termasuk bar berjalan): limit yang entry-nya tersentuh langsung pindah ke **TERBUKA** dengan keterangan oranye "Entry tersentuh di bar berjalan · dikonfirmasi saat bar tutup"; SL/TP yang tersentuh di bar berjalan diberi keterangan "… · final saat bar tutup". Jurnal, statistik & notifikasi tetap final pada bar tutup (aturan konservatif, tanpa repaint). Berlaku untuk 10 METODE dan STRATEGI ONE.
2. **Ganti strategi menyembunyikan order strategi lain** padahal pelacak tetap memantaunya. Kini order 10 METODE & ONE selalu tampil di tab yang sesuai, dengan lencana strategi (**10M** / **ONE**); riwayat TERTUTUP menggabungkan keduanya.

### Menu SIGNAL terbuka instan
Dulu setiap buka menu / pilih pair menunggu unduhan chart Yahoo (cache hanya 10 dtk) + kutipan semua pair, dan board tidak disimpan di browser. Kini:
- **Server**: chart & harga diambil dari data yang sudah tersimpan (berapa pun umurnya) lalu diperbarui di latar; bila chart pair belum pernah dibuka dipakai data yang sudah diunduh bot (analisa/pelacak). Hanya bila benar-benar belum ada data, board menunggu maks. 6 dtk (order dari database tidak pernah ikut tertahan). Setelah muat-awal, chart semua pair terpilih disiapkan di latar.
- **Browser**: board terakhir per pair disimpan di memori; prefetch saat kursor menyentuh menu SIGNAL. Membuka menu / kembali ke pair yang pernah dibuka langsung tergambar (diuji: < 600 ms walau server lambat 2,5 dtk), lalu diperbarui di latar. Strategi ONE (admin) mengambil board, kontrol & analisa **bersamaan** (dulu berurutan).
- Header chart menampilkan "↻ memperbarui" selama data baru diambil.

### Strategi tunggal
Bot memakai satu strategi. Pilihan strategi lama sudah dihapus dari menu & API (API menolak nilai lain dengan 422); data tersimpan versi lama otomatis pindah, dan order lama tetap dipantau sampai selesai (lencana **10M** / **ONE** di tabel). Cara kerja, setelan & hasil uji strategi sengaja **tidak** didokumentasikan di sini dan tidak ditampilkan di website (rahasia pemilik); detail teknis ada di kode (`terminal/signals/combo.py`, `terminal/signals/orb.py`, `terminal/signals/fibx.py`, `terminal/signals/one/`). Semua analisa memakai bar yang sudah tutup (tanpa repaint, tanpa data masa depan).

### Kenapa bisa berjam-jam tanpa order?
Bot sengaja diam bila belum ada setup yang lolos semua syarat (bukan bot mati). Di bawah tabel order yang kosong tampil status "BOT AKTIF · n/n pair dianalisa · terakhir …" beserta jam kerja bot ("analisa & entry baru 24 jam selama pasar buka …"), supaya keduanya tidak tertukar. Saat pasar suatu pair tutup (≥ 30 menit tanpa perdagangan), analisa pair itu menulis "PASAR TUTUP sejak HH:MM UTC" dan berlanjut otomatis saat pasar buka.

### Jam pasar (24 jam, pasar tutup dibaca dari data)
- Tidak ada batas jam sesi: bot menganalisa dan memasang setup baru kapan pun pasar pair itu buka (FX ±24 jam Senin–Jumat, kripto 24/7, indeks/komoditas mengikuti jam bursanya).
- **Pasar tutup** = ≥ 30 menit tanpa perdagangan sesudah bar terakhir, dihitung dari data pair itu sendiri; hanya dinyatakan bila pengambilan data terakhir berhasil dan segar (≤ 10 menit) — sumber yang gagal tidak membatalkan apa pun.
- Saat pasar tutup: limit yang belum terisi di gaya scalping (M5) & intraday (H1) dibatalkan → tab TERTUTUP, status "Batal: pasar tutup", jam tutup = akhir bar terakhir. Posisi yang sudah terisi tetap dipantau SL/TP-nya. Gaya swing (D1) tidak dibatalkan (limit berlaku melewati akhir pekan sampai masa berlakunya habis).
- Uji replay melakukan hal yang sama pada celah data (limit dibatalkan **pada saat tutup**, sebelum harga pembukaan berikutnya bisa mengisinya), jadi aturan ini sama persis di uji replay dan live.
- Sebelum penutupan yang terlihat berulang di data (mis. akhir pekan) entry baru ditahan beberapa bar terakhir, karena limitnya tidak sempat bekerja.

### Uji replay (`tools/signal_replay.py`)
Untuk membandingkan angka uji dengan hasil live secara jujur, dan menguji perubahan sebelum dipakai. Jalankan di komputer terminal, dari folder terminal:
```
.venv\Scripts\python tools\signal_replay.py --sym GBPUSD --mode scalp
.venv\Scripts\python tools\signal_replay.py --sym EURUSD,GBPUSD,USDJPY,Gold --mode intraday --out trades.csv
.venv\Scripts\python tools\signal_replay.py --sym GBPUSD --mode scalp --csv GBPUSD_M5_2026-10-01_2026-12-01.csv
.venv\Scripts\python tools\signal_replay.py --sym GBPUSD --mode scalp --csv GBPUSD_M5_mt5.csv --tz-offset 2
.venv\Scripts\python tools\signal_replay.py --sym GBPUSD --mode scalp --variant Session_Filter=1 --variant Max_NewSetups_Per_Day=5
```
- Data: tanpa `--csv` = sumber & periode yang sama dengan bot; `--csv` = file **Unduh CSV** dari MARKET › Chart › Tabel (bar tertutup, UTC) atau ekspor bar MT5 (`<DATE> <TIME> <OPEN> …`, jam server → UTC dengan `--tz-offset`). Timeframe file harus sama dengan gaya (M5 / H1 / D1). Gaya M5/H1 juga memakai bar D1 pair yang sama (seperti bot): tanpa opsi diambil dari sumber bot (riwayat panjang bila periode file > 4 tahun); `--d1-csv FILE` = file D1 sendiri (format sama; satu `--d1-csv` per pair, urutan sama dengan `--sym`, mis. `--sym GBPUSD --d1-csv GBPUSD_D1.csv`); bila keduanya tidak ada, D1 dibentuk dari file M5/H1 itu.
- Keluaran: per varian untuk SEMUA / IS (60% awal) / OOS (40% akhir): setup, trade, trade per hari, fill rate, win rate (TP1 tercapai), win bersih (R > 0), rata-rata R sesudah biaya, PF, drawdown maks, rugi beruntun terpanjang; alasan batal (teks kolom Status); **dampak filter** (kandidat yang ditolak tiap filter + hasil bayangannya); per jam UTC (jam 16–24 UTC yang dulu di luar sesi ditandai `*`); peluang rugi beruntun dari win rate. `--out` menyimpan daftar setup ke CSV untuk dicocokkan dengan tab TERTUTUP.
- **Verdict varian** (dibanding bawaan, di OOS): LOLOS hanya bila trade per hari naik ≥ 10 %, win rate TP1 tidak turun > 2 poin, dan rata-rata R tetap positif; OOS < 30 trade = belum bisa disimpulkan. Nama setelan: `terminal/signals/one/params.py` (mis. `Max_NewSetups_Per_Day=5`) dan `terminal/signals/combo.py` & `terminal/signals/orb.py` dengan awalan `combo.`. Win rate = TP1 tercapai; status *Ditutup (batas waktu)* dihitung sebagai trade selesai.
- Alat ini hanya membaca data: database terminal tidak disentuh (aman dijalankan saat bot hidup). Batas portofolio lintas pair (maks posisi, cluster, rugi harian akun), berita & veto live tidak dimodelkan.

## Menu HEATMAP & FOOTPRINT (kripto, Binance Spot)
Menu khusus untuk melihat **heatmap likuidasi**, **liquidation map**, **footprint**, dan **big trade** — tampilan ala platform heatmap. Menu ini memakai kripto dari **Binance Spot** (bursa terbesar): `BTCUSDT`, `ETHUSDT`, `SOLUSDT`, `XRPUSDT`, `TRXUSDT`, `XAUTUSDT` (Tether Gold). Data publik, tanpa API key.

Baris atas chart: **PAIR** (BTC · ETH · SOL · XRP · TRX · XAUT, hanya pair pilihan admin) · **TF** (M1 … D1), harga pair terpilih di kanan. Mode ORDERBOOK sudah **dihapus** (stream depth, snapshot 5000 level, dan perekaman heat tiap 2 dtk tidak dijalankan lagi — lebih ringan); footprint saat zoom tetap ada.

**Heatmap LIQUIDATION**:
- **Model level likuidasi gaya CoinGlass**, dihitung sendiri dari candle Binance (tanpa API CoinGlass). Karena dihitung dari riwayat candle, heatmap **langsung penuh di seluruh chart untuk setiap timeframe** (M1 … D1), dan tiap timeframe dihitung dari candle timeframe itu sendiri. Cara kerja (transparan, data-driven, tanpa kebocoran masa depan), untuk setiap candle:
  1. level likuidasi yang dilewati harga candle itu **tersapu** (pita berakhir di sana);
  2. posisi lama meluruh (paruh umur 96 candle TF itu);
  3. posisi baru = 10% volume candle, dibuka di sepanjang rentang candle (5 titik low→high, bobot terbesar di tengah), porsi long = volume taker beli, disebar ke 11 tingkat leverage 3x–125x (terbanyak 10x–25x); harga likuidasi long = P×(1−1/lev+0,4%), short = P×(1+1/lev−0,4%). Sebaran ini membuat setiap level harga punya likuiditas, dengan kluster terang di tempat posisi bertumpuk.

  Nilai USDT adalah **estimasi model**, bukan likuidasi aktual (begitu pula CoinGlass: heatmap-nya model). Parameter bisa diubah lewat `.env` (`HEATMAP_LIQ_*`).

**Chart** (timeframe **M1, M5, M15, M30, H1, H4, D1**):
- **Heatmap** — palet gaya CoinGlass: **ungu tua** (kecil) → biru → teal → hijau → **kuning** (terbesar), skala linear terhadap nilai "penuh" (persentil 99,5 di jendela chart). Pita berakhir saat harga menyapunya.
- **Meter sensitivitas** (batang naik di kanan tulisan pair, disimpan per browser): geser ke **kanan = lebih kuning** (likuiditas yang lebih kecil sudah dianggap besar), ke **kiri = lebih redup** (hanya likuiditas sangat besar yang kuning). Ambangnya (mis. `kuning ≥ 309K` per baris) muncul saat kursor diarahkan ke meter. Bisa juga dengan scroll mouse atau tombol panah.
- **Big Trades** — riwayat **satu order taker** yang sangat besar (bukan jumlah banyak order kecil), digambar seperti platform footprint: bola terisi gradasi **tanpa garis tepi**, hijau = beli agresif, merah = jual agresif, luas bola ∝ nilai trade (nilai tertulis di bola besar; hover = sisi, nilai, harga, jam:menit:detik). Ambang minimal **naik sesuai timeframe** dari distribusi ukuran order 24 jam pair itu: M1 = 0,1% order terbesar, M5 0,05%, M15 0,03%, M30 0,02%, H1 0,01%, H4 0,005%, D1 0,002%; pada pair ramai ambang dinaikkan lagi sampai rata-rata 24 jam hanya **±0,6 order per candle** yang lolos (`HEATMAP_BIG_PER_CANDLE`), sehingga di M1 maupun D1 bubble hanya muncul pada order yang benar-benar besar. **Semua** trade ≥ ambang tampil di seluruh chart (batas aman `HEATMAP_BIG_MAX_BUBBLES`, bawaan 500 per layar). Trade ≥ ½ × ambang H1 disimpan 365 hari (riwayat H1–D1), yang lebih kecil 7 hari.
- **Riwayat trade (backfill)** — supaya bubble & footprint ada **sampai awal chart**, terminal mengisi riwayat dari **data trade asli Binance** (bukan estimasi): hari-hari lalu dari arsip harian publik `data.binance.vision` (semua aggTrade satu hari dalam satu file; BTC ±27 MB/hari, diolah tervektor ±1 detik per hari), hari ini & arsip kemarin yang belum terbit lewat REST `aggTrades` per jam. Bawaan 30 hari (`HEATMAP_BACKFILL_DAYS`, 0–365): 7 hari terakhir lengkap (footprint per menit + big trade) untuk M1–M30, hari yang lebih lama cukup footprint per jam + big trade ≥ ambang H1 untuk H1–D1. Urutan: hari ini semua pair → kemarin semua pair → dst. Kemajuan disimpan, jadi tidak pernah diunduh ulang; rentang yang sudah direkam live dilewati, jeda saat terminal mati ditambal otomatis. Garis putus-putus tipis vertikal = awal riwayat trade tersimpan (candle di kirinya belum punya data big trade/footprint — bukan berarti tidak ada big trade). Hanya pair yang dipilih admin yang diunduh: ±60 MB per hari untuk 6 pair (BTC ±27, ETH ±25, SOL ±5, XRP ±3, XAUT ±2, TRX ±1 MB) → 30 hari ±1,9 GB **sekali saja**; set `HEATMAP_BACKFILL_DAYS=14` (cukup untuk H1) atau `7` bila kuota terbatas, atau lebih besar (mis. 60) agar H4 juga penuh.
- **Key Liquidation Levels** — garis kuning (makin tebal/terang = makin kuat) dari saat level mulai terbentuk sampai sekarang, tanpa angka di chart supaya bersih (nilainya ada di panel kanan & tooltip).
- **Footprint** — zoom ke candle (scroll mouse / tombol +, timeframe apa pun), gaya platform footprint: candle berubah menjadi kolom kotak per harga berwarna **delta** (hijau = beli agresif dominan, merah = jual), badan open→close bergaris, sumbu high-low, POC (kotak emas). Zoom lebih dalam: angka **jual × beli** per harga + Δ delta candle. Tersedia untuk seluruh riwayat backfill.
- **Volume Delta** — beli agresif − jual agresif per candle (data taker Binance, tersedia untuk seluruh riwayat candle).
- **Liquidation Map** (strip kanan chart, satu skala harga dengan chart) — level likuidasi aktif per baris harga + kurva kumulatif (merah = likuidasi short di atas harga, hijau = likuidasi long di bawah harga).
- Tombol **CANDLE / LINE** di samping meter warna (kiri atas chart): LINE = garis harga penutupan (footprint tidak dipakai), klik lagi untuk kembali ke CANDLE; disimpan per browser.
- Kiri-atas chart ada daftar indikator ala TradingView dengan **ikon mata** untuk hide/show. Pilihan ini **disimpan per browser** (localStorage): bila user 1 menyembunyikan Big Orders, hanya tampilan user 1 yang berubah.
- Interaksi: scroll = zoom, seret = geser, seret/scroll di sumbu harga = skala harga, klik ganda / ⟲ = reset, AUTO = skala harga otomatis. HP: seret & cubit (pinch).

**Panel kanan**:
- **Key liquidation levels** (Above · short liquidations / Below · long liquidations: harga, nilai, jarak % dari harga) dan **Market overview** (open liquidation levels, longs vs shorts, liquidated in 24h & porsi long/short, level terbesar, price step / column period, taker buy/sell, big order, **dominasi BUYERS / SELLERS / BALANCED**).

**Semua ukuran disesuaikan timeframe (dari data, bukan angka tetap)**:
- Price step baris heatmap = kelipatan bulat bucket dasar ≈ median range candle TF itu / 8 → di H4 satu baris jauh lebih lebar daripada di M1, sehingga nilai likuiditas, footprint, dan big order per baris/candle **lebih besar di TF besar dan lebih kecil di M1/M5**.
- Dominasi: rata-rata dua imbalance dari trade NYATA (taker beli vs jual 20 candle, big trade beli vs jual 20 candle); |skor| > 0,10 = dominan.

**Admin & user**:
- **Admin** melihat tombol **PILIH PAIR** di bawah judul chart. Hanya pair yang dipilih yang **dipantau** server (WebSocket trade & candle Binance). Pair yang tidak dipilih **tidak dipantau sama sekali** dan permintaannya ditolak server (admin maupun user). Pilihan disimpan di database.
- **User** hanya bisa berpindah ke pair yang dipilih admin; `GET/POST /api/heatmap/control` ditolak (403).

**Cara kerja & batasan (jujur)**:
- Heatmap LIQUIDATION langsung penuh dari riwayat candle. Footprint & big trade diisi dari arsip trade Binance (lihat *Riwayat trade*). Candle & volume delta tersedia untuk seluruh riwayat. Data tersimpan di `data/terminal.db` (tabel `hm_*`): kolom 1 menit disimpan 7 hari (M1–M30), kolom 1 jam 365 hari (H1–D1) — ±100–200 MB untuk 6 pair.
- Orderbook lokal mengikuti prosedur resmi Binance (snapshot 5000 level + diff stream, cek urutan `U/u`, sinkron ulang otomatis bila ada event hilang, snapshot ulang tiap 10 menit atau saat harga mendekati tepi cakupan). Heatmap hanya dicuplik di dalam cakupan snapshot (contoh nyata: BTC ±2,2%, ETH ±7,5%), sehingga tidak ada area "kosong palsu".
- Host: `data-api.binance.vision` / `data-stream.binance.vision` (domain resmi Binance khusus data pasar publik), cadangan `api.binance.com` / `stream.binance.com`.
- Model likuidasi (opsional, `.env`): `HEATMAP_LIQ_OPEN_RATIO` (0.10), `HEATMAP_LIQ_HALFLIFE` (96 candle), `HEATMAP_LIQ_MMR` (0.004), `HEATMAP_LIQ_TIERS` (bawaan `3:.04,5:.08,10:.16,15:.12,20:.14,25:.14,35:.08,50:.10,75:.05,100:.06,125:.03`).
- Pengaturan `.env` (opsional): `HEATMAP_COLLECTOR=0` mematikan kolektor; `HEATMAP_BIG_PCTL` (99.5), `HEATMAP_BIG_MAX_BUBBLES` (500), `HEATMAP_BIG_PER_CANDLE` (0.6), `HEATMAP_BACKFILL_DAYS` (30; 0 = tanpa backfill), `HEATMAP_L1_DAYS` (7), `HEATMAP_L2_DAYS` (365), `HEATMAP_REST` / `HEATMAP_WS` (daftar host dipisah koma).

## MARKET › Chart (admin & user) — chart ala TradingView tanpa batas gambar
Buka menu **MARKET**: tab **Chart** langsung terbuka (tab: **Chart** · Heatmap; alamatnya `#market/chart`, sedangkan `#market` dan alamat lama `#chart` diarahkan ke sini). Ini chart milik terminal sendiri sebagai pengganti TradingView:
- **Jumlah gambar tidak dibatasi 30.** Yang ada hanya pengaman database: 20.000 gambar per pair.
- Semua gambar tersimpan di database terminal.
- Tab ini terbuka untuk **admin dan user** tanpa login tambahan, dan **gambar setiap user terpisah per alamat IP** (lihat *Data per alamat IP* di bawah).
- Tab **Overview dihapus**: isinya ada di chart (lihat *Pengganti Overview* di bawah). Tab Heatmap tidak berubah.

**Data per alamat IP (tanpa login)**
- Masuk terminal cukup dengan kunci akses (`ADMIN_KEY` / `USER_KEY`); tab Chart tidak meminta nama, PIN, atau login lagi.
- Gambar, template gambar, tata letak, tema, dan favorit tersimpan di database **per alamat IP** pengunjung:
  - IPv4 apa adanya (mis. `203.0.113.7`);
  - IPv6 per jaringan **/64**, karena satu rumah / HP mendapat satu /64 dan 64 bit terakhirnya berganti-ganti.
- Contoh: user di IP A menggambar Fibonacci di BTCUSDT.P. User di IP B membuka BTCUSDT.P dan **tidak melihat gambar itu**, juga tidak bisa mengubah atau menghapusnya. HP/PC lain **di IP yang sama** (mis. Wi-Fi rumah yang sama) melihat dan menyunting data yang sama.
- **Admin**: semua perangkat admin berbagi satu data "admin" (termasuk semua gambar CHART dari versi sebelumnya), di IP mana pun. `CHART_ADMIN_PER_IP=1` di `.env` membuat admin juga per alamat IP.
- **Alamat IP selalu ditentukan server**, tidak pernah dari isi permintaan:
  - lewat Cloudflare tunnel: alamat dari `cloudflared` (header `CF-Connecting-IP` hanya dipercaya dari komputer server sendiri, jadi perangkat lain di jaringan lokal tidak bisa memalsukannya);
  - akses langsung (jaringan lokal): alamat koneksinya.
- **IP berganti saat halaman terbuka** (HP pindah Wi-Fi ↔ data seluler): halaman itu tetap membaca & menyimpan ke data IP semula lewat token halaman bertanda tangan (header `X-Chart-Owner`, HMAC dengan rahasia server), jadi data dua IP tidak pernah tercampur. Muat ulang halaman = data IP yang baru.
- Menu **Data** menampilkan alamat IP pemilik data yang sedang dipakai.
- **Admin → Data → Data chart per IP…**: daftar data setiap alamat IP (jumlah gambar, pair, template, tata letak, terakhir dipakai), cari, **Unduh** cadangan (.json), dan **Hapus** setelah konfirmasi. **Profil nama + PIN versi sebelumnya** ikut di daftar ini sebagai *Profil lama*: datanya tidak hilang, tetapi tidak bisa dibuka lagi oleh user; unduh cadangannya lalu berikan ke user untuk diimpor (*Data → Impor*).
- **Batas pengaman per alamat IP** (bisa diubah di `.env`): 20.000 gambar aktif (semua pair), total 64 MB, 500 template.
- Pengaturan menu lain yang memang tersimpan di browser (watchlist, alert, notifikasi, tampilan) tidak diubah.

**Pengganti Overview: gaya harga, Tabel data historis, Bandingkan, aset dari menu lain**
- **Gaya harga**: tombol Candle / Bar / Line / Area / HA di bilah atas + ▾ (10 jenis), per chart (lihat *Chart* di bawah).
- **Tabel data historis** (tombol *Tabel* di bilah atas, menu ▾, atau klik kanan chart): bar chart aktif yang sudah dimuat, **terbaru di atas**: waktu (zona waktu chart), Open, High, Low, Close, perubahan (+abs & %), volume. Bar yang masih berjalan ditandai *berjalan*. Baris dimuat bertahap saat digulir; riwayat lebih lama: geser chart ke kiri lalu buka tabel lagi.
  - **Unduh CSV**: **bar tertutup saja** (bar berjalan tidak ikut), kolom `time_utc,open,high,low,close,volume`, waktu buka bar dalam UTC, nama file `PAIR_TF_dari_sampai.csv`. Siap untuk backtest tanpa bar setengah jadi.
  - Saat **Bar Replay**, tabel (dan CSV) hanya berisi bar sampai titik replay dan diberi tanda REPLAY.
- **Bandingkan** (tombol *Bandingkan*, menu ▾, atau klik kanan): pilih pair lain (pemilih pair yang sama: ketik `eth`, `emas`, `eurusd`, …). Sampai **3 pembanding per chart** digambar sebagai garis % dengan warna sendiri di chart yang sama:
  - normalisasi di bar pertama yang terlihat: jarak naik/turun garis = % perubahan, memakai skala & gambar yang sama; label % di sumbu kanan;
  - legenda: % pair utama dan tiap pembanding sejak bar acuan, harga pembanding di bar yang ditunjuk crosshair, tombol × untuk menghapus;
  - **tanpa data masa depan**: nilai pembanding di bar i = close bar pembanding terakhir yang dibuka ≤ waktu buka bar i (timeframe sama, jadi sudah tutup saat bar i tutup). Celah data (akhir pekan futures vs kripto 24/7) memakai nilai terakhir yang ada. Saat replay pembanding berhenti di titik replay;
  - ikut realtime (satu koneksi: 4 chart × (1 + 3) pair), ikut timeframe & riwayat lama saat chart digeser, tersimpan di tata letak (server & browser). Pair utama tidak bisa menjadi pembanding dirinya sendiri.
- **Aset dari menu lain**: klik ticker atas, baris dashboard, hasil pencarian (Ctrl+K), chip, atau watchlist membuka MARKET › Chart dengan **pair setara** di chart aktif (US500 → ES, US100 → NQ, Gold → GC, Silver → SI, Crude Oil WTI → CL, EURUSD → 6E, USDJPY → 1/6J, EURCAD → SPOT, US 10Y → ZN, USD Index → DXY, Bitcoin → BTCUSDT.P, …). Petanya dibuat server dari katalog pair (`uni` di `/api/chart/symbols`). Aset tanpa pair chart (US 13W) memberi pemberitahuan dan chart tetap.

**Pair: semua bernilai futures (ratusan, gratis tanpa API key)**
- **Kripto**: **semua perpetual Binance USDⓈ-M** yang sedang diperdagangkan (USDT & USDC, mis. `BTCUSDT.P`, `ETHUSDT.P`), diurutkan menurut volume 24 jam. Riwayat diambil dari Binance Futures, harga realtime per transaksi. Kontrak CME `BTC.CME` dan `ETH.CME` juga tersedia.
- **Forex**: **21 futures valas CME**:
  - EURUSD = 6E, GBPUSD = 6B, AUDUSD = 6A, NZDUSD = 6N;
  - EURGBP, EURJPY, EURCHF, GBPJPY, GBPCHF, dan USDCNH;
  - pair USD/xxx dihitung terbalik dari kontraknya: USDJPY = 1 / 6J; begitu juga USDCHF, USDCAD, USDMXN, USDBRL, USDZAR, USDKRW, USDSEK, USDNOK, USDPLN, USDILS. Open/high/low/close dibalik dengan benar: high = 1/low, low = 1/high.
- **Logam**: XAUUSD = emas GC (COMEX), XAGUSD = perak SI, platinum PL, paladium PA, tembaga HG, aluminium ALI.
- **Komoditas**: energi NYMEX (WTI CL, Brent BZ, gas alam NG, bensin RB, heating oil HO), pertanian CBOT/ICE (jagung, gandum, kedelai, minyak & bungkil kedelai, oat, beras, kopi, kakao, kapas, gula, jus jeruk), serta ternak & lainnya (live/feeder cattle, lean hogs, lumber, susu).
- **Indeks**: E-mini US500 (ES), US100 (NQ), US30 (YM), US2000 (RTY), US400 (EMD), JP225 (NKD).
- **Obligasi** (tab baru): T-Note 2/5/10 tahun, Ultra 10Y, T-Bond 30Y, Ultra Bond, Fed Funds 30 hari, SOFR 3 bulan.
- Futures bursa memakai **kontrak kontinu Yahoo `=F`** (kontrak aktif, berpindah saat roll) dengan harga **tertunda ±10 menit**. Keterangan ini tampil di legenda (klik ikon ! untuk penjelasan).
- **Pair yang tidak punya futures gratis tetap ada, berlabel SPOT**: forex silang/eksotik (mis. EURCAD, AUDJPY, USDIDR) dari Pyth atau Yahoo `=X`, serta indeks tunai (DAX, FTSE, HK50, IDX Composite, DXY, …).
- Setiap baris pemilih pair dan legenda chart diberi label **PERP** (perpetual kripto), **FUT** (futures bursa), atau **SPOT**.
- `CHART_MARKET=spot` di `.env` mengembalikan katalog spot lama: Binance Spot, forex & logam spot Pyth, indeks tunai.
- **Gambar & tata letak dari katalog spot lama**:
  - Tata letak dan favorit lama yang masih memakai ID spot (mis. `BINANCE:BTCUSDT`) otomatis membuka pasangan futures-nya.
  - Gambar lama **tidak dipindah otomatis**, karena harga futures berbeda dari spot. Gambar itu tetap tersimpan di pair spot-nya.
  - Pair spot lama yang punya gambar tetap bisa dibuka dari tab **Digambar** di pemilih pair. Pair itu berlabel SPOT dengan keterangan "SPOT versi lama", dan riwayat serta harga spot-nya tetap dimuat.
  - Untuk memakai gambar lama di pair futures, pilih gambar → Ctrl+C → buka pair futures-nya → Ctrl+V. Posisi waktu & harga tetap sama.
- Katalog diperbarui tiap 12 jam. Bila satu sumber gagal, daftar lama yang baik tetap dipakai dan dicoba lagi ±10 menit kemudian.
- **Pemilih pair**:
  - Ketik langsung di chart (mis. `eurusd`, `xau`, `emas`, `minyak`, `btc`) atau klik nama pair.
  - Tab: Semua / Favorit ☆ / Digambar / Kripto / Forex / Logam / Komoditas / Indeks / Obligasi.
  - Ada daftar pair terakhir dibuka dan jumlah gambar per pair.

**Chart**
- Timeframe M1, M3, M5, M15, M30, H1, H2, H4, H6, H12, D1, W1, MN. Tombol timeframe di toolbar bisa diatur dengan ☆ di menu timeframe.
- **Gaya harga di bilah atas chart**:
  - Tombol sekali klik: **Candle · Bar · Line · Area · HA** (Heikin Ashi). Tombol gaya yang aktif menyala.
  - Tombol ▾ di sebelahnya membuka 10 jenis lengkap: Candle, Candle kosong, Heikin Ashi, Bar OHLC, Garis, Garis tangga, Area, Baseline, Kolom, High-Low.
  - Gaya tersimpan per chart. Skala harga bisa otomatis, logaritmik, atau terbalik.
- **Maksimal 4 chart dalam satu menu** dengan 10 tata letak (1 chart; 2 kolom / 2 baris; 3 kolom / 3 baris / 1 besar + 2; grid 2×2, 4 kolom, 4 baris). Sinkron antar chart: crosshair (waktu), pair, timeframe. Tombol ⛶ di judul chart memperbesar satu chart; tombol **layar penuh** (atau Shift+F) mengisi seluruh layar.
- Riwayat 1.000 bar per muat; bar lebih lama dimuat otomatis saat chart digeser ke kiri.
- Simpan gambar chart sebagai PNG atau salin ke clipboard.
- HP: satu chart per layar dengan tab untuk berpindah, menggambar dengan ketukan, cubit untuk zoom.

**Tampilan di semua ukuran layar**
- Tab Chart selalu **mengisi seluruh sisa area konten** di bawah tab MARKET tanpa scroll halaman, dari 1024 px sampai 4K, dan menyesuaikan saat jendela diubah ukurannya. Dialog Tabel data historis juga pas di semua layar, termasuk HP. Tombol **layar penuh** di toolbar (atau Shift+F) mengisi seluruh layar.
- Ukuran tombol, teks, menu, dan dialog mengikuti skala UI terminal (`--u`): tidak pernah lebih kecil dari ukuran dasar dan membesar hingga 1,2× di layar 2K/4K. Teks di dalam chart (sumbu, legenda) diatur sendiri di ⚙ → ukuran teks.
- **Toolbar satu baris** di desktop: bila lebar tidak cukup, bagian toolbar dipadatkan otomatis dengan urutan berikut. Ikon & tooltip tetap ada di setiap tahap.
  1. Label Tabel / Bandingkan menjadi ikon.
  2. Label REPLAY / DATA dan label gaya harga menjadi ikon.
  3. Teks status simpan & tulisan LIVE disembunyikan.
  4. Jarak antar-tombol dirapatkan.
  5. Hanya tombol timeframe aktif yang tetap tampil; semua timeframe ada di menu ▾.
- **Panel alat gambar** yang lebih tinggi dari layar bisa digulir (roda mouse / seret). Tombol ▲ / ▼ muncul di ujung panel bila masih ada alat di atas / bawah.
- Menu & dialog (pengaturan, template, unduh/impor, daftar objek) tidak pernah keluar dari layar. Isinya bergulir, sedangkan tombol aksi (Batal, Impor, Simpan, …) **selalu terlihat** di bawah.
- **HP tegak**: toolbar membungkus ke beberapa baris sehingga semua tombol terlihat tanpa digeser; panel alat gambar dibuka/ditutup dengan ikon pensil. Tombol Tabel & Bandingkan tidak ditaruh di toolbar HP (hemat tempat); keduanya ada di menu ▾ jenis chart dan di tekan-lama / klik kanan chart. Tabel di HP menampilkan waktu, close, % perubahan, dan volume (Open/High/Low ada di tabel desktop dan di CSV). **HP mendatar**: chart otomatis layar penuh (ketuk tombol layar penuh untuk kembali ke tampilan biasa).
- **Replay di HP**: di layar ≤ 400 px bilah replay dipadatkan menjadi 2 baris (kotak tanggal hanya tampil saat memilih titik mulai). Bila chart aktif tersisa kurang dari 120 px tingginya (mis. 4 chart di HP kecil), chart otomatis layar penuh selama replay dan kembali seperti semula setelah **Keluar**. Bila Anda menekan tombol layar penuh sendiri, pilihan Anda yang dipakai.

**Harga realtime per tick**
- **Kripto perpetual**: WebSocket **aggTrade Binance Futures** (setiap transaksi). Bila Binance Futures tidak terjangkau dari jaringan Anda, chart sementara menampilkan harga SPOT Binance dengan keterangan di legenda, lalu kembali ke futures otomatis.
- **Futures bursa** (forex, logam, energi, pertanian, indeks, obligasi): harga Yahoo diambil tiap 5 dtk dan **tertunda ±10 menit** (kebijakan bursa untuk data gratis).
- **Pair SPOT**: forex & logam lewat stream **Pyth Hermes** (±0,4 dtk); indeks tunai lewat Yahoo.
- Satu koneksi per halaman untuk keempat chart; tick digabung per 100 ms. Lampu **LIVE** hijau = tersambung, titik di judul tiap chart = status feed pair itu.
- **Tanpa repaint**: tick hanya membentuk bar yang sedang berjalan. Bar yang sudah tutup diambil ulang dari riwayat sumber (±4,5 dtk dan 65 dtk sesudah bar baru dimulai) dan menggantikan versi dari tick, sehingga bar tertutup sama persis dengan data sumber. Bila tick berhenti lebih dari 30 dtk, chart memuat ulang data tiap 20 dtk.

**Alat gambar (80 alat, setara menu gambar TradingView)**
- **Garis**: garis tren (Alt+T), ray, garis info, garis diperpanjang, sudut tren, horizontal (Alt+H), ray horizontal (Alt+J), vertikal (Alt+V), garis silang (Alt+C). **Channel**: channel paralel, tren regresi, flat top/bottom, channel terpisah. **Pitchfork**: Andrews, Schiff, Modified Schiff, pitchfan.
- **Fibonacci & Gann**: Fib retracement (Alt+F), Fib extension, channel, time zone, fan, time, circles, spiral, arcs, wedge; Gann box, Gann square, Gann fan.
- **Pola**: XABCD, Cypher, ABCD, Head & Shoulders, triangle, three drives, Elliott impulse / correction / triangle / double combo / triple combo, cyclic lines, time cycles, sine line.
- **Prediksi & ukur**: posisi **Long / Short** (target, stop, R/R, ukuran posisi dari saldo & risiko %, status kena target/stop dihitung dari bar sesudah entry), bar pattern, **anchored VWAP**, **fixed range volume profile**, anchored volume profile, price range, date range, date & price range.
- **Bentuk & anotasi**: brush, highlighter, panah (penanda, garis, naik, turun), persegi, persegi diputar, path, lingkaran, elips, poligon, segitiga, busur, kurva, kurva ganda, teks, teks berjangkar, note, price note, pin, callout, comment, price label, signpost, flag, emoji.
- **Alat bantu**: ukur (atau Shift+seret), zoom area, magnet OHLC (lemah / kuat; **tahan Ctrl** = titik presisi tepat di O/H/L/C candle, **tahan Shift** = garis lurus mendatar / tegak — no. 21), **BEBAS** (pergerakan bebas harga & waktu), mode tetap menggambar, kunci semua, sembunyikan semua, **daftar objek** (pilih, sembunyikan, kunci, hapus per gambar), hapus semua gambar pair (bisa di-Undo).
- **Edit**: toolbar melayang (warna, tebal & gaya garis, kunci, sembunyikan, duplikat, depan/belakang, hapus) dan dialog pengaturan per gambar (gaya, teks, level Fibonacci, koordinat, **tampil di timeframe tertentu saja**) dengan pratinjau langsung; Esc/Batal mengembalikan tampilan semula. Undo/Redo (Ctrl+Z / Ctrl+Y), salin-tempel gambar (Ctrl+C / Ctrl+V), Delete, Esc. Klik kanan chart: garis horizontal di harga itu, salin harga, mulai replay dari bar itu, daftar objek, pengaturan.
- Gambar disimpan **per pair** dalam koordinat waktu & harga, jadi tampil di semua timeframe dan di setiap chart yang menampilkan pair yang sama.

**Bar Replay (tanpa kebocoran data masa depan)**
- Tombol **REPLAY** lalu klik bar sebagai titik mulai, atau pilih tanggal & jam. Maju / mundur 1 bar (Shift+→ / Shift+←), putar / jeda (Shift+↓), kecepatan 0,5×–10×, opsi **Semua chart** (semua chart replay pada waktu yang sama). Tombol **Keluar** kembali ke realtime.
- Yang tampil hanya bar yang **sudah tutup pada waktu replay**. Chart dengan timeframe lebih besar hanya menampilkan bar yang sudah tutup (bar H4/D1 yang belum selesai tidak dibocorkan). Harga terakhir, legenda, skala, dan alat berbasis data (posisi Long/Short, VWAP, volume profile) hanya memakai data sampai waktu replay. Tick realtime yang masuk selama replay tidak mengubah tampilan. Timeframe yang dibentuk dari timeframe lebih kecil (mis. H4 dari H1 Yahoo, M3 dari M1 Pyth) tidak pernah dikirim sebagai bar setengah jadi di ujung jendela replay, jadi OHLC bar replay sama dengan bar yang sama di mode realtime.

**Kustomisasi (ikon ⚙)**
- 6 tema siap pakai (Obsidian, Midnight, Terang, Klasik hijau/merah, Monokrom, Samudra) dan pengaturan detail: warna badan / tepi / sumbu candle naik & turun, warna & tebal garis, volume (tampil/tidak, kepekatan), warna latar + gradasi, grid vertikal/horizontal + warna, garis sumbu, warna & ukuran teks, crosshair (warna, gaya), tanda air nama pair, warna seleksi gambar, zona waktu, garis harga terakhir, hitung mundur penutupan bar, legenda OHLC.
- Perubahan langsung terlihat di chart (dialog tidak menutupi chart) dan tersimpan di server, jadi ikut ke perangkat lain.

**SAVE & auto-save ke database**
- Gambar disimpan di `data/terminal.db` **per pemilik**, yaitu admin atau alamat IP user (kolom `owner`: `admin`, `ip:<alamat>`):
  - gambar di tabel `chart_drawing`;
  - template gambar di `chart_tpl`;
  - tata letak & tema (termasuk pembanding tiap chart) di `chart_ws`;
  - profil nama + PIN versi lama tetap di `chart_profile` (hanya untuk daftar admin; tidak dipakai untuk masuk).
- **AUTO** (bawaan aktif): setiap perubahan dikirim ±0,7 dtk setelah perubahan terakhir. Bila AUTO dimatikan, perubahan tetap tercatat di browser (tidak hilang walau halaman tertutup) dan dikirim saat tombol **SAVE** atau **Ctrl+S**. Status di sebelah tombol: `Tersimpan`, `N belum disimpan`, `Menyimpan…`, `Gagal` (dicoba lagi otomatis; perubahan aman di browser). Saat halaman ditutup, perubahan yang belum terkirim tetap dikirim (AUTO) atau browser memberi peringatan (mode manual).
- Sinkron antar-perangkat **dengan pemilik yang sama** (perangkat lain di alamat IP yang sama, atau semua perangkat admin) berjalan tiap 30 dtk dan saat tab aktif kembali: per gambar, **versi terbaru yang menang**. Gambar yang dihapus meninggalkan jejak selama 30 hari supaya tidak muncul lagi dari perangkat lain.
- Tata letak, pair & timeframe tiap chart, jenis chart, favorit, dan tema tersimpan di browser seketika dan di server.

**DATA: unduh cadangan, impor, dan template gambar (setelan seperti TradingView)**
Tombol **Data** (di sebelah SAVE; juga di klik kanan chart) berisi:
- *Unduh cadangan (.json)…*
- *Impor cadangan / template…*
- *Template gambar…*
- khusus admin: *Data chart per IP…*

Semua isi menu ini **hanya menyentuh data pemilik halaman ini** (alamat IP-nya, atau admin):
- cadangan user hanya berisi gambar & template milik alamat IP-nya;
- impor masuk ke data alamat IP-nya sendiri;
- *GANTI* tidak pernah menghapus data IP lain atau data admin.

*Template gambar: simpan "Setelan 1", "Setelan 2", … per alat*
- Setiap gambar punya tombol **Template** (ikon pita) di toolbar melayang, di dialog pengaturan ⚙, dan di klik kanan gambar.
- **Simpan setelan sebagai template…** menyimpan seluruh gaya gambar dengan nama: warna, tebal & gaya garis, level Fibonacci (nilai, warna, tampil/tidak), teks & label, isian, perpanjangan garis, timeframe tampil, dan lainnya. Contoh: Fibonacci "Setelan 1" (garis tebal) lalu "Setelan 2" (garis tipis, level merah). Nama yang sudah dipakai diberi peringatan "akan ditimpa".
- **Memakai template**: pilih di daftar *Tersimpan* (ada contoh warna & level). Dari toolbar atau klik kanan, template langsung diterapkan dan bisa di-Undo (Ctrl+Z). Dari dialog ⚙, template tampil sebagai pratinjau dulu (Batal mengembalikan). Hanya gaya yang berubah; posisi gambar tetap, dan gambar tetap tampil di timeframe yang sedang dibuka.
- **Bawaan ★**: *Jadikan bawaan gambar baru* atau ★ di daftar. Gambar baru alat itu langsung memakai setelan tersebut. *Kembalikan gaya pabrik* mengembalikan gaya asli alat.
- **Kelola template…**: semua template dikelompokkan per alat, dengan filter alat & pencarian nama. Per template: ★ bawaan, **Pakai** (ke gambar yang dipilih), ganti nama, unduh, dan hapus (klik dua kali). Di bawah: **Unduh** semua yang tampil (`chart-template-….json`), **Impor…** file template, dan *+ Simpan setelan gambar ini*.
- Template tersimpan di **database server** (tabel `chart_tpl`) ±0,25 dtk setelah disimpan, tanpa menunggu AUTO. Bila server tidak terjangkau, template ditahan di browser dan dikirim ulang otomatis. Template ikut ke perangkat lain dan ikut file cadangan. Bawaan lama dari versi sebelumnya (dulu tersimpan di browser) otomatis dipindahkan menjadi template "Bawaan" ★.

*Unduh cadangan (.json)*
- Isi yang bisa dipilih: **Gambar** (semua gambar beserta setelan tiap gambar: gaya, teks, level, timeframe tampil, kunci/sembunyi), **Template gambar**, dan **Workspace** (tata letak, pair & timeframe tiap chart, tema, favorit).
- Cakupan: **Semua pair**, **Pair di layar** (bila chart di layar menampilkan lebih dari satu pair), atau **Pair aktif saja**.
- Bila ada perubahan yang belum tersimpan, opsi *Simpan dulu ke database* (bawaan aktif) mengirimnya sebelum mengunduh, jadi file selalu berisi gambar terakhir.
- Nama file: `chart-backup-YYYYMMDD-HHMM.json` (atau `chart-backup-<pair>-…`). File cadangan adalah **isi database CHART dalam format JSON**, bukan file `terminal.db` utuh. Jadi file ini kecil, hanya berisi data CHART (tanpa kunci akses dan tanpa data menu lain), dan bisa digabung ke database terminal lain tanpa menimpa data lain.

*Impor (upload file)*
- Klik *Impor…* lalu pilih file, atau **seret-lepas file ke chart**. Menerima `.json` dan `.json.gz` hasil unduhan (cadangan maupun template), maks. 32 MB (`CHART_IMPORT_MAX_MB`).
- Sebelum ada yang diubah, file diperiksa dulu (**pratinjau**): jenis & tanggal file, isi (gambar, pair, template, workspace), daftar pair, isi database sekarang, item rusak yang dilewati, dan hasil tiap cara impor (berapa yang ditambah / diperbarui / dipulihkan / sama / dihapus).
- **GABUNGKAN (aman, bawaan)**: tidak ada yang dihapus. Isi file ditambahkan; bila gambar yang sama ada di keduanya, versi yang terakhir diubah yang dipakai. Gambar yang pernah dihapus di sini dipulihkan dari file. Mengimpor file yang sama dua kali tidak menggandakan gambar.
- **GANTI dengan isi file**: pair yang ada di file (atau semua pair, bila file berisi semua pair) dibuat sama persis dengan file, jadi gambar lain di cakupan itu dihapus. Untuk template, alat yang ada di file dibuat sama persis. Ada konfirmasi dan opsi *Unduh cadangan database saat ini dulu* (bawaan aktif), sehingga selalu bisa kembali.
- Workspace dari file tidak dicentang otomatis bila tata letak sudah ada, supaya tata letak sekarang tidak tertimpa tanpa sengaja.
- Sesudah impor, chart yang terbuka langsung memuat ulang gambar & template; perangkat lain ikut lewat sinkron. File rusak atau bukan cadangan CHART ditolak tanpa mengubah apa pun. Impor bersifat semua-atau-tidak: batas pengaman gambar per pair & jumlah template diperiksa sebelum ada yang ditulis.

*Pindah terminal / akun / komputer, atau database terhapus*
- **Terminal atau komputer lain**: unduh cadangan di terminal lama, lalu di terminal baru buka MARKET › Chart → **Data** → *Impor…* → pilih file → **GABUNGKAN**.
- **Versi baru di folder baru**: saat start, bila database CHART masih kosong, terminal otomatis mengambil gambar, template, workspace & data user (per IP dan profil lama) dari instalasi terminal sebelumnya di komputer yang sama (lokasi pencarian sama dengan impor riwayat retail, termasuk `RETAIL_IMPORT_DB`). Chart menampilkan pemberitahuan sekali saat ini terjadi. Database yang sudah berisi tidak pernah disentuh, jadi gambar yang sengaja dihapus tidak muncul lagi. Matikan dengan `CHART_IMPORT_PREVIOUS=0`.
- **`data/terminal.db` terhapus dan tidak ada instalasi lama**: impor file cadangan terakhir dengan cara di atas. Sebaiknya unduh cadangan secara berkala.

**Akses admin & user (keamanan)**
- **Pemilik data selalu ditentukan server**:
  - sesi admin memakai pemilik "admin" (atau alamat IP-nya bila `CHART_ADMIN_PER_IP=1`);
  - sesi user memakai alamat IP koneksinya (lihat *Data per alamat IP*); halaman yang terbuka membawa token pemilik bertanda tangan HMAC (berlaku 30 hari) yang dibuat server untuk IP peminta saat chart dibuka; token hanya bisa berisi alamat IP (tidak pernah data admin) dan tidak bisa dipalsukan;
  - pemilik yang dikirim browser tanpa tanda tangan yang sah diabaikan atau ditolak.
  
  Akibatnya, user tidak bisa membaca, mengubah, mengunduh, atau menimpa gambar admin maupun alamat IP lain, termasuk lewat impor cadangan.
- Katalog pair dan riwayat harga terbuka untuk admin & user; data gambar/template/tata letak hanya milik pemiliknya.
- **Khusus admin**: status feed & sumber (`chart/status`), daftar data per IP (`chart/owners`), dan pesan galat teknis. User hanya menerima pesan biasa (`terminal/privacy.py`); alamat IP orang lain tidak pernah dikirim ke user.
- **Perlindungan CSRF**: penyimpanan, impor, dan aksi admin (POST) wajib membawa header `X-Terminal-Chart: 1`.
- **Ukuran unduhan**: berkas chart (±330 KB, ±105 KB terkompresi) baru diunduh saat tab Chart dibuka, sehingga tab Heatmap dan menu lain tidak bertambah berat.

**Pengaturan `.env` (opsional)**: lihat blok `CHART_*` di `.env.example`. Isinya:
- `CHART_MARKET`: futures (bawaan) atau spot;
- realtime & interval Yahoo, jumlah bar per muat, maks. tab realtime `CHART_MAX_CLIENTS` (bawaan 64; tiap tab maks. 16 pair realtime = 4 chart × (1 + 3 pembanding));
- batas pengaman gambar, masa jejak hapus, batas template `CHART_MAX_TEMPLATES`;
- data per alamat IP: `CHART_ADMIN_PER_IP` (0 = semua admin berbagi satu data, bawaan; 1 = admin juga per IP), `CHART_USER_MAX_DRAWINGS`, `CHART_USER_MAX_MB`, `CHART_USER_MAX_TEMPLATES`;
- ukuran file impor `CHART_IMPORT_MAX_MB` dan impor otomatis dari instalasi sebelumnya `CHART_IMPORT_PREVIOUS`;
- host sumber, termasuk `CHART_BINANCE_FAPI` & `CHART_BINANCE_FWS` untuk Binance Futures.

**Batasan (jujur)**
- Binance (Spot & Futures), Pyth, dan Yahoo **belum diuji langsung dari lingkungan pengembangan** (internet diblokir). Yang diuji:
  - format data resmi lewat dunia tiruan;
  - paging riwayat tanpa future leak, kebalikan USDJPY = 1/6J yang tepat, fallback futures → spot dan Pyth → Yahoo;
  - penyimpanan & sinkron per alamat IP, isolasi data antar-IP & admin, IP berganti saat halaman terbuka, header IP palsu dari jaringan lokal, hak akses + CSRF;
  - Tabel/CSV (bar tertutup saja) dan Bandingkan (as-of tanpa bocoran, termasuk uji mutasi), peta aset → pair;
  - stream tick;
  - seluruh UI di Chromium (desktop + HP).
- **Futures bursa (Yahoo `=F`)**:
  - Harga **tertunda ±10 menit** dan tidak per tick.
  - Kontrak kontinu **melompat saat roll** (pergantian bulan kontrak), jadi harga bisa sedikit berbeda dari harga spot atau CFD broker MT5 Anda.
  - Forex futures memakai kutipan bursa (mis. 6E = USD per EUR). Untuk pair USD/xxx, chart menampilkan kebalikannya.
- **Binance Futures** diblokir di beberapa negara/jaringan. Bila tidak terjangkau, kripto otomatis memakai harga SPOT Binance dengan keterangan di legenda.
- **Gambar dari katalog spot lama** (mis. di `BINANCE:BTCUSDT`) tidak dipindah otomatis ke pair futures-nya. Buka pair spot lamanya dari tab **Digambar**, lalu salin per gambar (Ctrl+C / Ctrl+V) bila perlu. Emas/perak spot lama (`FX:XAUUSD`/`FX:XAGUSD`) hanya bisa dibuka bila daftar Pyth terjangkau.
- **Data per alamat IP mengikuti jaringan, bukan orangnya**:
  - IP berganti (HP pindah Wi-Fi ↔ data seluler, IP rumah dinamis dari ISP, VPN) → setelah muat ulang chart membuka data IP baru (kosong). Data IP lama tetap tersimpan: buka lagi dari jaringan yang sama, atau unduh cadangan (*Data → Unduh*) lalu impor di IP baru; admin juga bisa mengunduhnya lewat *Data chart per IP…*.
  - Banyak orang di belakang satu IP publik (kantor, warnet, operator seluler dengan CGNAT) **berbagi data chart yang sama**. Bila itu tidak diinginkan, beri tiap orang cadangan sendiri atau pakai jaringan berbeda.
  - IPv6 dikelompokkan per /64 (satu jaringan rumah / HP).
  - Profil nama + PIN versi lama tidak bisa dibuka lagi oleh user; datanya diunduh admin lalu diimpor user. Data yang dihapus admin tidak bisa dikembalikan, kecuali dari file cadangan.
- Pair SPOT forex & logam dari Pyth adalah harga agregat banyak penyedia. Forex & logam spot tidak punya volume.
- Bila Pyth tidak terjangkau, pair forex SPOT otomatis memakai Yahoo selama 10 menit (catatan tampil di chart).
- Riwayat timeframe kecil dibatasi sumber: Yahoo M1 ±30 hari, M5–M30 ±60 hari, H1 ±2 tahun. Binance & Pyth jauh lebih panjang.
- Di HP tegak yang sangat sempit (lebar 320 px), toolbar chart membungkus menjadi beberapa baris supaya semua tombol tetap terlihat. Akibatnya area chart di sana lebih pendek, dan replay di sana biasanya otomatis memakai layar penuh (lihat *Replay di HP*).

## Keamanan: dua kunci akses (admin & user)
Alamat Cloudflare bersifat publik, jadi website dijaga kunci akses. Ada **dua kunci**:
- `ADMIN_KEY` — developer: semua menu + kontrol SIGNAL + halaman INSIDE/ANALISIS + peringatan sumber bermasalah.
- `USER_KEY` — pengguna biasa: semua menu, SIGNAL hanya-baca, tanpa peringatan sumber bermasalah.

Bila kosong, dibuat acak sekali dan disimpan di `data/access_key.txt` (admin) dan `data/user_key.txt` (user). Saat start, `main.py` mencetak **dua alamat** (admin dan user), masing-masing sudah memuat kuncinya. Buka alamat berkunci sekali: server memasang cookie sesi (HttpOnly, berisi peran + HMAC, bukan kunci itu sendiri) lalu menghapus kunci dari bilah alamat. Semua file website dan `/api/*` tertutup tanpa kunci/cookie; endpoint analisa/kontrol/status hanya untuk admin (403 untuk user).
- `ACCESS_KEY` (lama) tetap dianggap kunci admin bila `ADMIN_KEY` kosong. `ADMIN_KEY=none` (atau `ACCESS_KEY=none`) mematikan penjagaan (semua orang = admin). `USER_KEY=none` mematikan akses user.
- `USER_KEY` yang sama dengan kunci admin diabaikan (diganti kunci acak) dan diberi peringatan di banner, supaya user tidak pernah mendapat akses admin.
- **LOGOUT** (tombol kanan atas, juga di command palette): menghapus cookie sesi di browser itu, lalu terminal menampilkan halaman input kunci lagi (admin maupun user). Notifikasi terminal di perangkat itu ikut dimatikan; watchlist & pengaturan tampilan tetap tersimpan. Kunci tidak berubah — untuk mencabut sesi di SEMUA perangkat sekaligus, ganti `ADMIN_KEY` / `USER_KEY` di `.env` lalu jalankan ulang. Tombol tidak tampil bila penjagaan dimatikan (`ADMIN_KEY=none`).
- **Info diagnostik hanya untuk admin** (`terminal/privacy.py`, disaring di server): user tidak menerima daftar endpoint/menu yang gagal (popup DATA TERSIMPAN hanya menampilkan ringkasan per menu), teks error teknis (nama exception, URL/host sumber, kode HTTP, timeout, path), status per sumber/feed (panel sumber SQUAWK, baris sumber THINKING), maupun lokasi database. Pesan penjelasan biasa (mis. "pair tidak dipantau") tetap tampil. Data pasar, analisa yang memang untuk user, berita, dan log bot tidak berubah.

## Muat-awal & data tersimpan (database)
- **Saat start (tahap 1, ditunggu):** semua menu beserta setiap tab/negara/kelas aset di dalamnya dimuat paralel dan disimpan di `data/terminal.db` (±110 data). Progres tercetak per item. Batas `PRELOAD_TIMEOUT` (300 dtk) mencegah satu sumber yang macet menahan alamat selamanya; sisanya selesai di latar belakang.
- **Tahap 2 (latar belakang):** ekor panjang — riwayat semua simbol, setiap instrumen COT, setiap kontrak futures, semua ETF sektor, semua aset Quant, pasangan negara Compare, mitra dagang (±450 data). Tidak menahan apa pun.
- **Pengunjung baru / masuk ulang:** semua dilayani langsung dari snapshot (±beberapa ms), tanpa memuat sumber satu per satu. Kombinasi yang belum pernah dimuat dihitung sekali saat diminta lalu ikut tersimpan.
- **Restart:** snapshot dibaca dari database, jadi program langsung siap; data lama diperbarui diam-diam di latar belakang (`PRELOAD_FORCE=1` memaksa menunggu muat-ulang penuh).
- **Pembaruan otomatis:** tiap data punya TTL sendiri (harga 60-120 dtk, berita 60-90 dtk, makro/bank sentral 10-15 mnt, COT 1 jam, dst.). Yang melewati TTL diperbarui di latar belakang; pengunjung tidak pernah menunggu.
- **Aman terhadap sumber mati:** hasil yang gagal/kosong tidak pernah menimpa snapshot yang masih baik (dashboard mempertahankan panel terakhir yang baik); sumber yang gagal dicoba ulang dengan jeda bertahap (30 dtk → 15 mnt).

## Kredensial: tidak ada yang wajib
Tidak ada API key berbayar atau langganan di platform lain. Dua pendaftaran **gratis** bersifat opsional: AISStream (`AISSTREAM_API_KEY`, kapal global) dan akun Myfxbook (`MYFXBOOK_EMAIL`/`MYFXBOOK_PASSWORD`, sentimen retail). Opsional juga: kunci Windy Webcams API (`WINDY_API_KEY`, webcam tambahan di LIVE CAM; periksa paket & ketentuannya di situs Windy) — tanpa kunci, LIVE CAM tetap berjalan penuh lewat siaran YouTube.

### AI lokal (Ollama, tanpa key)
Narasi Catalyst/Research ditulis model lokal `gemma3:1b` (±0,8 GB; ganti lewat `OLLAMA_MODEL`, alternatif ringan: `qwen2.5:1.5b`, `llama3.2:1b`). Narasi dibuat di latar belakang, **disimpan**, dan hanya ditulis ulang bila headline berubah — membuka menu tidak memicu AI. Tanpa Ollama (atau `LLM_ENABLED=0`) aplikasi tetap jalan penuh dengan ringkasan otomatis berbasis aturan. Ollama selalu dijalankan dengan **prioritas CPU "di bawah normal"** — juga bila `ollama serve` dinyalakan aplikasi Ollama sendiri (ikon tray) — sehingga saat AI menulis, website & tunnel tetap didahulukan (`OLLAMA_LOW_PRIORITY=0` mematikannya). Model memakai ±1 GB RAM selama dimuat; di VPS dengan RAM ≤ 4 GB pertimbangkan `LLM_ENABLED=0`.

## Sumber data (semua gratis, tanpa key)
Setiap data punya **rantai cadangan**; satu sumber yang gagal tidak mengosongkan tampilan. Bila tidak ada sumber gratis yang menyediakan suatu angka, tampilan menulis alasannya (bukan "n/a" atau grafik kosong).

| Modul | Sumber (urutan prioritas) |
|---|---|
| Macro (AS) | FRED (`fredgraph.csv`; jalur lama `/data/<id>.txt` sudah dihapus FRED — 404) |
| Macro (negara lain) | IMF DataMapper → World Bank (tahunan); pasar mingguan (indeks/FX/yield 10Y) dari Yahoo; COT mata uang dari CFTC. Tiap negara punya tabel sendiri |
| Regime / Compare | z-score FRED (AS) → IMF/World Bank (negara lain) |
| Central Bank – suku bunga | BIS → FRED |
| Central Bank – yield | AS: FRED → US Treasury → Yahoo · Euro: ECB → FRED/OECD · Jepang: MOF (beberapa URL kandidat; URL berubah/404 tidak lagi membuat status merah) → FRED/OECD · Kanada: Bank of Canada · Australia: RBA · Swiss: SNB · Inggris: Bank of England IADB (5/10/20Y) → FRED/OECD · Selandia Baru: FRED/OECD 10Y + pasar uang 3M (bulanan) · China & Indonesia: ADB AsianBondsOnline (10Y harian + spread 2s10s → 2Y) → pasar uang 3M (FRED/OECD, bulanan) · cadangan: worldgovernmentbonds.com. Stooq dihapus (tidak lagi bisa diakses tanpa key). Kolom dipilih dari label tenor, bukan nomor seri hafalan |
| Berita cepat | Walter Bloomberg via X API / RSS milik Anda (opsional), FinancialJuice RSS, Bloomberg RSS resmi (markets, economics, politics, technology, industries) |
| Central Bank – lainnya | Inflasi/suku bunga riil (FRED/IMF/WB), **neraca bank sentral ke-10 negara**: AS/Jepang FRED mingguan, Euro ECB → FRED, lalu **BIS *Central bank total assets*** (bulanan, mata uang lokal) untuk semua negara, CDS (scrape worldgovernmentbonds, best-effort), RSS resmi + Google News |
| Fiscal | IMF DataMapper (WEO + Fiscal Monitor: utang bruto/neto, saldo total/primer/struktural, pendapatan, belanja, bunga utang, PDB USD — termasuk proyeksi) → World Bank → BIS (utang/PDB; juga menggantikan seri World Bank yang basi > 3 tahun); US Treasury FiscalData (utang harian & TGA). Semua negara mendapat kartu & grafik yang sama. Data IMF yang berhasil disimpan 120 hari, jadi gangguan IMF sesaat tidak lagi menggantinya dengan data cadangan yang jarang. Negara tanpa data publik sama sekali disembunyikan dari tab (bila ≥3 negara punya data) |
| Fiscal – lelang | AS: FiscalData (jadwal + hasil) → TreasuryDirect; negara lain: kalender TradingView (judul *Auction/Tender*, nilai = yield hasil) → ForexFactory. Panel menampilkan tab **Mendatang** dan **Riwayat**; negara tanpa data lelang tidak menampilkan panelnya |
| Market, Quant, Futures, ETF, Financials | Yahoo Finance via `yfinance` (tidak resmi) |
| Market Intelligence | **110 feed** (dulu 62). Tambahan gudang informasi bot: rilis resmi **Bank of Japan, RBA, BIS (press + pidato bank sentral), BLS & BEA (data resmi AS), NY Fed Liberty Street**; RSS **NYT Business/Economy, The Guardian, The Economist, FT Markets, WSJ (Business/Economy/World), MarketWatch Real-time, Sky News Business, DW Business, NPR Economy, Fox Business, Politico Economy, Nikkei Asia, Economic Times, Investing.com (Economy/Indicators/Commodities), Calculated Risk, Mining.com, Decrypt, CNN Indonesia, Liputan6, Detik Finance**; topik Google News: data AS (CPI/PCE/NFP/klaim/GDP), keputusan bank sentral, BoJ/PBoC, RBA/RBNZ/SNB/BoC, obligasi, tarif, IMF/World Bank/OECD, data China & Eropa, gas alam, AP, Yahoo Finance, Barron's, Bank Indonesia/BPS, IDX Channel/Investor/Katadata. Akurasi untuk bot: item dari sumber **resmi** ditandai `off` (bobot katalis 2×, tier-1 1,5×), judul sama dari beberapa penerbit dicatat sebagai **konfirmasi lintas sumber** (`sources` di katalis). Feed sebelumnya:  RSS langsung (BBC, MarketWatch/WSJ, Investing, Al Jazeera, CoinDesk, Cointelegraph, EIA, Rigzone, CNBC Indonesia, Kontan, Antara, Tempo) + rilis resmi Fed/ECB/BoE/BoC + Google News per situs (Reuters, Bloomberg, FT, WSJ, CNBC, Nikkei Asia, SCMP, FXStreet, investingLive, Kitco, OilPrice, The Block/Decrypt, Bisnis.com) + topik Google News; klasifikasi rule-based (hanya judul BARU yang diklasifikasi, di thread parser — dulu setiap putaran mengklasifikasi ulang ribuan judul duplikat di event loop: diukur 387 ms server tertahan per putaran dengan 110 feed, kini ≤ 55 ms; putaran rutin 53 ms); narasi: Ollama. Jadwal per feed: Google 5 mnt, bank sentral/lembaga resmi 15 mnt, media tambahan 5 mnt, RSS lain 90 dtk; maks. 8 feed per host per putaran 15 dtk (puluhan kueri Google News tidak dikirim sekaligus) |
| Polymarket (pasar prediksi, pendukung bot) | `gamma-api.polymarket.com` (publik, tanpa key; tidak ditampilkan) — lihat bagian *Polymarket* |
| Market Participant | CFTC Public Reporting (API) → cadangan arsip resmi per tahun `www.cftc.gov/files/dea/history` (TFF & Disaggregated; isi identik); **retail**: Myfxbook (opsional, polling 20 menit; riwayat lama diimpor dari database terminal sebelumnya saat start) + posisi trader kecil CFTC *non-reportable* (±5 tahun mingguan, tanpa key) sebagai riwayat langsung |
| Geopolitical Risk | AI-GPR (Iacoviello), berita ter-geolokasi, GDELT 2.0 (file ekspor 15 menit), IMF PortWatch. **Globe 3D negara berwarna** dihitung lokal: titik event dicocokkan ke poligon negara (`world.geojson`), skor = keparahan × kategori × kesegaran |
| Maritime / AIS | IMF PortWatch (pelabuhan, kunjungan kapal harian, rute, choke point); Digitraffic Finlandia (Baltik); global opsional via AISStream; insiden dari berita |
| Live Cam (DASHBOARD, GEO, menu LIVE) | Katalog 493 titik / 201 negara (`providers/livecat.py`) → halaman publik YouTube (cek video live & boleh di-embed) → pencarian YouTube filter *Live* per tempat (cache 30 mnt, `LIVECAM_TTL`) → opsional Windy Webcams API (`WINDY_API_KEY`). Tanpa key |
| TV berita dunia | 146 channel 24 jam / 47 negara + 12 channel bawaan: halaman `/live` & RSS publik YouTube (sama seperti LIVE NEWS TV), dicek bergilir (`LIVETV_WORLD_TTL`) |
| CCTV resmi (GEO zoom, menu LIVE) | TfL Unified API (`api.tfl.gov.uk`), data.gov.sg traffic-images, Digitraffic weathercam, DATA.GOV.HK (TD), NYC DOT/TMC webcams, Caltrans CWWP2 (12 distrik), DriveBC webcams API, 511 Ontario & 511 Alberta API v2, NZTA trafficnz, Autobahn GmbH (`verkehr.autobahn.de`). Semua publik tanpa key; gambar diproksi server dari host resmi saja |
| Tautan webcam (GEO zoom) | OpenStreetMap lewat Overpass API (`contact:webcam`, `webcam`, `surveillance=webcam`; cache 24 jam per ubin 2°), hanya tautan |
| Pentagon Pizza Index | PizzINT (`pizzint.watch`, dasbor publik, tanpa key; cache 10 mnt). Riwayat jam-minggu disimpan terminal 35 hari. Saat angka live kosong: DOUGHCON resmi PizzINT + keramaian normal jam ini (Google popular times dari respons yang sama) |
| Bencana alam & cuaca antariksa | NASA EONET v3 (20 hari), GDACS event list (EQ/TC/FL/VO/DR/WF), NOAA SWPC `noaa-scales.json` — publik, tanpa key. Tampil di layer RISK (globe GEO & DASHBOARD) + kartu BENCANA ALAM; GDACS oranye/merah juga ke Market Hotspot Index |
| Internet & kerentanan | IODA (Georgia Tech, ringkasan gangguan per negara 24 jam), CISA KEV (katalog JSON resmi) — publik, tanpa key |
| Travel advisory | US State Department RSS (`travel.state.gov`), level 1–4; perubahan level dicatat terminal 60 hari |
| Bandara AS | FAA NAS Status (`nasstatus.faa.gov`, XML publik) |
| Sentimen kripto | Crypto Fear & Greed Index (`api.alternative.me/fng`, publik) |
| Gempa signifikan | USGS Earthquake Hazards (`earthquake.usgs.gov` feed GeoJSON *4.5_day*, publik, tanpa key; cache 5 mnt + persisten). Hanya konteks hotspot/globe |
| Airplane (globe) | adsb.lol `/v2/mil` + `/v2/sqk/7700` (ADS-B, ODbL, tanpa key; maks. 500 permintaan/hari), bandara FlightRadar24 via IMF |
| Cyber (globe) | ransomware.live API publik (korban per bulan, serangan yang diberitakan pers) + berita siber |
| Supply Chain | BACI (CEPII) lewat OEC Tesseract, tanpa key. Euro Zone = jumlah 20 anggota, tanpa perdagangan antar-anggota |
| Peta | Natural Earth lokal (`vendor/world.geojson`); globe: d3-geo (ISC) dibundel lokal `vendor/d3-geo.min.js`, dimuat hanya saat menu Geopolitical dibuka |

### Polymarket (data pendukung bot, tidak ditampilkan)
Pasar prediksi dengan uang sungguhan (perang/gencatan senjata, Fed, tarif, minyak, China–Taiwan, kripto). Tiap 10 menit diambil pasar aktif teramai per tema (geopolitik, Timur Tengah, Rusia–Ukraina, China/Taiwan, Fed, ekonomi, tarif, minyak, kripto); pasar yang hampir pasti (Yes < 3% / > 97%) atau sepi (< $5.000/24 jam) diabaikan.
- **Dominan BELI / JUAL**: harga "Yes" hanya bergerak karena order yang tereksekusi → Yes **naik** 24 jam (≥ 1 poin) = pembeli dominan (BELI), **turun** = penjual dominan (JUAL). Dominasi tema/keseluruhan = porsi **volume 24 jam** di pasar yang dibeli vs dijual.
- **Arah untuk bot** (driver fundamental baru "Polymarket", bobot 10% di tiap gaya): *risk* (Yes = gencatan/kesepakatan/akhir blokade → risk-on; invasi/perang/resesi/blokade → risk-off), *Fed* (Yes = pemangkasan → dovish; kenaikan/tanpa pemangkasan → hawkish), *kripto* (reach/above → naik; dip/below → turun). Skor = perubahan Yes 24 jam berbobot volume. Peta per aset: indeks & kripto ikut risk-on, emas berlawanan risk-on & ikut Fed dovish, minyak naik saat risk-off, USD menguat saat Fed hawkish, JPY/CHF melemah saat risk-on.
- Hanya dipakai bot di latar belakang: tidak ada menu/tab dan tidak masuk feed berita. Pasar diambil per tema secara berurutan (jeda 1 dtk) karena sebagian VPS menolak koneksi paralel ke host ini. Kegagalan Polymarket tidak dihitung di lencana "sumber bermasalah" (bot cukup berjalan tanpa driver ini).

### Keandalan sumber (circuit breaker)
- Pemutus 404/403 kini per **sumber daya** (host + path + query). Dulu kuncinya tanpa query, sehingga satu seri FRED yang tidak ada (`fredgraph.csv?id=...` → 404 tiga kali) **mematikan SEMUA seri FRED selama 6 jam** — penyebab makro AS kosong & timeout preload.
- Timeout: paling banyak **satu** ulangan (dulu 3× 25 dtk + percobaan TLS Chrome ≈ 100 dtk per permintaan). Host yang tidak menjawab 3 percobaan berturut-turut **dijeda** 2 → 30 menit: permintaan berikutnya langsung memakai data tersimpan/cadangan.
- Kontrak futures mengikuti siklus bulan resmi bursa (mis. ZB/ES/6E: Mar/Jun/Sep/Des) dan dimulai bulan depan (kontrak bulan berjalan sering sudah kedaluwarsa). Pesan yfinance "symbol may be delisted" tidak lagi membanjiri konsol.

### Cache sumber (lapisan bawah)
Di bawah snapshot, setiap pemanggilan sumber juga ber-cache di memori **dan** SQLite (stale-while-revalidate), dan klien browser menyimpan tampilan terakhir per menu; layar hanya digambar ulang bila server melaporkan data berubah (`/api/rev`, dicek tiap 25 dtk). Tombol **"N sumber bermasalah"** hanya menghitung sumber yang benar-benar mengganggu data (*Perlu perhatian*, *Cadangan aktif*, *Feed opsional tidak aktif*, *Dinonaktifkan sementara* oleh circuit breaker). Situs yang menolak klien biasa dicoba ulang dengan sidik jari TLS Chrome bila `curl_cffi` terpasang (`pip install curl_cffi`).

## Memeriksa sumber dari komputer Anda
```
python -m terminal.selfcheck
```
Mencetak `[OK]/[GAGAL]` untuk setiap sumber dan setiap adapter yield per negara (dengan pesan error), plus status Ollama. Kirim keluarannya bila ada yang gagal — itu cara tercepat menyesuaikan sumber yang diblokir/berubah format di jaringan Anda.

## Batasan yang perlu diketahui
- **Sumber live belum diuji langsung** (lingkungan pengembangan memblokir hampir semua situs data). Yang diuji: seluruh parser dengan fixture berformat resmi, rantai cadangan, rute API dengan data tiruan berbeda per negara, dan seluruh UI di Chromium (desktop + emulasi HP). Parser Bank of Canada, RBA, SNB, MOF Jepang, ECB, dan worldgovernmentbonds dibuat dari format yang dikenal dan dapat berubah; `selfcheck` menunjukkan mana yang perlu disesuaikan.
- **LIVE NEWS TV & 48 feed berita baru belum diuji ke situs aslinya** (lingkungan pengembangan memblokir youtube.com & situs berita). Yang diuji: pengurai halaman /live & RSS YouTube dengan contoh berformat resmi, validasi input, endpoint, dan seluruh UI dengan pemutar YouTube tiruan. Channel yang ID/handle-nya berubah tampil "?" / OFFLINE di daftar dan bisa diganti lewat kolom *Tambah*; feed baru yang gagal ditandai opsional (tidak memunculkan "sumber bermasalah") dan terlihat di status sumber (admin).
- **Webcam dunia, TV dunia & gempa USGS belum diuji ke situs aslinya** (lingkungan pengembangan memblokir youtube.com, api.windy.com & earthquake.usgs.gov). Yang diuji: pengurai hasil pencarian & halaman watch YouTube dengan contoh berformat resmi, halaman persetujuan cookie (ditolak dengan jelas), validasi ID, pemeringkatan hasil (webcam vs berita/game), pengurai GeoJSON USGS (data rusak dibuang), skor hotspot & rencana AUTO, seluruh endpoint, dan UI dengan pemutar YouTube tiruan. Siaran webcam YouTube sering berhenti/berganti ID; titik tanpa siaran live ditandai dan dilewati AUTO. Kualitas & ketersediaan webcam bergantung pada pemilik siaran (bukan terminal).
- **Sumber dunia baru (no. 17) belum diuji ke situs aslinya** (lingkungan pengembangan memblokir semua host luar): PizzINT, NASA EONET, GDACS, NOAA SWPC, IODA, CISA KEV, travel.state.gov, FAA, alternative.me, 11 API CCTV resmi dan Overpass. Yang diuji: pengurai dengan contoh berformat resmi (baris rusak/basi/masa depan dibuang), daftar putih host gambar, endpoint, privasi, dan UI di Chromium (zoom globe → kamera → gambar CCTV di panel). Format sumber bisa berubah; sumber yang gagal hanya membuat bagiannya kosong. PizzINT bukan data resmi Pentagon (keramaian gerai dari Google Popular Times) — **hipotesis**, bukan fakta. Jumlah & cakupan CCTV resmi bergantung pada operatornya; negara tanpa CCTV resmi terbuka tetap punya webcam katalog / Windy / OSM / pencarian tempat bebas.
- `install.bat` ditulis dengan logika inti di Python (`tools/installer.py`, diuji di Linux); skrip `.bat` itu sendiri belum bisa dijalankan di lingkungan pengembangan (bukan Windows).
- Yield 2Y Indonesia tidak ada (Indonesia tidak menerbitkan benchmark 2Y) dan Inggris (BoE IADB tanpa seri 2Y harian; dipakai 5Y). Yield obligasi pemerintah **China & Indonesia** belum ada dari sumber data terbuka (situs penyedianya memuat data lewat API internal) — ditampilkan suku bunga pasar uang 3M (OECD) dan alasannya. CDS best-effort.
- Yahoo Finance dan TradingView gratis tetapi tidak resmi; format bisa berubah. Data di-cache sehingga jumlah pengguna tidak menambah request ke sumber.
- AIS tanpa key hanya Baltik/Eropa Utara; transit choke point global tetap tersedia lewat PortWatch.
- Rating kredit di Fiscal statis (`universe.py`, `RATINGS`).
- Tunnel Cloudflare "quick" gratis, tanpa jaminan uptime.

## Uji
(menu Signal: `tests/test_signal.py`; menu Heatmap & Footprint: `tests/test_heatmap.py` + UI `tests/ui_heatmap_check.py`; MARKET › Chart: `tests/test_chart.py` + UI `tests/ui_chart_check.py`, `tests/ui_chart_data_check.py` & `tests/ui_chart_layout_check.py`)
```
pip install pytest pytest-asyncio
python -m pytest tests                       # ±680 tes (termasuk test_live_world.py, test_livetv_news.py, test_signal_orders_flow.py, test_one_orphan_orders.py, test_gpr.py, test_realtime.py, test_chart.py): tema & alat (font lokal, login, pembersihan Polymarket), terminal SERVER (satu terminal + agent, start.bat, pengawas tunnel, panel), keandalan (DB, http, watchdog, Polymarket), kunci akses & dua peran, kontrol/runner/menu SIGNAL, snapshot/preload, uji menyeluruh semua menu, cache, parser, fallback, geo, installer
python tests/run_mock_server.py &            # server dengan dunia tiruan (tanpa internet)
# atau jalur lengkap main.py (preload + tunnel + banner) dengan cloudflared palsu:
#   CLOUDFLARED_PATH=tests/fake_cloudflared_reg.sh python tests/run_mock_main.py 8790   (di konsol: panel TERMINAL SERVER)
# tata letak 7 jendela (rencana posisi, OS apa pun): python tools/arrange_terminals.py --print
python tests/ui_check.py ./shots             # uji UI Chromium 15 menu (termasuk LIVE TV & WEBCAM) + SIGNAL (pip install playwright; playwright install chromium)
# uji tema & alat (palette, watchlist/alert, kalkulator, ponsel): MOCK_KEYS=1 python tests/run_mock_server.py 8765 &  python tests/ui_tools_check.py ./shots
# uji notifikasi (izin, service worker, push saat tab terbuka/ditutup, per browser): python tests/ui_notify_check.py ./shots
# uji logika agent (katalis, kejadian mendadak, reaksi harga, konteks dunia, pemicu analisa ulang): python -m pytest tests/test_agent_world.py
# uji peta THINKING (bola sinyal bergerak di kabel, tidak pernah diam di kiri atas): python tests/ui_think_check.py ./shots
# uji Catalyst Map & globe 3D (render, sorot jalur, panel detail, ponsel; globe: putar, zoom, tooltip, waktu gambar, 4 layer tanpa HAZARD, titik & kartu BENCANA ALAM di RISK, SEMUA/RINGKAS): python tests/ui_map_globe_check.py ./shots
# uji DASHBOARD (globe 4 layer sama dengan GEO RISK + data bencana di layer Risk, pemilih negara Macro Regime, HIGH saja, tombol Pizza Index berlogo di bar atas: rasio/level/hipotesis, panel + skala level, Esc, lepas saat pindah menu, sumber tanpa angka live = "—" + alasan tanpa teks "null", ponsel): python tests/ui_dashboard_check.py ./shots
# uji LIVE NEWS TV + LIVE CAM di dashboard (YouTube tiruan: mode LIVE TV/CAM/TV+CAM & diingat, 4 layar, audio, ducking saat notifikasi, fallback embed, tambah channel, fullscreen, ponsel): python tests/ui_livetv_check.py ./shots
# uji sumber dunia baru (Pizza Index: skor, jam lembur & DST, pembanding minggu lalu tanpa data masa depan; EONET, GDACS + kejadian hotspot, SWPC, IODA, CISA KEV, travel advisory, FAA, Fear & Greed; CCTV 11 sumber: daftar putih host, area & cluster, garis tanggal, proxy gambar; tautan OSM aman; cari tempat bebas; endpoint & privasi): python -m pytest tests/test_world_sources.py
# uji perbaikan sumber (Cyber sebagian gagal, ETF holdings kosong = gagal, cam terdekat, status CADANGAN AKTIF Binance, DoH lewat IP, Pizza DOUGHCON + keramaian normal): python -m pytest tests/test_source_fixes.py
# uji LIVE TV & WEBCAM (katalog 201 negara, pengurai pencarian/halaman YouTube, pemeringkatan webcam, Windy, hotspot tanpa data masa depan, AUTO + pin + histeresis, gempa USGS, endpoint, hotspot tidak dipakai sinyal): python -m pytest tests/test_live_world.py
# uji kecepatan menu SIGNAL & tab order (server dibuat lambat 2,5 dtk): python tests/ui_signal_speed_check.py ./shots
# uji ketahanan UI (bolak-balik menu 25x: pemutar Live TV dihentikan, listener/timer tidak menumpuk, memori JS stabil): python tests/ui_soak_check.py 25
# uji berita realtime ujung-ke-ujung (server sungguhan + Chromium; latensi server -> SQUAWK/Live Feed/notifikasi, cadangan polling): python tests/ui_realtime_check.py
# uji penjaga & stabilitas (restart otomatis, link Cloudflare tetap sama, Ctrl+C dua kali, jendela ditutup, crash.log, RAM): python -m pytest tests/test_lifecycle.py
# uji MARKET › Chart (tab Chart tanpa Overview, pair futures, gaya harga, realtime, 80 alat gambar, replay tanpa future leak, 4 chart, pengaturan, SAVE manual/auto, HP, Tabel + CSV bar tertutup, Bandingkan tanpa bocoran & tersimpan, aset dari ticker, tombol BEBAS + Ctrl titik presisi + Shift garis lurus, data per alamat IP tanpa login: IP lain & admin tidak melihat, IP berganti saat halaman terbuka, admin unduh/hapus per IP): MOCK_KEYS=1 python tests/run_mock_server.py 8765 &  python tests/ui_chart_check.py ./shots
# uji DATA chart (template Setelan 1/2, bawaan ★, kelola, unduh cadangan, impor GABUNGKAN/GANTI + pratinjau, .json.gz, file rusak, seret-lepas, HP, data per alamat IP): MOCK_KEYS=1 python tests/run_mock_server.py 8765 &  python tests/ui_chart_data_check.py ./shots
# uji tampilan tab Chart di 24 ukuran layar (1100×600 s.d. 3840×2160, tablet, iPhone/Pixel/Galaxy/iPad tegak & mendatar: mengisi layar di bawah tab MARKET, toolbar, panel alat, 4 chart, replay, layar penuh, menu & dialog tidak terpotong): MOCK_KEYS=1 python tests/run_mock_server.py 8765 &  python tests/ui_chart_layout_check.py ./shots
# uji peran admin vs user (server dengan dua kunci tiruan):
#   MOCK_KEYS=1 python tests/run_mock_server.py 8765 &  python tests/ui_roles_check.py ./shots
```

- **Tunnel Cloudflare asli tidak bisa diuji di lingkungan pengembangan** (tanpa internet); alur tunnel diuji dengan `cloudflared` palsu yang mencetak alamat seperti aslinya. Pembuatan alamat nyata memakai kode tunnel yang sama dengan versi sebelumnya.
