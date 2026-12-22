# 排除問題

指令出錯、出現警告或結果不對時讀，用訊息原文找對應的一列。最後兩節是環境變數與測試。

## 執行環境、下載與轉錄

| 症狀 | 處理 |
| --- | --- |
| `Failed to initialize cache at ~/.cache/uv` | 在 Codex 沙箱內：用提升權限重跑 |
| `mlx-whisper cannot reach the Apple GPU (Metal)` | 轉錄必須在沙箱外執行：用提升權限重跑 |
| `This source needs transcription and no --asr-backend was given` | 還沒問使用者要交給誰轉錄；問完再加 `--asr-backend` 重跑，不要自己選 |
| 使用者選了 agy：`agy timed out on …`／`agy failed on …`／`agy is not on PATH`／`agy transcript for … looks truncated` | Gemini 轉錄失敗：回報原因並再問一次使用者，不自行換成 Whisper（SKILL.md 第 1 節第 4 點） |
| `agy ASR unavailable … falling back to whisper` | 只有 `auto` 會出現：Gemini 失敗，已改用 Whisper；原因看 stderr（逾時、截斷、未登入） |
| 逐字稿前幾分鐘是亂碼或語言不對 | 看輸出的 `language_runs`，用 `--language en` 或 `--language zh` 重跑 |
| `YouTube asked to sign in to confirm you're not a bot` | 稍後重試；使用者明確同意後才設 `MEDIANOTE_YTDLP_ARGS='--cookies-from-browser chrome'`（會讀瀏覽器 cookie） |
| `WARNING: no node/deno/bun on PATH` | 先用已安裝的 node／deno；缺少就回報，安裝另依使用者授權 |
| `No public audio found for …`（Spotify 獨家節目） | 請使用者提供 RSS／Apple 連結；沒有公開音檔就停止 |

**yt-dlp 需要 JavaScript 執行環境**解 YouTube 的驗證；driver 自動帶 `--js-runtimes node`，沒有 node/deno 時格式和字幕會默默消失。yt-dlp 每次都跑 `@latest`。

## 路徑、匯出與總覽圖

| 症狀 | 處理 |
| --- | --- |
| `Output already exists` / `Refusing to overwrite` | 新建換標題或資料夾；已授權遷移用備份及前置 hash 保護，勿刪原檔迴避碰撞 |
| `export-frames`：`Video … is gone (removed by cleanup)` | 重跑 `frames <URL>` 重新下載，再用同樣的候選編號匯出 |
| `overview` 沒有 `preview_png` | 沒有 Quick Look（非 macOS 或沙箱）；直接在 Obsidian 打開 SVG 檢查並據實記錄 |

## `check` 的錯誤與警告

| 症狀 | 處理 |
| --- | --- |
| `check`：`wikilink target not found` | 刪掉捏造的連結，或改連真的存在的筆記 |
| `check`：`gap after previous section` | 補上缺的時間段（業配也要一行） |
| `check` warnings：`check first-use explanations for: …` | 在該縮寫第一次出現的句子就地加括號說明 |
| `check`：`overview must be an image … not Mermaid`／`missing overview image` | 用 `overview` 產生 SVG 取代 Mermaid，貼在一分鐘看完與第一個 H2 之間 |
| `check`：`heading jumps from H2 to H4` | 補上中間的 H3，或把 H4 升成 H3（3.4 起） |
| `check` warnings：`question sections are flat H2s` | 依講述順序把同主題的問題小節收進主題 H2，原本的 H2 降成 H3（3.4 起） |
| `check` warnings：`H2 has a single H3` | 把唯一的問題併進 H2，例如 `## SVM：為什麼選邊界最寬的分隔線？` |
| `check`：`missing > [!abstract] 一分鐘看完` | 在 H1 下一行加展開的一分鐘看完（3.3 起必備；舊版筆記不受影響） |

## 可調的環境變數

| 變數 | 作用 |
| --- | --- |
| `MEDIANOTE_CACHE` | 快取位置 |
| `MEDIANOTE_ASR_MODEL` | Whisper 模型 |
| `MEDIANOTE_AGY_MODEL` | agy 模型，預設 gemini-4-carbon-high |
| `MEDIANOTE_AGY_CHUNK_S` | 每段秒數，預設 600 |
| `MEDIANOTE_AGY_PARALLEL` | 同時送幾段，預設 3 |
| `MEDIANOTE_AGY_TIMEOUT_S` | 每段逾時秒數，預設 900 |
| `MEDIANOTE_VAULTS` | vault 設定檔 |
| `MEDIANOTE_YTDLP_ARGS` | 額外 yt-dlp 參數 |

## 測試

改了 driver 程式後執行：

```bash
cd ~/.agents/skills/media-note/scripts && uv run --python 3.12 --with pytest --with numpy --with pillow --with opencc-python-reimplemented pytest tests -q -p no:cacheprovider
```

需要 ffmpeg 與 poppler；不需要網路與 GPU（網路和轉錄以假資料替換，媒體以 ffmpeg／Pillow 合成）。測試包括舊格式相容性與 reading-v3 的來源身分、回聽及附件檢查；實際數量以執行結果為準。
