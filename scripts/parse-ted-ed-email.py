#!/usr/bin/env python3
"""ICAN Heralds — TED-Ed Daily newsletter parser.

Reads the HTML of a TED-Ed Daily e-mail (from education@ted.com), either as raw
HTML (``--html``) or as the JSON returned by ``gog gmail get`` (``--gog``), and
writes:

    data/ted-ed-daily-YYYY-MM-DD.json
    data/ted-ed-daily-latest.json

What it extracts
----------------
* title and speaker            — from the ``video-preview`` anchor's title attr
                                 ("The science of snowflakes - Maruša Bradač")
* summary + core questions     — the e-mail's own description paragraph; every
                                 question sentence ending in "?" becomes a core
                                 question (the mail usually asks 2-3)
* main YouTube URL / ID / thumb — decoded from ``link.ted.com/external/<id>/<b64>/...``
* Dig Deeper (3 related videos) — the three YouTube links under "Dig Deeper"

TED wraps every outbound URL in ``link.ted.com/external/<ids>/<base64>/<hash>``;
the base64 payload is the real URL.  We decode it and strip the utm_* noise so
the stored links are clean canonical YouTube watch URLs.

Usage
-----
    python3 scripts/parse-ted-ed-email.py --gog tool-results/gog-....txt --date 2026-12-17
    python3 scripts/parse-ted-ed-email.py --html newsletter.html --date 2026-12-17
    python3 scripts/parse-ted-ed-email.py --gog mail.json --check

Exit code 0 on success, 1 when a required piece is missing.
"""

from __future__ import annotations

import argparse
import base64
import email.utils
import html as html_lib
import json
import re
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

DATA_DIR = Path("data")
MANILA = timezone(timedelta(hours=8))


# ── small helpers ────────────────────────────────────────────────────────────

def _clean(text: str) -> str:
    """Unescape HTML entities, collapse whitespace."""
    text = html_lib.unescape(text or "")
    text = text.replace("\u00a0", " ")
    return re.sub(r"\s+", " ", text).strip()


def _strip_tags(fragment: str) -> str:
    fragment = re.sub(r"<(script|style)\b.*?</\1>", " ", fragment or "", flags=re.S | re.I)
    fragment = re.sub(r"<[^>]+>", " ", fragment)
    return _clean(fragment)


def ted_link_decode(url: str) -> str:
    """Decode a link.ted.com/external/<ids>/<base64>/<hash> wrapper to its target."""
    url = html_lib.unescape((url or "").strip())
    m = re.match(r"https?://link\.ted\.com/external/[^/]+/([^/]+)(?:/|$)", url)
    if not m:
        return url
    payload = m.group(1)
    payload += "=" * (-len(payload) % 4)
    try:
        decoded = base64.urlsafe_b64decode(payload.encode("ascii")).decode("utf-8", "replace")
    except Exception:
        return url
    return decoded.strip()


def youtube_id(url: str) -> str:
    """Return the 11-character YouTube video id from any YouTube URL shape."""
    url = url or ""
    m = re.search(r"(?:youtube\.com/watch\?(?:[^#]*&)?v=|youtu\.be/|youtube\.com/embed/|youtube\.com/shorts/)([A-Za-z0-9_-]{11})", url)
    if m:
        return m.group(1)
    m = re.search(r"[?&]v=([A-Za-z0-9_-]{11})", url)
    return m.group(1) if m else ""


def canonical_youtube(url: str) -> tuple[str, str, str]:
    """(canonical watch URL, video id, maxres thumbnail) for a YouTube link."""
    vid = youtube_id(url)
    if not vid:
        return "", "", ""
    return (
        f"https://www.youtube.com/watch?v={vid}",
        vid,
        f"https://img.youtube.com/vi/{vid}/maxresdefault.jpg",
    )


def _extract_gog_payload(raw: str) -> dict:
    """Pull the JSON object out of `gog gmail get` output (may carry markers)."""
    start = raw.find("{")
    if start < 0:
        raise ValueError("no JSON object found in gog output")
    text = raw[start:]
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # trim trailing lines / markers one by one from the end
        for end in range(len(text), start, -1):
            if text[end - 1] == "}":
                try:
                    return json.loads(text[start:end])
                except json.JSONDecodeError:
                    continue
        raise


def _message_date(gog: dict) -> str:
    """e-mail date in Manila time (YYYY-MM-DD); empty when unavailable."""
    headers = (gog.get("data") or {}).get("headers") or gog.get("headers") or {}
    raw = headers.get("date") or headers.get("Date") or ""
    if not raw:
        return ""
    try:
        dt = email.utils.parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(MANILA).strftime("%Y-%m-%d")
    except Exception:
        return ""


# ── the parser ───────────────────────────────────────────────────────────────

