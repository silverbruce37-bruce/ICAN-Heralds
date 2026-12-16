#!/usr/bin/env python3
"""ICAN Heralds — Space Lab (NASA APOD + weekday theme) builder.

    python3 scripts/space-lab.py --date 2026-12-17 --fill      # fetch + build + write daily['space_lab']
    python3 scripts/space-lab.py --date 2026-12-17 --check     # verify only
    python3 scripts/space-lab.py --date 2026-12-17 --prompt    # print the LLM prompt
    python3 scripts/space-lab.py --date 2026-12-17 --print     # print the space_lab JSON

Content sourcing, with fallbacks at every step:
    1. NASA APOD API  https://api.nasa.gov/planetary/apod?api_key=DEMO_KEY
    2. NASA APOD page https://science.nasa.gov/apod/ (scraped when the API times out)
    3. data/space-lab-fallback.json (+ a Wikimedia Commons celestial image)

Then, like the TED-Ed layered lesson:
    generic defaults (theme rotation + glossary) → data/space-lab-lesson-<date>.json
    → optional LLM draft (data/space-lab-llm-<date>.json) → write daily['space_lab'].

Weekday rotation: Mon solar system · Tue stars & galaxies · Wed black holes/gravity
· Thu rockets & space exploration · Fri exoplanets & life · Sat/Sun space quiz review.
"""

from __future__ import annotations

import argparse
import html as html_lib
import json
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from space_lab_block import (  # noqa: E402
    _default_space_lab,
    _deep_merge,
    normalize_space_lab,
    space_lab_problems,
    theme_for_date,
)

MANILA = timezone(timedelta(hours=8))
APOD_API = "https://api.nasa.gov/planetary/apod?api_key=DEMO_KEY&thumbs=true"
APOD_PAGE = "https://science.nasa.gov/apod/"
USER_AGENT = "ICANHeralds-SpaceLab/1.0 (educational newsletter; +https://ican-heralds.vercel.app/)"


def _s(value) -> str:
    return str(value or "").strip()


def _latest_daily_date() -> str:
    files = sorted(Path("data").glob("daily-*.json"))
    return files[-1].stem.replace("daily-", "") if files else ""


def _http_get(url: str, timeout: int = 20) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _strip_tags(fragment: str) -> str:
    fragment = re.sub(r"<(script|style)\b.*?</\1>", " ", fragment or "", flags=re.S | re.I)
    fragment = re.sub(r"<[^>]+>", " ", fragment)
    text = html_lib.unescape(fragment).replace("\u00a0", " ")
    text = re.sub(r"\s+", " ", text).strip()
    # inline links introduce a space before punctuation / closing quotes — tidy it
    text = re.sub(r"\s+([,.;:!?])", r"\1", text)
    text = re.sub(r"\s+([”’])", r"\1", text)
    text = re.sub(r"([“‘])\s+", r"\1", text)
    return text


def _iso_from_long_date(text: str) -> str:
    text = _s(text)
    for fmt in ("%B %d, %Y", "%b %d, %Y", "%Y-%m-%d", "%m/%d/%Y"):
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except Exception:
            continue
    return ""


# ── 1. NASA APOD API ────────────────────────────────────────────────────────

def fetch_apod_api(timeout: int = 12, attempts: int = 2) -> dict | None:
    for _ in range(attempts):
        try:
            raw = _http_get(APOD_API, timeout=timeout)
            data = json.loads(raw.decode("utf-8", "replace"))
            if not isinstance(data, dict) or not data.get("title"):
                continue
            image_url = _s(data.get("hdurl")) or _s(data.get("url"))
            media_type = _s(data.get("media_type")) or "image"
            if media_type != "image":
                image_url = _s(data.get("thumbnail_url")) or image_url
            credit = _s(data.get("copyright")).replace("\n", " ")
            return {
                "date": _s(data.get("date")),
                "title": _s(data.get("title")),
                "explanation": _s(data.get("explanation")),
                "image_url": image_url,
                "credit": credit,
                "page_url": "https://apod.nasa.gov/apod/astropix.html",
                "source": "NASA Astronomy Picture of the Day",
                "media_type": media_type,
                "fetched_via": "nasa-api",
            }
        except Exception:
            continue
    return None


