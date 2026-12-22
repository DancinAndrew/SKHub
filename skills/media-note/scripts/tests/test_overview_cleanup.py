"""Overview SVG layout, cache cleanup and the skill 3.3 opening checks."""

import json
import os
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

import medianote
from medianote_lib import asr, checknote, cleanup, common, frames, overview, youtube
from medianote_lib.common import MediaNoteError

SPEC = {
    "title": "測試閱讀地圖",
    "desc": "兩欄：左欄是原因，右欄是結果與條件。",
    "lanes": [
        {"title": "① 原因", "time": "00:00–02:00", "items": [
            {"id": "a", "title": "油價上漲", "text": "汽油年增34.2%（BLS）"},
            {"id": "b", "title": "民調下滑", "text": "不滿意過半"},
        ]},
        {"title": "② 結果", "time": "02:00–05:00", "items": [
            {"id": "c", "title": "選舉不確定", "text": ["投票後才消失"]},
            {"id": "d", "kind": "condition", "title": "條件", "text": "歷史樣本不保證本屆"},
        ]},
    ],
    "edges": [
        {"from": "a", "to": "b", "style": "solid", "label": "推升"},
        {"from": "b", "to": "c", "style": "solid", "label": "增加不確定"},
        {"from": "c", "to": "a", "style": "dashed"},
    ],
}


@pytest.fixture(autouse=True)
def isolated_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "CACHE_ROOT", tmp_path / "cache")


def run_cli(capsys, *argv: str) -> tuple[int, dict]:
    code = medianote.main(list(argv))
    return code, json.loads(capsys.readouterr().out.strip().splitlines()[-1])


def test_overview_renders_valid_svg_with_lanes_edges_and_legend():
    svg, warnings = overview.render(SPEC)
    root = ET.fromstring(svg)
    texts = "".join(t.text or "" for t in root.iter("{http://www.w3.org/2000/svg}text"))
    assert "① 原因" in texts and "00:00–02:00" in texts and "油價上漲" in texts
    paths = [p for p in root.iter("{http://www.w3.org/2000/svg}path") if p.get("marker-end")]
    assert len(paths) == 3 + 2                     # three edges plus two legend arrows
    assert "條件或限制" in texts and "虛線" in texts
    assert warnings == []


def test_overview_rejects_bad_specs():
    broken = json.loads(json.dumps(SPEC))
    broken["edges"].append({"from": "a", "to": "zzz"})
    with pytest.raises(MediaNoteError, match="existing item ids"):
        overview.render(broken)
    with pytest.raises(MediaNoteError, match="desc"):
        overview.render({**SPEC, "desc": ""})


def test_wrap_keeps_words_and_never_starts_with_punctuation():
    lines = overview.wrap("Maia 300 的運算晶片採 TSMC N2P 製程，比上一代省電", 14, 120)
    assert all(not line.startswith(("，", "。", "）")) for line in lines)
    assert any("N2P" in line for line in lines) and "".join(lines).replace(" ", "") == \
        "Maia300的運算晶片採TSMCN2P製程，比上一代省電"
    assert not any(line.endswith("（") for line in overview.wrap("汽油年增34.2%、燃油74.2%（BLS）上漲", 14, 170))


def test_overview_command_writes_svg_refuses_overwrite_and_builds_embed(tmp_path, capsys):
    vault = tmp_path / "Vault"
    (vault / ".obsidian").mkdir(parents=True)
    spec = tmp_path / "work" / "overview.json"
    spec.parent.mkdir()
    spec.write_text(json.dumps(SPEC, ensure_ascii=False), encoding="utf-8")
    out = vault / "附件" / "overview.svg"
    code, result = run_cli(capsys, "overview", "--spec", str(spec), "--out", str(out))
    assert code == 0 and out.is_file()
    assert result["embed"] == "![[附件/overview.svg|測試閱讀地圖|720]]"
    assert run_cli(capsys, "overview", "--spec", str(spec), "--out", str(out))[0] == 1
    assert run_cli(capsys, "overview", "--spec", str(spec), "--out", str(out), "--replace")[0] == 0


def _work(name: str = "yt-abcdefghijk") -> Path:
    work = common.CACHE_ROOT / name
    for rel, data in {"video/abcdefghijk.video720.mp4": b"v" * 1000, "audio/abcdefghijk.audio.m4a": b"a" * 500,
                      "frames/thumbs/000001.jpg": b"j" * 10, "frames/candidates.json": b"{}",
                      "frames/sheets/candidates-01.jpg": b"s", "transcript.md": b"t", "info.json": b"{}"}.items():
        path = work / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return work


def test_cleanup_removes_only_downloaded_media(capsys):
    work = _work()
    code, result = run_cli(capsys, "cleanup", "--work", str(work), "--dry-run")
    assert code == 0 and result["freed_bytes"] == 1510 and (work / "video").exists()
    code, result = run_cli(capsys, "cleanup", "--work", str(work))
    assert code == 0 and result["freed_bytes"] == 1510
    assert not (work / "video").exists() and not (work / "audio").exists() and not (work / "frames" / "thumbs").exists()
    for kept in ("transcript.md", "info.json", "frames/candidates.json", "frames/sheets/candidates-01.jpg"):
        assert (work / kept).is_file()


