# 路線 C：課程錄音＋PDF 講義

使用者給本機錄音或影片檔（可能附 PDF 講義）時，跑 `probe` 前讀。要問使用者的項目、寫筆記與收尾步驟在 [SKILL.md](../SKILL.md)。

這是取得素材的做法；筆記格式一律照 [note-format.md](note-format.md)。

## 逐字稿與對頁（ML Week2 實測指令）

本機錄音一律要轉錄：先問使用者交給誰（付費課程與課堂錄音要特別提醒 Gemini 會上傳音訊），讀 [transcription.md](transcription.md)，再跑 `transcript`。

錄音檔按播放順序給；時間軸是各段累計時間，逐字稿會標出每段錄音的起點。

```bash
uv run ~/.agents/skills/media-note/scripts/medianote.py pdf "Week2/1.Introduction-to-AI.pdf" "Week2/2.Introduction-to-ML.pdf"
uv run ~/.agents/skills/media-note/scripts/medianote.py transcript "Week2/recordings/lecture-part1.m4a" "Week2/recordings/lecture-part2.m4a" "Week2/recordings/lecture-part3.m4a" --asr-backend whisper --title "機器學習 Week2：Introduction to AI & ML" --terms-from "Week2/1.Introduction-to-AI.pdf" "Week2/2.Introduction-to-ML.pdf"
uv run ~/.agents/skills/media-note/scripts/medianote.py align --work "<transcript 輸出的 work_dir>" --pdf "Week2/1.Introduction-to-AI.pdf" "Week2/2.Introduction-to-ML.pdf"
```

`--work` 用 `transcript` 輸出的 `work_dir`。`align` 產生 `align/alignment.md`：每分鐘對到哪一頁（D1＝第一份 PDF）與分數。它只是候選，**一定要**對照 `pdf` 輸出的縮圖 sheet 和逐字稿確認；分數 < 0.08 的段落靠縮圖判斷，整段都沒有對應頁時，多半是講義沒給齊，要在筆記註明。

- 課堂錄音常在開課後才開始錄、下課休息時暫停：ML Week2 從第一份講義 p.4 開始，最後 14 分鐘講迴歸時兩份講義都沒有對應頁。
- **PDF 頁碼用 PDF 第幾頁**（`p.N`），投影片上印的頁碼常差 1。
- 課程有 notebook 時先讀它，程式碼以講義與 notebook 原文為準。

## 匯出講義頁

只匯出符合 note-format 截圖原則的頁面（圖表、示意圖、完整表格、執行結果等正文給不了的資訊）；純文字、公式、程式碼或數字已寫進正文的頁面改用 `[[PDF#page=N|講義簡名 p.N]]` 連結。匯出預設 JPEG（比 PNG 小 2–4 倍；要 PNG 加 `--format png`），貼上 `embed`：

```bash
uv run ~/.agents/skills/media-note/scripts/medianote.py export-pages --pdf "Week2/2.Introduction-to-ML.pdf" --pages 4,8,13,19,23,26,29,35,40,45,46,48,50,53 --dest "<paths 輸出的 attachments_dir>"
```