def parse_ted_ed_html(body: str) -> dict:
    """Extract the lesson facts from a TED-Ed Daily HTML body."""
    # 1. main video: the anchor tagged class="video-preview"
    preview = re.search(r"<a[^>]*class=[\"'][^\"']*\bvideo-preview\b[^\"']*[\"'][^>]*>", body, re.I)
    preview_href = ""
    preview_title_attr = ""
    if preview:
        tag = preview.group(0)
        m = re.search(r'href="([^"]+)"', tag)
        preview_href = html_lib.unescape(m.group(1)) if m else ""
        m = re.search(r'title="([^"]+)"', tag)
        preview_title_attr = _clean(m.group(1)) if m else ""

    main_url = canonical_youtube(ted_link_decode(preview_href))
    main_url, main_id, main_thumb = main_url
    if not main_id:
        # fallback: first decoded youtube link in the mail
        for m in re.finditer(r"https://link\.ted\.com/external/[^\"'\\\s<>]+", body):
            u, vid, th = canonical_youtube(ted_link_decode(m.group(0)))
            if vid:
                main_url, main_id, main_thumb = u, vid, th
                break

    title = ""
    speaker = ""
    if preview_title_attr:
        if " - " in preview_title_attr:
            title, speaker = preview_title_attr.rsplit(" - ", 1)
            title, speaker = _clean(title), _clean(speaker)
        else:
            title = preview_title_attr

    # 2. summary paragraph: longest plain-text block between the video preview
    #    and the "Dig Deeper" heading.
    dig_pos = body.find("Dig Deeper")
    if dig_pos < 0:
        dig_pos = len(body)
    region = body[preview.end() if preview else 0:dig_pos]
    summary = ""
    best_len = 0
    for m in re.finditer(r"<p\b[^>]*>(.*?)</p>", region, re.S | re.I):
        text = _strip_tags(m.group(1))
        if len(text) > best_len and len(text) >= 60:
            best_len = len(text)
            summary = text
    if not summary:
        # whole-body fallback: any paragraph of the right length
        for m in re.finditer(r"<p\b[^>]*>(.*?)</p>", body, re.S | re.I):
            text = _strip_tags(m.group(1))
            if "snowflake" in text.lower() or len(text) > 150:
                if len(text) > best_len:
                    best_len, summary = len(text), text

    # 3. core questions: question sentences inside the summary
    sentences = re.split(r"(?<=[.!?])\s+", summary)
    core_questions = [s.strip() for s in sentences if s.strip().endswith("?")]
    # if the summary lacks '?' sentences, look for the block of questions in the mail text
    if not core_questions:
        plain = _strip_tags(body)
        core_questions = [q.strip() for q in re.findall(r"[^.?!\n]*\?", plain) if len(q.strip()) > 15][:3]

    # 4. Dig Deeper: YouTube links after the "Dig Deeper" heading
    dig_region = body[dig_pos:dig_pos + 9000] if dig_pos < len(body) else ""
    dig_deeper: list[dict] = []
    seen_ids: set[str] = set()
    for m in re.finditer(r"<a\b[^>]*href=\"([^\"]+)\"[^>]*>(.*?)</a>", dig_region, re.S | re.I):
        href = html_lib.unescape(m.group(1))
        target = ted_link_decode(href)
        url, vid, thumb = canonical_youtube(target)
        if not vid or vid == main_id or vid in seen_ids:
            continue
        label = _strip_tags(m.group(2))
        seen_ids.add(vid)
        dig_deeper.append({
            "title": label,
            "url": url,
            "youtube_id": vid,
            "thumbnail": thumb,
        })
        if len(dig_deeper) == 3:
            break

    return {
        "title": title,
        "speaker": speaker,
        "summary": summary,
        "core_questions": core_questions[:4],
        "youtube_url": main_url,
        "youtube_id": main_id,
        "thumbnail": main_thumb,
        "dig_deeper": dig_deeper,
    }


def validate(payload: dict) -> list[str]:
    problems: list[str] = []
    if not payload.get("title"):
        problems.append("title missing")
    if not payload.get("speaker"):
        problems.append("speaker missing")
    if not payload.get("summary"):
        problems.append("summary missing")
    if len(payload.get("core_questions") or []) < 2:
        problems.append("fewer than 2 core questions")
    if not payload.get("youtube_id"):
        problems.append("main YouTube id missing")
    if not payload.get("thumbnail"):
        problems.append("thumbnail missing")
    if len(payload.get("dig_deeper") or []) != 3:
        problems.append(f"Dig Deeper has {len(payload.get('dig_deeper') or [])} items (expected 3)")
    for item in payload.get("dig_deeper") or []:
        if not item.get("title") or not item.get("youtube_id"):
            problems.append("a Dig Deeper item is missing a title or YouTube id")
    return problems


