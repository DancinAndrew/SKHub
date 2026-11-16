# 場景程式：kit、Manim 的坑、QA

## 檔案與命名

- 一段一個檔案：`episodes/<ep>/scenes/p<分集>_s<段>_<名稱>.py`，類別名稱 `P<分集>S<段><名稱>`。
- 分集共用的舞台、數字、小函式放 `scenes/common<分集>.py`。場景檔開頭：
  ```python
  import os, sys
  sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
  from common2 import *  # noqa: F403
  ```
  `common<N>.py` 匯入 `from manim import *`、`from kit.components import *`、`from kit.narrated import NarratedScene`。
- `scenes/<part>.txt` 每行一個 `<檔名>.py <類別>`，順序就是成片順序。
- 範本：`templates/scene.py`。kit 只能透過 `ev preview`／`ev build` 載入，因為它們會設定 PYTHONPATH；直接執行 `manim` 會找不到 kit。

## kit

| 模組 | 內容 |
|---|---|
| `style.py` | 顏色常數（BG、PANEL、NEUTRAL、MUTED、FOCUS、ALERT、POSITION、Q_COL／K_COL／V_COL、CATEGORICAL）、字級 `SIZES`、安全區（SAFE_X 6.40、CONTENT_TOP 3.04、CONTENT_BOTTOM −2.88、SUB_Y）；`txt(s, level, color)`：放不下就丟 LayoutError，不會自動縮小；`math(s, level, qkv=, isolate=)`；`mono()`；`ramp()` |
| `components.py` | 固定符號：`word_card`、`sentence_row`（太寬會丟錯）、`add_chairs`、`feature_card`、`number_vector`、`q_card`／`k_badge`／`v_notebook`、`note_paper`、`sticker`、`attention_arc`（粗細、透明度跟權重成正比）、`tag("示意")`、`segment_label`、`term(zh, en)`、`clock`、`knob`、`machine`、`step_slots`、`cross_mark`、`check_mark` |
| `narrated.py` | `NarratedScene`：`with self.beat("6-1"):` 播該拍的音檔並燒錄字幕；`self.cue("詞")` 等到那個詞快被念出來；`self.remaining()` 是這拍還剩幾秒；`self.everything(*keep)` 是除了字幕以外的全部物件（整頁淡出用） |
| `subtitles.py` | 字幕切行（最寬 18，中文 1、英數 0.5）與時間（`SUB_LEAD` 0.2 秒） |

時間模型：進入 `beat()` 之後，音檔在 `BEAT_PRE`（0.2 秒）後開始。離開 `beat()` 時，會等音檔播完再加 `BEAT_TAIL`（0.25 秒）。cue 會提前 `CUE_LEAD`（0.35 秒），讓畫面比聲音早一點出現。

## 已踩過的 Manim 坑（Manim CE 0.22，Cairo）

| 坑 | 正確做法 |
|---|---|
| 播放中替換子物件，舊的會殘留在畫面上（Cairo 在每次 play 開始時就記下要畫的物件） | 物件預先加進場景，用透明度切換；字幕就是這樣做的 |
| `MathTex` 裡放中文會失敗 | 中文用 `txt()`，公式只放 LaTeX |
| `W_i^Q` 想單獨上色 Q 會壞 | 用 `\wq`、`\wk`、`\wv` 巨集（`math(..., qkv=True)`） |
| 0.22 沒有 `get_parts_by_tex` | 用 `isolate=[...]` 加上 `get_part_by_tex()` |
| `ImageMobject` 報 mode 錯誤 | Pillow 要低於 12；影像要 RGBA |
| 同時渲染多個場景會互相衝突 | 依序渲染（`ev build` 就是依序跑） |
| `-ql` 輸出是 480p15 | 預覽檔在 `media/videos/<檔>/480p15/`；`ev preview` 會自己找 |
| 把 Animation 物件 `add` 進 Group | 動畫要放在 list 裡傳給 `play` |
| 整頁淡出把字幕也帶走 | 用 `FadeOut(self.everything())` |
| 兩集都有 `p1_s0_hook.py`，Manim 依檔名存渲染結果，後渲染的那集覆蓋了前一集，重組時前一集混進別集的畫面（001 上集曾混進 002 的開場） | 已修正：`ev build`／`ev preview` 依集數分開存放（`media/<集>/`、`preview/<集>/`）。重組後要比對每個場景的長度有沒有異常 |
| 用 `d.animate` 個別移動 VGroup 裡的子物件後，`self.remove(group)` 移不掉它們（畫面殘留小點） | `self.remove(*group)` |
| 文字寬度憑感覺估，結果多半低估將近一半 | 排版前先用 `txt(...).width` 量。1080p 下每個中文字約為：T3 0.53、T4 0.41、T5 0.32；英文 T5 約 0.155 |
| 一排很寬的 `attention_arc` 會拱得很高，撞到上方的標題或文字 | 跨距大時，把 `height` 設在 0.25 以下 |
| 文字和它的底板分開加進場景，QA 會把它們判成重疊 | 底板設 `panel.backdrop = True` |
| 一拍一開頭就先淡出上一拍的東西，而這拍的第一個 cue 詞就在開頭，結果產生 `cue_lag` | 把淡出移到 `with self.beat(...)` 之前，放在兩拍之間的空檔 |
| 想把長條圖縮小，空出右邊的位置 | 縮放會讓字小於 T5；改成換一張只留重點列的小圖 |
| 在 zsh 裡用 `for pair in "a A" ...; do set -- $pair` 批次預覽，結果參數不會被拆開 | 每個場景各寫一行 `$EV preview ...` |

## 預覽與 QA

```bash
$EV preview episodes/<ep>/scenes/p2_s6_assemble.py P2S6Assemble 6   # 每 6 秒取一格，4×5 縮圖總覽
$EV build episodes/<ep> part2 --only p2_s6_assemble                 # 只重渲染這個場景，再串接整集
$EV qa episodes/<ep> part2
$EV sync "output/<論文名稱>/<論文名稱> - Part 2.mp4"
```

- **一定要打開縮圖總覽 `preview/<集>/<Scene>_sheet.png` 看過。** 自動檢查抓不到「畫面空掉」「主角跑位」「顏色用錯語意」這類問題。
- `ev qa` 的四項都要是 0：
  - `cue_lag`：畫面比旁白晚超過 0.4 秒。這代表前面的動畫太長，要縮短 `run_time`，或把動作移到前一個 cue。
  - `overrun`：動畫比這拍的音檔還長。要刪掉動作或縮短。
  - `overlap`：文字和其他文字、圖形重疊，或文字超出它所在的框。移位置；如果是刻意蓋上去的不透明面板，設 `panel.backdrop = True`。
  - `layout`：文字超出安全區。改寫文字或換位置，不要縮小字級。
- `ev sync` 的中位數應該在 −0.20 秒左右，而且每個場景都差不多。
