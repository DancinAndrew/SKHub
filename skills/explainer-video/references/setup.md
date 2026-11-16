# 環境建置（新電腦或工作區毀損時）

工作區預設是 `~/Documents/Video`。程式在本 skill 的 `scripts/`，工作區只放資料、兩個 venv 和渲染結果。下載與安裝前，先向使用者說明檔名、來源、大小，取得同意。需要 sudo 的指令交給使用者自己執行，不要代為輸入密碼。

## 系統套件

```bash
brew install ffmpeg pkgconf pango uv
brew install --cask basictex          # 需要 sudo，交給使用者
eval "$(/usr/libexec/path_helper)"
sudo tlmgr update --self
sudo tlmgr install standalone preview doublestroke ms setspace rsfs relsize ragged2e fundus-calligra \
  microtype wasysym physics dvisvgm jknapltx wasy cm-super babel-english gnu-freefont mathastext cbfonts-fd
```

- pycairo 需要 `pkgconf` 和 `pango` 才編譯得起來。
- 字型用系統內建的 PingFang TC 與 Menlo，不另外安裝。

## 兩個 venv（都用 Python 3.12）

| venv | 用途 | 套件（已驗證的版本） |
|---|---|---|
| `.venv` | Manim 渲染、Whisper 對齊、各種檢查 | manim==0.22.0、pillow==11.3.0、pymupdf、mlx-whisper==0.4.3、opencc-python-reimplemented |
| `.venv-tts` | 只跑 TTS（`tts_qwen.py`、`tts_samples.py`） | mlx-audio==0.6.0、mlx-whisper==0.4.3、opencc-python-reimplemented、soundfile |

```bash
cd ~/Documents/Video
uv venv --python 3.12 .venv && uv pip install --python .venv "manim==0.22.0" "pillow<12" pymupdf mlx-whisper opencc-python-reimplemented
uv venv --python 3.12 .venv-tts && uv pip install --python .venv-tts "mlx-audio==0.6.0" mlx-whisper opencc-python-reimplemented soundfile
```

- **Pillow 要低於 12。** Pillow 13 會讓 Manim 的 `ImageMobject` 報 `Invalid mode for data type`。
- TTS 分開裝，避免 mlx-audio 的相依套件和 Manim 打架。

## 模型（Hugging Face 快取，第一次使用時下載）

| 模型 | 大小 | 用途 |
|---|---|---|
| `mlx-community/Qwen3-TTS-12Hz-1.7B-Base-bf16` | 約 4.5 GB | 聲音複製（旁白） |
| `mlx-community/whisper-large-v3-turbo` | 約 1.6 GB | 錄音驗收、對齊、參考錄音切段 |

刪除沒用到的模型時，用 `/usr/bin/trash` 移到垃圾桶，不要永久刪除。`hub/models--*/blobs` 底下的檔案是連到共用 blob 的連結，要先確認沒有其他模型共用同一個 blob 再移除。

## 工作區骨架

```
series/   bible.md、metaphors.md、glossary.md、pronunciation.md、voice.json
voice/    錄音稿.md、作者錄音、ref_<n>.wav、refs.json
episodes/ <NNN-slug>/…
manim.cfg background_color = #0F1117、frame_rate = 30、media_dir = ./media
```

新的系列（例如不是論文、換了觀眾）要另開工作區，用 `EXPLAINER_HOME` 指過去，並從現有的 `series/` 複製一份再改。

## 驗證

```bash
EV=~/.claude/skills/explainer-video/scripts/ev
$EV where
$EV lint episodes/001-attention
$EV preview episodes/001-attention/scenes/p1_s0_hook.py P1S0Hook 6
```
