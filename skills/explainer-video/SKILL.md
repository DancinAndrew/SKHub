---
name: explainer-video
description: >-
  Turn a research paper or any complex topic into a narrated, animated explainer video for YouTube (16:9) and
  Reels: Manim animation driven by the author's cloned voice (Qwen3-TTS, local), burned-in Traditional Chinese
  subtitles and SRT. Covers brief → script → fresh-context fact-check and newbie test → storyboard → narration →
  scenes → render → QA, plus fixes to existing episodes. Use when the user asks to 把論文做成動畫／影片、做解說影片、
  做下一集／下集、改某一集的畫面或旁白、重做旁白、字幕對不上、換聲音、做 Reels, or mentions the Video workspace,
  the series bible, or `ev` commands.
metadata:
  version: "1.3.1"
---

# explainer-video

把一篇論文（或任何複雜知識）做成有旁白的動畫解說影片。目標是讓沒讀過原文的人看完就能回答四題：它解決什麼問題、核心想法是什麼、為什麼有效、代價是什麼；並且能用簡單的話轉述，專有名詞保留。

```
簡報 → 腳本 → 兩項無脈絡檢查 → 【使用者確認腳本】 → 分鏡 → 旁白 → 場景 → 成片 → QA → 交付
```

## 位置

- **程式**：本 skill 的 `scripts/`，包含 `kit/`（版面、元件、旁白同步場景）和 `tools/`。所有步驟都透過 driver 執行：
  ```bash
  EV=~/.claude/skills/explainer-video/scripts/ev    # Codex：~/.agents/skills/explainer-video/scripts/ev
  $EV help
  ```
- **工作區**：預設是 `~/Documents/Video`，可用 `EXPLAINER_HOME` 指定別處。裡面放 `series/`（系列規則）、`voice/`（作者錄音）、`episodes/<NNN-slug>/`、`.venv`／`.venv-tts`、`media/<集>/`（渲染結果，每集分開）、`output/`。`$EV where` 會顯示實際位置。
- **輸出位置**：每篇論文一個資料夾，打開來看的影片放最上層，其他檔案全部收進 `_work`：
  ```
  output/<論文名稱>/<論文名稱> - Part 1.mp4
  output/<論文名稱>/<論文名稱> - Part 2.mp4
  output/<論文名稱>/_work/   字幕 .srt、串接清單、log、舊版
  ```
  論文名稱來自 `episodes/<ep>/episode.json` 的 `title`，`$EV init` 建立時填論文標題。`$EV build` 會自己放到正確位置；使用者要找成果，就只看 `output/<論文名稱>/`。不要在 `output/` 底下直接放檔案。
- **規則以工作區的 `series/bible.md` 為準。** 做任何一集之前，先讀 `series/bible.md`、`series/metaphors.md`、`series/glossary.md`、`series/pronunciation.md`，以及該集已有的 `01_brief.md`、`03_script.md`。某一集需要例外時，先改 bible 並寫改版紀錄，再動手。
- **沙箱**：`narrate`、`align`、`prep-voice`、`samples` 要用 Apple GPU，渲染（`preview`、`build`）也要，都在沙箱外執行。
- 環境建置與模型：[references/setup.md](references/setup.md)。

## 流程與關卡

| # | 步驟 | 產出 | 怎麼做 | 關卡 |
|---|---|---|---|---|
| 1 | 收件 | 來源放進 `paper/` | 確認主題、來源版本、是否分集。下載前先說明檔名、來源、大小 | — |
| 2 | 簡報 | `01_brief.md` | `$EV init NNN-slug "論文標題"`（標題會成為輸出資料夾名稱）。填完：觀眾、四題標準答案、綁定色、主例句、概念依賴圖、收錄與割捨、數字出處 | 依賴圖裡，每個概念都要在被使用前講完 |
| 3 | 腳本 | `03_script.md` | 依 bible §2 骨架與 §3 教學規則撰寫（見下方「寫腳本」）。寫完跑 `$EV lint` | lint 沒有 format／avoid |
| 4 | 兩項檢查 | `docs/script_checks_<ep>.md` | 新手測試、事實查核，各交給一個沒有脈絡的 agent：[references/reviews.md](references/reviews.md) | 每個卡點、每個錯誤都要有修改或理由 |
| 5 | **使用者確認** | — | 把腳本（或改動的拍）給使用者看 | **同意後才開始做畫面** |
| 6 | 分集 | — | 預估超過約 12 分鐘就拆（`$EV lint` 會印出預估長度）。後面的分集開頭加一拍回顧（`### 6-0`），並兌現前一集結尾的預告 | — |
| 7 | 分鏡 | `04_storyboard_<part>.md` | `$EV init NNN-slug --part partN`。設計主舞台位置、示範用的數字（手工設計，標「示意」）、每拍的 cue 詞 | — |
| 8 | 旁白 | `audio/*.wav`、`align.json` | `$EV narrate`、`$EV align`、`$EV voice-qc`：[references/voice.md](references/voice.md) | 每拍比對率 ≥ 0.9；念錯就改寫，不要一直重錄 |
| 9 | 場景 | `scenes/*.py`、`scenes/<part>.txt` | 一段一個檔案：[references/scenes.md](references/scenes.md)。每個場景都 `$EV preview`，**打開縮圖總覽看過** | — |
| 10 | 成片 | `output/<論文名稱>/<論文名稱> - Part N.mp4`；字幕在 `_work/` | `$EV build <ep> <part>`（只改一個場景就加 `--only <stem>`） | `$EV qa` 四項全為 0；`$EV sync` 中位數約 −0.20 秒，且各場景一致 |
| 11 | 交付 | — | 回報檔案路徑、驗證了什麼、沒驗證什麼 | 請使用者用手機 1 倍速看完 |

