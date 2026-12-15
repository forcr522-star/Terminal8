"""Menu CHART (khusus admin): chart multi-pair ala TradingView tanpa batas jumlah gambar.

  settings.py  pengaturan (.env) & tabel timeframe
  symbols.py   katalog ratusan pair: kripto Binance Spot, forex & logam spot (Pyth), indeks & komoditas (Yahoo)
  history.py   riwayat OHLC per sumber (+ agregasi timeframe yang tidak tersedia langsung), muat mundur bertahap
  live.py      harga realtime per tick (WebSocket Binance, stream Hermes Pyth, polling Yahoo) -> SSE ke browser
  db.py        penyimpanan gambar (drawing) per pair & workspace di SQLite (data/terminal.db, tabel chart_*)
  routes.py    endpoint /api/chart/... (semuanya admin saja)
"""