# ── 2. NASA APOD page scrape (API outage fallback) ──────────────────────────

def fetch_apod_page(timeout: int = 30) -> dict | None:
    try:
        raw = _http_get(APOD_PAGE, timeout=timeout)
        page = raw.decode("utf-8", "replace")
    except Exception:
        return None

    # page link of the image-article entry (also used for the photo's img)
    page_url = ""
    image_url = ""
    m = re.search(r'href="(https://science\.nasa\.gov/image-article/apod-[^"]+)"[^>]*>\s*<img[^>]+src="([^"]+)"', page)
    if m:
        page_url = html_lib.unescape(m.group(1))
        image_url = html_lib.unescape(m.group(2))
    if not page_url:
        m = re.search(r'href="(https://science\.nasa\.gov/image-article/apod-[^"]+)"', page)
        if m:
            page_url = html_lib.unescape(m.group(1))
    if not image_url:
        m = re.search(r'property="og:image"\s+content="([^"]+)"', page)
        if m:
            image_url = html_lib.unescape(m.group(1))

    title = ""
    m = re.search(r'<h2[^>]*class="[^"]*display-48[^"]*"[^>]*>(.*?)</h2>', page, re.S)
    if m:
        title = _strip_tags(m.group(1))

    explanation = ""
    m = re.search(r'<p[^>]*class="[^"]*media-detail-hero__description[^"]*"[^>]*>(.*?)</p>', page, re.S)
    if m:
        explanation = _strip_tags(m.group(1))
        explanation = re.sub(r"^\s*Explanation:\s*", "", explanation, flags=re.I)
        explanation = re.sub(r"\s*Tomorrow['’]s picture:.*$", "", explanation, flags=re.I | re.S).strip()

    date_iso = ""
    m = re.search(r'Date:\s*</th>\s*<td[^>]*>(.*?)</td>', page, re.S)
    if m:
        date_iso = _iso_from_long_date(_strip_tags(m.group(1)))

    credit = ""
    m = re.search(r'Credit\s*&amp;\s*Copyright:\s*</th>\s*<td[^>]*>(.*?)</td>', page, re.S)
    if m:
        credit = _strip_tags(m.group(1))

    if not title or not explanation:
        return None
    return {
        "date": date_iso,
        "title": title,
        "explanation": explanation,
        "image_url": image_url,
        "credit": credit,
        "page_url": page_url or APOD_PAGE,
        "source": "NASA Astronomy Picture of the Day",
        "media_type": "image",
        "fetched_via": "apod-page",
    }


# ── 3. Static fallback ──────────────────────────────────────────────────────

BUILTIN_FALLBACK = {
    "date": "2026-12-16",
    "title": "LBN 777: the Baby Eagle Nebula",
    "explanation": "From Baby Eagle to baby stars! Today’s image reveals LBN 777, also known as the Baby Eagle Nebula. Despite being relatively faint, this nebula is listed in Beverly Lynds’ Catalogue of Bright Nebulas. Its yellow-brown glow is not produced by the cloud itself. Instead, starlight scatters off of tiny dust grains, turning an otherwise dark region of space into a reflection nebula. It is fitting that the Baby Eagle is located in the Taurus Molecular Cloud, a network of cold clouds of dust and molecular hydrogen that clump together to form baby stars. The Baby Eagle Nebula is also known as the Vulture Head Nebula. The habit of seeing familiar forms in the sky connects modern astrophotography with humanity’s oldest sky stories.",
    "image_url": "https://assets.science.nasa.gov/dynamicimage/assets/science/cds/apod/apod/2026/december/11499.png?w=1400&fit=clip",
    "credit": "Nicola Bugin",
    "page_url": "https://science.nasa.gov/image-article/apod-2026-december-16-lbn-777-the-baby-eagle-nebula/",
    "source": "NASA Astronomy Picture of the Day (static fallback)",
    "media_type": "image",
    "wikimedia_fallback": "https://upload.wikimedia.org/wikipedia/commons/thumb/6/68/Pillars_of_creation_2014_HST_WFC3-UVIS_full-res_denoised.jpg/1280px-Pillars_of_creation_2014_HST_WFC3-UVIS_full-res_denoised.jpg",
    "wikimedia_credit": "NASA / ESA / Hubble Heritage Team (STScI/AURA) — public domain via Wikimedia Commons",
    "fetched_via": "static-fallback",
}


