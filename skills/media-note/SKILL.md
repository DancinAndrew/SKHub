---
name: media-note
description: >-
  Turn a YouTube video, a podcast episode (Spotify, Apple Podcasts, SoundOn, RSS, audio URL) or lecture
  recordings with optional slide PDFs into a Traditional Chinese Obsidian study note: fetch uploaded subtitles or
  transcribe with local Whisper or Gemini (ask the user which one first), capture chart/animation frames, and embed the matching slide pages. Use when the
  user shares such a link or files and asks to 做筆記、轉成筆記、整理成筆記、課程筆記、逐字稿轉筆記, make notes,
  or transcribe for notes. Replaces obsidian-course-note and spotify-podcast-course-note.
metadata:
  version: "3.6.1"
---

# media-note

影音來源 → 逐字稿（上傳字幕，或使用者選定的轉錄方式）→ 需要時截影片圖表或嵌投影片頁 → 繁中 Obsidian 筆記。
下載、轉錄、抽圖、PDF、對頁、路徑、驗收全部走同一支 driver，Codex 與 Claude Code 共用：

```bash
uv run ~/.agents/skills/media-note/scripts/medianote.py vaults
```

每個指令在 stdout 最後一行印一個 JSON（`ok`、產出路徑、`work_dir`），進度訊息在 stderr。參考檔裡的 `MN` 是 `uv run ~/.agents/skills/media-note/scripts/medianote.py` 的簡寫。快取在 `~/.cache/media-note/<來源>/`，重跑直接用快取。

指令回 `ok: false`、stderr 出現 `WARNING`、`check` 列出錯誤或警告，或逐字稿開頭是亂碼、語言不對時，讀 [references/troubleshooting.md](references/troubleshooting.md)，用訊息原文找處理方式。要調環境變數，或改了 driver 程式要跑測試，也看這份。

> [!important] 在 Codex 裡執行
> Codex 預設沙箱會讓**每個** driver 指令失敗：`Failed to initialize cache at ~/.cache/uv`（uv 寫不進快取）。
> 開了網路並允許寫入 `~/.cache` 與 vault 後，下載、字幕、抽圖、PDF、驗收都能在沙箱內跑，但**本機轉錄一定要在沙箱外**：沙箱擋住 Apple GPU，會回 `mlx-whisper cannot reach the Apple GPU (Metal)`。遇到這兩個錯誤就用提升權限重跑，不要改用別的方法繞過。

## 1. 判斷路線，開始前一次問清楚

先讀該路線的參考檔（實際指令與注意事項都在裡面），再跑 `probe`：

| 使用者給的 | 路線 | 先讀 |
| --- | --- | --- |
| YouTube 連結 | A | [references/route-youtube.md](references/route-youtube.md) |
| Spotify／Apple Podcasts／SoundOn 單集連結、RSS、音檔網址 | B | [references/route-podcast.md](references/route-podcast.md) |
| 本機錄音或影片檔（可能附 PDF 講義） | C | [references/route-course.md](references/route-course.md) |

```bash
uv run ~/.agents/skills/media-note/scripts/medianote.py probe "https://www.youtube.com/watch?v=GkUnfbPyXVA"
```

`probe` 給標題、長度、字幕狀態。`transcript_plan` 是 `youtube-subs:<語言>` 代表有同語言的上傳字幕；`asr` 代表要轉錄，先依下面第 4 點問使用者。`asr_estimate` 是 Whisper 的預估時間，agy 實際會慢得多。

既有對話已確認圖表與目的地就沿用，只有缺資訊時一次問清楚（Claude 用 AskUserQuestion）：

1. **A 路線必問**：影片有沒有動畫、圖表、投影片要截圖進筆記？依 probe 給建議（直播、訪談、podcast 通常沒有；小Lin说 這類解說影片有）。
2. **存放位置**：依 `vaults` 的 `use_for` 提議 vault 與資料夾，請使用者確認。
3. **C 路線**：錄音檔與 PDF 的順序對不對。
4. **需要轉錄時必問：這次交給誰轉錄？**（`transcript_plan` 是 `asr`，或要用 `--force-asr`）有可用的上傳字幕就不用問。

   | 選項 | 音訊會去哪裡 | 速度與品質 | 參數 |
   | --- | --- | --- | --- |
   | 本機 Whisper | 留在這台電腦 | 快，每小時音訊約 3 分鐘；專有名詞較常聽錯 | `--asr-backend whisper` |
   | Gemini（透過 agy） | 上傳到 Google | 慢很多；實測中文較準 | `--asr-backend agy` |

   - 每次做筆記都重新問，不沿用上次的選擇。同一次請求有多個檔案時問一次即可，說清楚適用哪些檔案。
   - 付費課程、課堂錄音或私人對話要特別提醒：選 Gemini 會把音訊傳出去。
   - 選定的方式失敗時，回報原因並再問一次，不自行換另一種。只有使用者說「Gemini 失敗就改用本機」時才用 `--asr-backend auto`。
   - 排程等無人回答的情況，只用排程指示已寫明的方式；沒寫明就停下回報。

## 2. 取得素材

照路線檔的指令取得逐字稿，以及需要的畫面或講義頁。

