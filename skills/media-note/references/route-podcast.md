# 路線 B：Podcast

使用者給 Spotify／Apple Podcasts／SoundOn 單集連結、RSS 或音檔網址時，跑 `probe` 前讀。要問使用者的項目、寫筆記與收尾步驟在 [SKILL.md](../SKILL.md)。

Podcast 一律要轉錄：先問使用者交給誰，讀 [transcription.md](transcription.md)，再跑 `transcript`。

```bash
uv run ~/.agents/skills/media-note/scripts/medianote.py probe "https://open.spotify.com/episode/1CNZv0gXOQesAJmCTWTTWx"
uv run ~/.agents/skills/media-note/scripts/medianote.py transcript "https://open.spotify.com/episode/1CNZv0gXOQesAJmCTWTTWx" --asr-backend whisper
```

Spotify 只讀頁面上的單集標題與節目名，再到該節目的公開 RSS 找同名單集的音檔；找不到就請使用者給 RSS 或 Apple 連結，不繞過 DRM 或付費牆。RSS 網址要指定單集：

```bash
uv run ~/.agents/skills/media-note/scripts/medianote.py probe "https://feeds.soundon.fm/podcasts/954689a5-3096-43a4-a80b-7810b219cef3.xml" --episode-index 1
```