def load_static_fallback() -> dict:
    p = Path("data/space-lab-fallback.json")
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            apod = data.get("apod") if isinstance(data, dict) else None
            if isinstance(apod, dict) and apod.get("title"):
                out = dict(apod)
                out.setdefault("fetched_via", "static-fallback")
                return out
        except Exception:
            pass
    return dict(BUILTIN_FALLBACK)


# ── local image (so the page never depends on a remote host) ────────────────

def download_local_image(image_url: str, date: str, wikimedia_url: str = "", wikimedia_credit: str = "") -> tuple[str, str]:
    """Download the APOD image into images/editions/<date>/ and optionally shrink it.
    Returns (local_path, credit_override)."""
    if not image_url and not wikimedia_url:
        return "", ""
    out_dir = Path("images/editions") / (date or "latest")
    out_dir.mkdir(parents=True, exist_ok=True)
    candidates = [(image_url, ""), (wikimedia_url, wikimedia_credit)]
    for url, credit in candidates:
        if not url:
            continue
        try:
            head = url.split("?")[0].lower()
            ext = ".jpg" if head.endswith((".jpg", ".jpeg")) else ".png" if head.endswith(".png") else ".jpg"
            tmp = out_dir / ("space-lab-apod-raw" + ext)
            raw = _http_get(url, timeout=60)
            if len(raw) < 2000:
                continue
            tmp.write_bytes(raw)
            try:
                from PIL import Image  # type: ignore

                img = Image.open(tmp)
                if img.mode in ("RGBA", "LA", "P"):
                    bg = Image.new("RGB", img.size, (255, 255, 255))
                    img = img.convert("RGBA")
                    bg.paste(img, mask=img.split()[-1])
                    img = bg
                else:
                    img = img.convert("RGB")
                max_w = 1400
                if img.width > max_w:
                    h = int(img.height * max_w / img.width)
                    img = img.resize((max_w, h), Image.LANCZOS)
                final = out_dir / "space-lab-apod.jpg"
                img.save(final, "JPEG", quality=84, optimize=True)
                tmp.unlink(missing_ok=True)
                return str(final), credit
            except Exception:
                # Pillow missing or conversion failed — keep the raw download
                final = out_dir / ("space-lab-apod" + ext)
                tmp.replace(final)
                return str(final), credit
        except Exception:
            continue
    return "", ""


def fetch_apod(date: str = "", use_cache: bool = True, cache_date: str = "") -> dict:
    """Fetch the APOD: cache → API → APOD page → static fallback. Saves the cache."""
    cache_key = cache_date or date or datetime.now(MANILA).strftime("%Y-%m-%d")
    cache_path = Path(f"data/space-lab-apod-{cache_key}.json")
    if use_cache and cache_path.exists():
        try:
            saved = json.loads(cache_path.read_text(encoding="utf-8"))
            if isinstance(saved, dict) and (saved.get("apod") or {}).get("title"):
                return saved.get("apod")
        except Exception:
            pass

    apod = None
    for fn in (lambda: fetch_apod_api(), lambda: fetch_apod_page()):
        try:
            apod = fn()
        except Exception:
            apod = None
        if apod and apod.get("title") and apod.get("explanation"):
            break
        apod = None
    if not apod:
        apod = load_static_fallback()

    # local copy of the photo (falls back to the Wikimedia celestial image)
    local, credit_override = download_local_image(
        apod.get("image_url") or "", date or cache_key,
        apod.get("wikimedia_fallback") or "", apod.get("wikimedia_credit") or "")
    if local:
        apod["local_image"] = local
        if credit_override:
            apod["credit"] = apod.get("credit") or credit_override
            apod["credit_line_image"] = credit_override
    apod.setdefault("fetched_at", datetime.now(MANILA).isoformat(timespec="seconds"))

    payload = {"fetched_at": datetime.now(MANILA).isoformat(timespec="seconds"), "apod": apod}
    cache_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    Path("data/space-lab-apod-latest.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return apod


# ── curated / LLM overlays ─────────────────────────────────────────────────

def load_curated(date: str) -> dict:
    for name in (f"space-lab-lesson-{date}.json",):
        p = Path("data") / name
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8")) or {}
            except Exception:
                return {}
    return {}


def load_llm(date: str, llm_file: str = "") -> dict:
    candidates = [llm_file] if llm_file else []
    candidates.append(f"data/space-lab-llm-{date}.json")
    for name in candidates:
        if not name:
            continue
        p = Path(name)
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, dict) and data:
                    return data
            except Exception:
                continue
    return {}


