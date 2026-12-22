# 轉錄

使用者選好轉錄方式之後、跑 `transcript` 之前讀。怎麼問、失敗時怎麼辦、Codex 要在沙箱外執行，規則在 [SKILL.md](../SKILL.md)。

## `--asr-backend`

- `whisper`：在本機轉錄。
- `agy`：讓 Gemini（`gemini-4-carbon-high`）直接聽，失敗就報錯，不會自動換。
- `auto`：先 Gemini、失敗改本機。只有使用者明說時才用。

輸出的 `method` 寫實際用的後端（`asr:agy:…` 或 `asr:<whisper 模型>`）。

- **Codex 不能轉錄**：Codex CLI 只接受圖片附件，2026-11-30 要它轉錄 m4a 時回答無法直接聽取音訊，所以選項只有 Whisper 和 agy。
- **agy 在 print 模式不用 `--dangerously-skip-permissions`**：driver 只讓它讀切好的音檔、把逐字稿印到 stdout，stdin 一律關閉（否則會卡住）。

## 語言

**不要從來源推測語言。** 中文授課環境的 ML 課也可能整堂講英文；強制用中文轉錄會得到亂碼，還因為一直重試解碼而慢 4 倍。driver 每 30 秒偵測一次語言；只有確定時才加 `--language zh|en`。

## 耗時

能背景執行就背景執行；長片或大量影片一定要。

- **Whisper**（Apple M5 實測，whisper-large-v3-turbo）：每小時音訊約 3 分鐘（98 分鐘英文課 3.8 分鐘、70 分鐘中文 podcast 3.1 分鐘），外加 YouTube 下載約 1.5 MiB/s。
- **agy**：把音訊切成 10 分鐘一段、預設 3 段同時送，2026-11-30 實測 83 秒中文課花 4.7 分鐘（約 0.3 倍速，主要是每次呼叫的固定開銷）。長片或大量影片必要時調高 `MEDIANOTE_AGY_PARALLEL`。

## 轉錄結果

- **專有名詞**：agy 的品質比 Whisper 好（Whisper 把「級距」聽成「急劇」、「錯四分之一」聽成「錯1分」）。Whisper 提示詞只影響第一個 30 秒窗口（mlx-whisper 0.4.3 在關閉「參考前文」的防幻覺設定下無法延續提示），所以專有名詞常錯：「股癌／謝孟恭」→「古埃／聖夢恭」、Yann LeCun →「Yang Li Kun」。寫筆記時依 SKILL.md 第 3 節第 1 步校正。
- **音訊**：轉錄成功後，driver 自動刪掉它下載的音訊（輸出的 `media_removed`；要保留加 `--keep-media`），使用者自己的本機錄音不會被動到。