def test_cleanup_refuses_paths_outside_cache_and_respects_age(tmp_path, capsys):
    outside = tmp_path / "Lectures"
    outside.mkdir()
    (outside / "lecture.m4a").write_bytes(b"x")
    assert run_cli(capsys, "cleanup", "--work", str(outside))[0] == 1
    assert (outside / "lecture.m4a").is_file()
    assert run_cli(capsys, "cleanup")[0] == 1                        # neither --work nor --all
    work = _work("yt-recent0000")
    code, result = run_cli(capsys, "cleanup", "--all", "--min-age-hours", "2")
    assert code == 0 and result["removed"] == [] and (work / "video").exists()
    old = time.time() - 3 * 3600
    for path in work.rglob("*"):
        os.utime(path, (old, old))
    code, result = run_cli(capsys, "cleanup", "--all", "--min-age-hours", "2")
    assert code == 0 and not (work / "video").exists()


def test_export_frames_explains_cleaned_video(tmp_path):
    work = common.CACHE_ROOT / "yt-gone"
    (work / "frames").mkdir(parents=True)
    (work / "frames" / "candidates.json").write_text(json.dumps(
        {"video": str(work / "video" / "x.mp4"), "candidates": [{"id": 1, "frame": 0, "time": 0.0}]}))
    with pytest.raises(MediaNoteError, match="rerun `frames"):
        frames.export_frames(work, [1], tmp_path / "out")


def test_youtube_asr_transcript_deletes_downloaded_audio(tmp_path, capsys, monkeypatch):
    info = {"id": "abcdefghijk", "title": "股癌 EP1", "channel": "股癌", "upload_date": "2026-10-01", "duration": 5,
            "webpage_url": "https://www.youtube.com/watch?v=abcdefghijk", "description": "", "live_status": None,
            "chapters": [], "subtitles": [], "auto_captions": []}

    def fake_download(url, work):
        target = work / "audio" / "abcdefghijk.audio.m4a"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"audio")
        return target

    monkeypatch.setattr(youtube, "fetch_info", lambda url, work: info)
    monkeypatch.setattr(youtube, "download_audio", fake_download)
    monkeypatch.setattr(asr, "transcribe_file", lambda path, work, **kw: {
        "duration": 5.0, "elapsed_s": 0.1, "language_runs": [], "segments": [{"start": 0, "end": 2, "text": "哈囉"}]})
    url = "https://www.youtube.com/watch?v=abcdefghijk"
    code, result = run_cli(capsys, "transcript", url, "--asr-backend", "whisper")
    assert code == 0 and len(result["media_removed"]) == 1 and not Path(result["media_removed"][0]).exists()
    code, result = run_cli(capsys, "transcript", url, "--asr-backend", "whisper", "--keep-media")
    assert code == 0 and result["media_removed"] == []


NOTE_33 = '''---
title: T
date: 2026-10-25
source_type: youtube
source: https://youtu.be/x
transcript_method: youtube-subs:zh
duration_seconds: 300
note_style: reading-v3
generator: media-note
skill_version: 3.3.0
tags:
  - type/video-note
---
# T

> [!abstract] 一分鐘看完
> SUMMARY

| 段落 | 時間 | 內容 |
| --- | --- | --- |
| 開場 | 00:00–05:00 | 問題 |

![[overview.svg|閱讀地圖|720]]
*整理者製作。*

## 取得資金為何不等於改變趨勢
*[回聽 00:00–05:00](https://youtu.be/x?t=0s)*

先講取得現金，再講需求是否改變。
'''
SUMMARY = "這一集回答資金取得與需求改變為何是兩件事，講者先比較兩家公司的融資條件，再說明利率、現金流與需求各自如何影響估值。" * 5


def _note(tmp_path, text: str) -> Path:
    root = tmp_path / "Vault"
    (root / ".obsidian").mkdir(parents=True, exist_ok=True)
    (root / "overview.svg").write_text("<svg/>")
    note = root / "T.md"
    note.write_text(text.replace("SUMMARY", SUMMARY), encoding="utf-8")
    return note


def test_check_33_accepts_summary_then_image_overview(tmp_path):
    result = checknote.check(_note(tmp_path, NOTE_33))
    assert result["ok"], result["errors"]
    assert not any("一分鐘" in w for w in result["warnings"])


def test_check_33_rejects_mermaid_missing_or_folded_summary(tmp_path):
    mermaid = NOTE_33.replace("![[overview.svg|閱讀地圖|720]]", "```mermaid\nflowchart TB\n  A --> B\n```")
    errors = checknote.check(_note(tmp_path, mermaid))["errors"]
    assert any("not Mermaid" in e for e in errors) and any("missing overview image" in e for e in errors)
    errors = checknote.check(_note(tmp_path, NOTE_33.replace("> [!abstract] 一分鐘看完\n> SUMMARY\n", "")))["errors"]
    assert any("一分鐘看完" in e for e in errors)
    errors = checknote.check(_note(tmp_path, NOTE_33.replace("[!abstract] 一分", "[!abstract]- 一分")))["errors"]
    assert any("expanded" in e for e in errors)


def test_check_keeps_older_notes_with_mermaid_valid(tmp_path):
    old = NOTE_33.replace("skill_version: 3.3.0", "skill_version: 3.2.1").replace(
        "![[overview.svg|閱讀地圖|720]]", "```mermaid\nflowchart TB\n  A --> B\n```")
    assert checknote.check(_note(tmp_path, old))["ok"]