def build_prompt(date: str, apod: dict, daily: dict) -> str:
    theme = theme_for_date(date)
    word = daily.get("word_of_day") or {}
    cover = daily.get("cover_story") or {}
    return f"""You are a bilingual (English/Korean) astronomy teacher writing the "Space Lab" side corner for ICAN Heralds students aged 12–18.

TODAY: {date} ({theme.get('weekday_en')}) — THEME OF THE DAY: {theme.get('en')} / {theme.get('kr')}

NASA APOD (Astronomy Picture of the Day)
- Title: {apod.get('title')}
- APOD date: {apod.get('date')}
- Credit: {apod.get('credit')}
- Explanation (NASA original): {apod.get('explanation')}
- Image: {apod.get('image_url')}

TODAY'S NEWSPAPER CONTEXT
- Word of the day: {word.get('word')} — {word.get('definition_en')}
- Cover story: {cover.get('headline_en')}

Return ONLY valid JSON (no markdown fences) that fills the four Space Lab layers. Every field needs natural Korean for students:
{{
  "apod": {{"title_kr": "Korean title of the APOD object"}},
  "explanation_kr": "Natural Korean translation/summary of the NASA explanation",
  "observe": {{
    "summary_en": "1–2 sentences summarising the photo",
    "summary_kr": "같은 요약의 한국어 1~2문장"
  }},
  "decode": {{
    "intro_en": "one sentence intro", "intro_kr": "한국어 한 문장",
    "principles": [
      {{"icon": "💡", "tag_en": "Light", "tag_kr": "빛", "title_en": "...", "title_kr": "...", "text_en": "2-3 sentences with an everyday analogy", "text_kr": "같은 내용의 한국어"}},
      {{"icon": "🧭", "tag_en": "Distance", "tag_kr": "거리", "title_en": "...", "title_kr": "...", "text_en": "...", "text_kr": "..."}},
      {{"icon": "🧲", "tag_en": "Gravity", "tag_kr": "중력", "title_en": "...", "title_kr": "...", "text_en": "...", "text_kr": "..."}}
    ]
  }},
  "scale": {{
    "intro_en": "...", "intro_kr": "...",
    "facts": [
      {{"label_en": "...", "label_kr": "...", "value": "number + unit", "note_en": "how it compares with Earth or daily life", "note_kr": "한국어 비교 설명"}}
    ],
    "vocab": [
      {{"word": "English term", "meaning_en": "...", "meaning_kr": "...", "example_en": "...", "example_kr": "..."}}
    ]
  }},
  "think": {{
    "question_en": "ONE open question that invites 1–2 English sentences; connect the APOD topic with the weekday theme when possible",
    "question_kr": "같은 질문의 한국어",
    "hint_en": "a short sentence starter hint", "hint_kr": "한국어 힌트",
    "min_sentences": 1, "max_sentences": 2, "min_words": 8, "pass_at_least": 2,
    "concepts": [
      {{"id": "short_id", "label_en": "...", "label_kr": "...", "keywords": ["lowercase keyword", "..."]}}
    ],
    "model_en": "a 1–2 sentence model answer", "model_kr": "모범 답안의 한국어"
  }}
}}

Rules:
- Use ONLY facts supported by the NASA explanation or well-established astronomy (distances, speed of light, sizes). Never invent numbers, names or quotes.
- scale.facts: exactly 3 items with concrete numbers compared with Earth or daily life (light travel time, size ratio, temperature, etc.).
- scale.vocab: 3–4 essential English vocabulary words from the photo's topic, each with a short meaning and example.
- decode.principles: exactly 3 items; explain light, gravity, distance or temperature with a simple analogy a 12-year-old can picture.
- think.concepts: 3 items; keywords are lowercase English words/phrases a good 1–2 sentence answer would plausibly contain.
- Every *_kr field must read like natural Korean written for students.
- Return ONLY the JSON object."""


