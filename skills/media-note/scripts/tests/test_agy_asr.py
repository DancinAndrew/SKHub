import subprocess
from pathlib import Path

import pytest

import medianote
from medianote_lib import agy_asr, asr, common, podcast, youtube
from medianote_lib.common import MediaNoteError


@pytest.fixture(autouse=True)
def isolated_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "CACHE_ROOT", tmp_path / "cache")


@pytest.fixture
def audio(tmp_path) -> Path:
    out = tmp_path / "lesson.m4a"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=90",
                    "-c:a", "aac", str(out)], check=True)
    return out


def test_parse_transcript_offsets_and_joins_untimed_lines():
    text = "[00:00] 接著看分數轉換。\n[00:31] 你答對的題數\n續行沒有時間\n[1:02:05] 超出\n雜訊"
    segs = agy_asr.parse_transcript(text, 600.0, 700.0)
    assert [s["start"] for s in segs] == [600.0, 631.0]
    assert segs[0]["end"] == 631.0 and segs[1]["end"] == 700.0
    assert segs[1]["text"] == "你答對的題數 續行沒有時間"


def test_agy_first_then_cache(audio, tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(agy_asr, "available", lambda: True)
    monkeypatch.setattr(agy_asr, "_call_agy", lambda a, m, t, terms: calls.append(a.name) or "[00:00] 甲\n[01:00] 乙")
    result = agy_asr.transcribe_file(audio, tmp_path, title="課", terms=[], max_seconds=None)
    assert result["model"].startswith("agy:") and [s["text"] for s in result["segments"]] == ["甲", "乙"]
    assert agy_asr.transcribe_file(audio, tmp_path, title="課", terms=[], max_seconds=None) == result
    assert len(calls) == 1 and not list((tmp_path / "asr").glob("agy-*"))


def test_truncated_agy_output_raises(audio, tmp_path, monkeypatch):
    monkeypatch.setattr(agy_asr, "available", lambda: True)
    monkeypatch.setattr(agy_asr, "_call_agy", lambda *a: "[00:00] 只有開頭")
    with pytest.raises(MediaNoteError, match="truncated"):
        agy_asr.transcribe_file(audio, tmp_path, title="t", terms=[], max_seconds=None)


def test_cli_falls_back_to_whisper_when_agy_fails(audio, capsys, monkeypatch):
    import json
    monkeypatch.setattr(agy_asr, "available", lambda: True)
    monkeypatch.setattr(agy_asr, "_call_agy", lambda *a: (_ for _ in ()).throw(MediaNoteError("agy failed")))
    monkeypatch.setattr(asr, "transcribe_file", lambda p, w, **k: {
        "duration": 90.0, "elapsed_s": 0.1, "model": "whisper-x",
        "language_runs": [{"language": "zh", "start": 0, "end": None}],
        "segments": [{"start": 0, "end": 5, "text": "後備轉錄", "language": "zh"}]})
    assert medianote.main(["transcript", str(audio), "--asr-backend", "auto"]) == 0
    result = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert result["method"] == "asr:whisper-x"
    assert medianote.main(["transcript", str(audio), "--asr-backend", "agy", "--title", "x"]) == 1


def test_transcription_stops_until_user_picks_a_backend(audio, capsys, monkeypatch):
    def forbidden(*_a, **_k):
        raise AssertionError("must not download, upload or transcribe before the user chooses")

    monkeypatch.setattr(agy_asr, "transcribe_file", forbidden)
    monkeypatch.setattr(asr, "transcribe_file", forbidden)
    monkeypatch.setattr(podcast, "resolve", forbidden)
    monkeypatch.setattr(podcast, "download", forbidden)
    monkeypatch.setattr(youtube, "download_audio", forbidden)
    monkeypatch.setattr(youtube, "fetch_info", lambda url, work: {
        "title": "t", "channel": "c", "upload_date": None, "duration": 5, "webpage_url": url,
        "chapters": [], "subtitles": ["zh-TW"], "description": ""})
    video = "https://www.youtube.com/watch?v=abcdefghijk"
    for sources in ([str(audio)], ["https://example.com/feed.xml"], [video, "--force-asr"]):
        assert medianote.main(["transcript", *sources]) == 1
        assert "Ask the user" in capsys.readouterr().out


def test_whisper_choice_never_calls_agy(audio, monkeypatch):
    monkeypatch.setattr(agy_asr, "transcribe_file", lambda *a, **k: pytest.fail("audio must stay local"))
    monkeypatch.setattr(asr, "transcribe_file", lambda p, w, **k: {
        "duration": 90.0, "elapsed_s": 0.1, "language_runs": [],
        "segments": [{"start": 0, "end": 5, "text": "本機轉錄", "language": "zh"}]})
    assert medianote.main(["transcript", str(audio), "--asr-backend", "whisper"]) == 0


def test_long_audio_is_split_into_ordered_chunks(audio, tmp_path, monkeypatch):
    monkeypatch.setattr(agy_asr, "available", lambda: True)
    monkeypatch.setattr(agy_asr, "CHUNK_S", 40.0)
    monkeypatch.setattr(agy_asr, "_call_agy", lambda a, *r: f"[00:00] {a.stem}\n[00:30] 尾")
    segs = agy_asr.transcribe_file(audio, tmp_path, title="t", terms=[], max_seconds=None)["segments"]
    assert [s["start"] for s in segs] == [0.0, 30.0, 40.0, 70.0, 80.0]
    assert segs[2]["text"] == "chunk001"