def build_payload(args) -> dict:
    html_body = ""
    gog = {}
    if args.html:
        html_body = Path(args.html).read_text(encoding="utf-8", errors="replace")
    elif args.gog:
        raw = Path(args.gog).read_text(encoding="utf-8", errors="replace")
        gog = _extract_gog_payload(raw)
        data = gog.get("data") or {}
        html_body = data.get("body") or gog.get("body") or ""
        if not html_body:
            # maybe the JSON is the bare body wrapper: {"body": "<html>"}
            html_body = gog.get("html") or ""
        if not html_body:
            raise ValueError("no HTML body found in gog JSON")
    else:
        html_body = sys.stdin.read()

    parsed = parse_ted_ed_html(html_body)
    headers = (gog.get("data") or {}).get("headers") or gog.get("headers") or {}
    msg = (gog.get("data") or {})
    date = args.date or _message_date(gog) or datetime.now(MANILA).strftime("%Y-%m-%d")

    payload = {
        "_schema": "ican-heralds/ted-ed-daily/v1",
        "date": date,
        "source": "TED-Ed Daily <education@ted.com>",
        "message_id": msg.get("message.id") or msg.get("id") or "",
        "subject": _clean(headers.get("subject") or parsed.get("title") or ""),
        "title": parsed["title"] or _clean(headers.get("subject") or ""),
        "speaker": parsed["speaker"],
        "summary": parsed["summary"],
        "core_questions": parsed["core_questions"],
        "youtube_url": parsed["youtube_url"],
        "youtube_id": parsed["youtube_id"],
        "thumbnail": parsed["thumbnail"],
        "dig_deeper": parsed["dig_deeper"],
        "email_date": headers.get("date") or "",
        "parsed_at": datetime.now(MANILA).isoformat(timespec="seconds"),
    }
    return payload


def main() -> int:
    ap = argparse.ArgumentParser(description="Parse a TED-Ed Daily e-mail into JSON.")
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--html", help="path to the e-mail HTML body")
    src.add_argument("--gog", help="path to `gog gmail get` JSON output")
    ap.add_argument("--date", help="edition date (YYYY-MM-DD); default: mail date in Manila time")
    ap.add_argument("--out-dir", default=str(DATA_DIR), help="directory for the JSON files (default: data)")
    ap.add_argument("--check", action="store_true", help="validate an already saved file and exit")
    ap.add_argument("--latest", action="store_true", help="also write ted-ed-daily-latest.json (default: on)")
    args = ap.parse_args()

    out_dir = Path(args.out_dir)

    if args.check:
        candidates = sorted(out_dir.glob("ted-ed-daily-2*.json"))
        if args.date:
            target = out_dir / f"ted-ed-daily-{args.date}.json"
            if not target.exists():
                print(f"ERROR: {target} not found", file=sys.stderr)
                return 1
            candidates = [target]
        if not candidates:
            print("ERROR: no ted-ed-daily-*.json under " + str(out_dir), file=sys.stderr)
            return 1
        target = candidates[-1]
        payload = json.loads(target.read_text(encoding="utf-8"))
        problems = validate(payload)
        print(f"  File: {target}")
        print(f"  Title: {payload.get('title')} — {payload.get('speaker')}")
        print(f"  Main : {payload.get('youtube_url')} ({payload.get('youtube_id')})")
        print(f"  Qs   : {len(payload.get('core_questions') or [])}")
        print(f"  Dig  : {len(payload.get('dig_deeper') or [])} related videos")
        if problems:
            print("CHECK FAILED: " + "; ".join(problems), file=sys.stderr)
            return 1
        print("CHECK OK")
        return 0

    try:
        payload = build_payload(args)
    except Exception as exc:
        print(f"ERROR: could not parse TED-Ed Daily mail: {exc}", file=sys.stderr)
        return 1

    problems = validate(payload)
    if problems:
        print("ERROR: parsed mail is incomplete: " + "; ".join(problems), file=sys.stderr)
        print(json.dumps(payload, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1

    out_dir.mkdir(parents=True, exist_ok=True)
    dated = out_dir / f"ted-ed-daily-{payload['date']}.json"
    latest = out_dir / "ted-ed-daily-latest.json"
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    dated.write_text(text, encoding="utf-8")
    latest.write_text(text, encoding="utf-8")

    print(f"  TED-Ed Daily parsed → {dated}")
    print(f"  Title   : {payload['title']} — {payload['speaker']}")
    print(f"  Video   : {payload['youtube_url']} (thumb: {payload['thumbnail']})")
    print(f"  Qs      : {len(payload['core_questions'])}")
    for q in payload["core_questions"]:
        print(f"            - {q}")
    print(f"  DigDeeper: {len(payload['dig_deeper'])} videos")
    for d in payload["dig_deeper"]:
        print(f"            - {d['title']} → {d['url']}")
    print(f"  Latest  : {latest}")
    print("CHECK OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