def main() -> int:
    ap = argparse.ArgumentParser(description="Build/verify daily['space_lab'] from NASA APOD")
    ap.add_argument("--date", default="", help="edition date YYYY-MM-DD (default: latest daily file)")
    ap.add_argument("--fill", action="store_true", help="fetch + build + write daily['space_lab'] (default)")
    ap.add_argument("--check", action="store_true", help="verify only")
    ap.add_argument("--prompt", action="store_true", help="print the LLM prompt")
    ap.add_argument("--print", action="store_true", help="print the space_lab JSON")
    ap.add_argument("--fetch-only", action="store_true", help="only fetch the APOD and save the cache")
    ap.add_argument("--no-fetch", action="store_true", help="use the cached APOD only")
    ap.add_argument("--refetch", action="store_true", help="ignore the APOD cache")
    ap.add_argument("--llm-file", default="", help="merge this LLM JSON draft")
    args = ap.parse_args()

    date = args.date or _latest_daily_date() or datetime.now(MANILA).strftime("%Y-%m-%d")
    daily_path = Path(f"data/daily-{date}.json")
    daily = {}
    if daily_path.exists():
        daily = json.loads(daily_path.read_text(encoding="utf-8"))

    if args.check:
        sl = normalize_space_lab(daily)
        problems = space_lab_problems(sl)
        print(f"  Edition : {daily_path}")
        if sl:
            print(f"  APOD    : {sl.get('apod', {}).get('title')} ({sl.get('apod', {}).get('date')})")
            print(f"  Theme   : {sl.get('theme', {}).get('weekday_en')} · {sl.get('theme', {}).get('en')}")
        if problems:
            print("CHECK FAILED: " + "; ".join(problems), file=sys.stderr)
            return 1
        print("CHECK OK")
        return 0

    # APOD: reuse the daily's stored APOD only if cached file exists; fetch otherwise
    cached_apod = None
    if not args.refetch:
        cached_apod = fetch_apod(date, use_cache=True)
    else:
        cached_apod = None
    if cached_apod is None and not args.no_fetch:
        cached_apod = fetch_apod(date, use_cache=False)
    if cached_apod is None:
        cached_apod = load_static_fallback()

    if args.fetch_only:
        print(f"  APOD saved for {date}: {cached_apod.get('title')} ({cached_apod.get('fetched_via')})")
        return 0

    if args.prompt:
        print(build_prompt(date, cached_apod, daily))
        return 0

    theme = theme_for_date(date)
    base = _default_space_lab(date, cached_apod, theme)
    curated = load_curated(date)
    llm = load_llm(date, args.llm_file)
    merged = _deep_merge(base, curated)
    merged = _deep_merge(merged, llm)
    space_lab = normalize_space_lab({"edition_date": date, "space_lab": merged}) or merged
    problems = space_lab_problems(space_lab)

    if args.print:
        print(json.dumps(space_lab, ensure_ascii=False, indent=2))
        return 0 if not problems else 1

    if not daily_path.exists():
        print(f"ERROR: {daily_path} not found — generate today's edition first", file=sys.stderr)
        return 1
    daily["space_lab"] = space_lab
    daily_path.write_text(json.dumps(daily, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"  Edition : {daily_path}")
    print(f"  APOD    : {space_lab.get('apod', {}).get('title')} ({space_lab.get('apod', {}).get('date')}) via {cached_apod.get('fetched_via')}")
    print(f"  Theme   : {theme.get('weekday_en')} · {theme.get('en')}")
    print(f"  Layers  : decode {len((space_lab.get('decode') or {}).get('principles') or [])} · "
          f"facts {len((space_lab.get('scale') or {}).get('facts') or [])} · "
          f"vocab {len((space_lab.get('scale') or {}).get('vocab') or [])} · "
          f"concepts {len((space_lab.get('think') or {}).get('concepts') or [])}")
    print(f"  space_lab written to {daily_path}")
    if problems:
        print("  NOTE: " + "; ".join(problems), file=sys.stderr)
        return 1
    print("CHECK OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