長時間的步驟（整集旁白、整集渲染）放到背景執行。完成後重新量測再回報，不要預測結果。

## 寫腳本

- 每拍的格式：`### 段-拍`，接著一行 `**旁白**：…`；工具只認這個格式。畫面寫在 `**畫面**：`，畫面上的關鍵詞寫在 `**字**：`。
- 新概念出場三步：先用白話說它要解決什麼，再用比喻講，最後給正式名詞，第一次寫成「中文（English）」。比喻從 `series/metaphors.md` 挑；失真的地方要在旁白裡明說。
- 「訓練」「層」這類後設概念要最先講。講「快」要說清楚是哪個階段。數字要標版本（base／big）。論文說的、推論或示意、論文以外的背景，三者要分開標示。
- **為 TTS 寫**：避開 `series/pronunciation.md`「避免用字」表裡的字（`$EV lint` 會抓）。「你聽出來的念錯」表裡的詞不用避開，產生旁白時會自動換成對的念法。新的英文縮寫要先加進替換表。一句不要太長；`。？！；` 是 TTS 分句和字幕斷行的依據。
- 同一個比喻詞在整個系列只能有一個意思。詞彙一旦改動，cue 詞也要跟著改：`self.cue("…")` 必須是旁白裡原樣出現的字串。

## 常見修改請求

| 使用者說 | 先做 | 再做 |
|---|---|---|
| 字幕慢了／快了 | `$EV sync <mp4>`，量測實際的提前量 | 調整 `kit/subtitles.py` 的 `SUB_LEAD`；如果各場景不一致，檢查 `build_episode.py` 的音訊串接 |
| 語音說完了，畫面才出來 | `$EV qa`，看 `cue_lag`、`overrun` | 把動作綁到更早的 cue 詞，縮短 `run_time` |
| 字和圖重疊 | `$EV qa` 的 `overlap`，加上縮圖總覽 | 移位置，或拆成兩個畫面；不要縮小字級 |
| 使用者聽出某個字念錯（例如「照片」念成一聲） | **先記錄**：在 `series/pronunciation.md`「你聽出來的念錯」表加一列（日期、集數、原文、錯誤念法、正確念法、替換成）。替換用同音、常見的字，先合成一句試過；聲調錯的 Whisper 分不出，要請使用者聽 | 重錄含這個詞的拍（`$EV narrate` 會自動找出文字變了的拍）、`$EV align`、重渲染受影響的場景。這張表之後每一集都自動套用，同樣的錯不能再出現 |
| 自己發現某個字念錯 | 看 `audio/<拍>.takes.json` | `--redo` 一兩次；還是錯就用同音字加進上面那張表，真的救不回來才改寫腳本並加進避免用字表 |
| 聲音悶、忽大忽小、忽快忽慢 | `$EV voice-qc` | [references/voice.md](references/voice.md) |
| 想換聲音 | `$EV samples <ep> <拍>`，做試聽 | 使用者選定後改 `series/voice.json`，整集重新生成旁白 |

## 交付時的誠實原則

- 我們聽不到聲音。Whisper 的比對率只能證明大部分的字念對，抓不到單一個字或聲調念錯，也不能證明好聽。交付時要列出這一集用到的「你聽出來的念錯」替換，請使用者特別聽。沒有從頭看過整集，就不要說「看過」。
- 只把量測過的結果寫成事實。抽查就寫抽查，並說明抽了幾個點。
- 刪除檔案或模型，一律用 `/usr/bin/trash` 移到垃圾桶，並告訴使用者要自己清空。

## 維護這個 skill

- 一個教訓學到了，要寫進該放的地方，不要只留在對話裡：
  - 系列規則（教學、版面、字幕時間）寫進 `series/bible.md`，並加改版紀錄。
  - 念錯的字寫進 `series/pronunciation.md`。
  - Manim 或工具的坑寫進 `references/scenes.md` 或 `references/voice.md`。
- 改了 `scripts/` 之後，至少重渲染一個場景，`$EV qa` 要維持全 0。同時遞增上面的 `metadata.version`。
- 本 skill 位於 SKHub。依 SKHub 的 README，執行測試與 `./install.sh --check`；只有在使用者要求時才 commit。
