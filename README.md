# Math GP 🏁

24/7 YouTube live game: viewers join one of five F1 teams by commenting, solve sums (one easy, one hard ×2)
as fast as they can, and their points drive the cars around a real city. Chat votes the next track
(Istanbul, Ankara, İzmir); the city is drawn live from OpenStreetMap vector tiles, nothing is downloaded ahead.

- `web/` the game (MapLibre GL + OpenFreeMap for the city, Three.js for the cars, OSRM for the street loop)
- `stream/stream.py` renders the page on a virtual display, streams it with ffmpeg, feeds live chat in
- `.github/workflows/live.yml` chained runs + watchdog
- `data/leaderboard.json` all-time board and bans, saved by the stream

Map data © OpenStreetMap contributors (ODbL), tiles by OpenFreeMap. Music: Kenney, CC0.

## Plaka Savaşı

`PLAKA-SAVASI.bat`: TikTok LIVE Studio için 81 ilin yarıştığı canlı oyun. İzleyici yoruma plakasını yazar; yorum, beğeni, takip, paylaşım ve hediyeler şehrine puan getirir.
Harita verisi: [geoBoundaries](https://www.geoboundaries.org/) TUR ADM1, CC BY 4.0.

## Bilye Yarışı

`BILYE-YARISI.bat`: TikTok LIVE için bilye yarışı. Yorum yazan her izleyicinin profil fotoğraflı bilyesi piste düşer; beğeni hızlandırır, takip altın yapar, hediye bilyeyi dev yapar.
Fizik: [Matter.js](https://brm.io/matter-js/) 0.20 (MIT). Pist kuralları [brepre109/marble-machine](https://github.com/brepre109/marble-machine) (MIT) projesinin test notlarından alındı.

## YUTARIM

`YUTARIM.bat`: TikTok LIVE için hücre yutma arenası. Yorum yazan her izleyici profil fotoğraflı bir hücreyle arenaya girer; hücreler küçükleri yutar, büyüklerden kaçar. Yoruma sol/sağ/yukarı/aşağı yazan hücresini yönlendirir; beğeni besler, takip altın yapar, hediye hücreyi bölüp saldırtır. 8 dakikada bir en büyük hücre arena kralı olur.
