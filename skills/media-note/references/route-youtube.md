# 路線 A：YouTube

使用者給 YouTube 連結時，跑 `probe` 前讀。要問使用者的項目、寫筆記與收尾步驟在 [SKILL.md](../SKILL.md)。

## 逐字稿

有同語言的上傳字幕就用字幕，不帶旗標：

```bash
uv run ~/.agents/skills/media-note/scripts/medianote.py transcript "https://www.youtube.com/watch?v=GkUnfbPyXVA"
```

沒有可用的上傳字幕就要轉錄：先問使用者交給誰，讀 [transcription.md](transcription.md)，再把上面的指令加上 `--asr-backend`（不用 `--force-asr`）。有字幕但品質很差、要改用轉錄時，才像這樣多加 `--force-asr`：

```bash
uv run ~/.agents/skills/media-note/scripts/medianote.py transcript "https://www.youtube.com/watch?v=YC7HD_-k4TI" --force-asr --asr-backend whisper
```

- YouTube 自動字幕一律不用。
- **字幕可能晚幾小時才上傳。** M觀點 EP336 上傳隔天就有 `zh-TW` 字幕；剛上架的影片 probe 說要 ASR 時，可以問使用者要不要等。
- `transcript.md` 每次執行都會覆寫：用 `--force-asr` 測試後要改回字幕版，就不帶旗標再跑一次。

## 抽候選畫面

使用者說有圖表時才做（下載 720p 純影像）：

```bash
uv run ~/.agents/skills/media-note/scripts/medianote.py frames "https://www.youtube.com/watch?v=8BN8p5xDkzw"
```

打開輸出的每張 `sheets` 圖片：每格標 `#編號 時間`，底部是影片燒進去的字幕。`recurring_sheets` 是被排除的重複畫面（主持人鏡頭），確認沒有誤刪重要圖表。

**快節奏解說影片不能用換場偵測**：小Lin说 平均 2 秒一切。driver 改找「連續 ≥2 秒幾乎不動」的畫面、取最後一張（動畫畫完的狀態）、剔除反覆出現的主持人鏡頭；16 分鐘影片約 116 張候選，最後用了 11 張。畫面底部 18% 的燒入字幕不計入差異。

## 匯出原圖

寫筆記時挑能支撐各段解釋的原圖候選（總覽圖不能取代原圖），依筆記順序匯出，貼上輸出的 `embed`：

```bash
uv run ~/.agents/skills/media-note/scripts/medianote.py export-frames --work "$HOME/.cache/media-note/yt-8BN8p5xDkzw" --pick 1,9,20,28,38,46,52,61,74,83,99 --dest "<paths 輸出的 attachments_dir>"
```

影片在查證與檢查都做完後會用 `cleanup` 刪掉。之後若要補匯出原圖，重跑 `frames <URL>` 會重新下載，候選編號不變。
