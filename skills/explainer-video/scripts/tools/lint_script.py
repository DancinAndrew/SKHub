"""Check an episode script before spending GPU time on narration.

Usage:
    ev lint episodes/001-attention [--beats 6-0:9-4] [--export]

Reports, per beat:
- format: a `### n-m` beat without a `**旁白**：` line (it would be silently skipped)
- avoid: characters/words the cloned voice says wrong (the 避免用字 table in series/pronunciation.md)
- acronym: an all-caps term with no entry in the pronunciation table (the voice may read it as a word)
- subtitle: a subtitle line wider than the subtitle band allows (needs punctuation to break it)
And an estimated length per segment at the voice's target rate.
Exit code 1 if there are format or avoid findings.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # scripts/: the kit package
from kit.subtitles import MAX_W, cue_spans, width  # noqa: E402
from kit.workspace import WS as ROOT  # noqa: E402

KNOWN_ACRONYMS_OK = {"AI", "OK"}


def beats_with_format(script: Path) -> tuple[dict[str, str], list[str]]:
    text = script.read_text(encoding="utf-8")
    beats, missing = {}, []
    for m in re.finditer(r"^### (\d+-\d+)[^\n]*\n(.*?)(?=^### |^## |\Z)", text, re.S | re.M):
        narr = re.search(r"\*\*旁白\*\*：(.+)", m.group(2))
        if narr:
            beats[m.group(1)] = narr.group(1).strip()
        else:
            missing.append(m.group(1))
    return beats, missing


def tables(md: str) -> dict[str, list[list[str]]]:
    """{section heading: rows} for every markdown table, keyed by the nearest ## heading."""
    out, head = {}, ""
    for line in md.splitlines():
        if line.startswith("## "):
            head = line[3:].strip()
        elif line.strip().startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if cells and not set("".join(cells)) <= set("-: "):
                out.setdefault(head, []).append(cells)
    return out


def key(b: str) -> tuple[int, int]:
    s, n = b.split("-")
    return int(s), int(n)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("episode")
    ap.add_argument("--beats", default=None)
    ap.add_argument("--export", action="store_true",
                    help="also write narration_only.md (just the narration, for the newbie test)")
    args = ap.parse_args()
    ep = ROOT / args.episode
    beats, missing = beats_with_format(ep / "03_script.md")
    if args.beats:
        lo, hi = (key(x) for x in args.beats.split(":"))
        beats = {k: v for k, v in beats.items() if lo <= key(k) <= hi}
        missing = [b for b in missing if lo <= key(b) <= hi]
    lex_md = (ROOT / "series/pronunciation.md").read_text(encoding="utf-8")
    t = tables(lex_md)
    lexicon = [r[0] for h, rows in t.items() if "避免" not in h for r in rows[1:] if len(r) >= 2]
    avoid = [(r[0], r[1] if len(r) > 1 else "", r[2] if len(r) > 2 else "")
             for h, rows in t.items() if "避免" in h for r in rows[1:]]
    voice = json.loads((ROOT / "series/voice.json").read_text(encoding="utf-8"))
    rate = float(voice.get("target_rate", 4.3))

    bad = 0
    for b in missing:
        print(f"{b:>5}  format   沒有「**旁白**：」這一行，這一拍會被跳過")
        bad += 1
    per_segment: dict[int, float] = {}
    for bid, text in sorted(beats.items(), key=lambda kv: key(kv[0])):
        for word, why, fix in avoid:
            if word and word in text:
                i = text.index(word)
                print(f"{bid:>5}  avoid    「{word}」 …{text[max(0, i - 8):i + 8]}…  {why}；{fix}")
                bad += 1
        for ac in sorted(set(re.findall(r"\b[A-Z]{2,}\b", text))):
            if ac not in KNOWN_ACRONYMS_OK and not any(ac in entry for entry in lexicon):
                print(f"{bid:>5}  acronym  {ac} 不在發音詞典，可能被念成一個字")
        for _, _, line in cue_spans(text):
            if width(line) > MAX_W + 0.01:
                print(f"{bid:>5}  subtitle 「{line}」寬 {width(line):.1f} > {MAX_W}，加標點讓它能斷行")
        syl = sum(1 for ch in text if "一" <= ch <= "鿿") + 1.5 * len(re.findall(r"[A-Za-z]+", text)) \
            + len(re.findall(r"\d", text))
        per_segment[key(bid)[0]] = per_segment.get(key(bid)[0], 0.0) + syl / rate + 0.7
    if args.export:
        out = ep / ("narration_only.md" if not args.beats else f"narration_only_{args.beats.replace(':', '_')}.md")
        body = "\n\n".join(f"{b}　{t}" for b, t in sorted(beats.items(), key=lambda kv: key(kv[0])))
        out.write_text(f"# 只有旁白（新手測試用）\n\n{body}\n", encoding="utf-8")
        print(f"wrote {out.relative_to(ROOT)}")
    total = sum(per_segment.values())
    print("預估長度：" + "  ".join(f"段{s} {v / 60:.1f}′" for s, v in sorted(per_segment.items()))
          + f"  合計 {total / 60:.1f} 分鐘")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