**需要轉錄時，使用者選好方式後、下指令前，先讀 [references/transcription.md](references/transcription.md)**（語言怎麼設、要多久、何時背景執行、輸出怎麼看）。路線檔的轉錄範例以 `whisper` 示意，執行時換成使用者選的；沒加 `--asr-backend`，driver 會在下載音訊前停下。

## 3. 寫筆記

寫筆記前先讀 [references/note-format.md](references/note-format.md) 與 [references/research-policy.md](references/research-policy.md)。

1. 讀完整份 `transcript.md`（長的分段讀）；`transcript.json` 的 `quality` 看可疑比例與缺漏區間。用字要自己校正：
   - 轉錄稿的專有名詞常錯：用 probe metadata 與 PDF 術語校正，沒有依據的名字不要猜；課程筆記要附一張「聽成 → 實際」對照表。
   - 簡體字幕會自動轉台灣繁體（OpenCC s2twp），但譯名不會變（特朗普、日元）；筆記正文自己改成台灣譯名。
2. 取得輸出路徑（會拒絕覆蓋既有檔案）：

   ```bash
   uv run ~/.agents/skills/media-note/scripts/medianote.py paths --vault Engineering --title "機器學習 Week2：Introduction to AI & ML"
   ```

3. 影音與課程錄音都按 note-format 的語意章節寫完整閱讀文章（reading-v3），保留主要說話順序與必要推理：
   - 先依「標題層級」列出 H2 主題／H3 問題小節／H4 子主題的大綱，確認分組再寫內容。
   - 最前面是展開的 `> [!abstract] 一分鐘看完`，正文寫完後再寫，只摘要正文已有內容。
   - 開頭順序、列點、粗體、術語格式、螢光、callout 顏色、「這節記住」、公式、程式碼、講義頁連結與回聽位置，照 note-format 的「開頭的順序」「版面與標記」「可查而不切碎的時間戳」。
   - 全篇來源 coverage 留工作區。
   - [references/course-format.md](references/course-format.md) 只在維護既有的舊版時間軸筆記時讀；不批次改無生成證據的課程。
4. 圖片：
   - A 路線的影片原圖：照 route-youtube 的「匯出原圖」。
   - C 路線的講義頁：照 route-course 的「匯出講義頁」。
   - 總覽圖：照 note-format「總覽圖的做法」在工作區寫 `overview.json`，產生 SVG 後打開 `preview_png` 確認文字沒有溢出、箭頭沒有壓字，再貼上輸出的 `embed`：

     ```bash
     uv run ~/.agents/skills/media-note/scripts/medianote.py overview --spec "$HOME/.cache/media-note/yt-8BN8p5xDkzw/overview.json" --out "<paths 輸出的 attachments_dir>/overview.svg"
     ```

5. **逐字稿不寫進 vault。** 它只是中間產物，留在 `<work_dir>/transcript.md`；筆記裡不要放逐字稿連結，也不要加「與既有筆記的連結」那一節。
6. 依 research-policy 查證會過期的事實。一定要打開原文核對，不能只看搜尋摘要；一般 JavaScript 頁面可用許可的瀏覽器工具；遇到明確存取拒絕、付費牆或授權限制就停止該取得途徑，找合法公開一手來源或標限制，不換工具繞過。講時事的 podcast，這一步通常最花時間。
7. 寫到 `paths` 的 `note`，執行結構檢查（reading-v3 可加 `--coverage WORK/coverage.json`），逐項處理錯誤與解釋警告，再依 note-format 完成人工來源與語意核對；`ok: true` 不是內容已驗證：

   ```bash
   uv run ~/.agents/skills/media-note/scripts/medianote.py check "<paths 輸出的 note>"
   ```

8. **影片用完就刪。** 查證與結構檢查都做完、確定不用再補圖後，立刻刪掉這次下載的影片、音訊與 1 fps 縮圖，避免快取吃光硬碟（一部長影片 0.5–1 GB）：

   ```bash
   uv run ~/.agents/skills/media-note/scripts/medianote.py cleanup --work "<transcript／frames 輸出的 work_dir>"
   ```

   它只刪快取資料夾內的下載素材，保留 `transcript.md/json`、字幕、`info.json`、`frames/candidates.json` 與候選縮圖總表（之後查證仍用得到）；指到快取以外的路徑會拒絕，所以不會碰到課程錄音等本機原始檔。批次或排程收尾時用 `cleanup --all --min-age-hours 2` 清掉整個快取裡兩小時沒動過的素材，正在下載或轉錄（檔案仍被開啟）的會自動跳過。回報時寫出釋放了多少 MiB。
9. 回報：筆記路徑、逐字稿來源（字幕或 ASR）、嵌入幾張圖／頁、可信度問題、講者說法和一手資料不一致的地方，以及 `cleanup` 釋放的空間。

## 4. vault 寫入規則

- 一般規則看 `vaults` 與 AGENTS：預設只新增，Business&Finance 原文凍結、清冊不動。
- 使用者明確授權改既存 skill 生成筆記時，先以 source ID／生成紀錄列遷移 manifest，備份與前置 hash，保留身分、路徑、人改、原圖與連結，發布後讀回；未知生成來源或缺完整素材的篇目不要猜改。
- 各來源只由指定協調者發布，同時寫入即停止。
- 技術進度與備份留既有工作區，不散布到讀者目錄；排程需另外授權。
