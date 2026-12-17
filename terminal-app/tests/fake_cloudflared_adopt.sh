#!/bin/sh
# cloudflared palsu (uji pengambilalihan tunnel): URL unik per proses + "Registered tunnel connection", lalu tetap hidup.
# Tanpa exec, sehingga daftar proses tetap menunjukkan *cloudflared* (pemeriksaan sebelum diambil alih).
echo "2026-12-02T00:00:00Z INF Requesting new quick Tunnel on trycloudflare.com..."
echo "2026-12-02T00:00:00Z INF |  https://fake-$$.trycloudflare.com  |"
echo "2026-12-02T00:00:01Z INF Registered tunnel connection connIndex=0 connection=abc event=0 ip=198.41.192.7 location=sin01 protocol=http2"
sleep 600
