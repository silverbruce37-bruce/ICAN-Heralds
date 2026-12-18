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
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from space_lab_block import (  # noqa: E402
    _default_space_lab,
    _deep_merge,
    assess_apod_rights,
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
    # block-level tags separate text; inline tags (links, strong, em) do not
    fragment = re.sub(
        r"</?(?:p|div|br|li|ul|ol|tr|td|th|h[1-6]|table|section|figure|figcaption|blockquote)\b[^>]*>",
        " ", fragment, flags=re.I)
    fragment = re.sub(r"<[^>]+>", "", fragment)
    text = html_lib.unescape(fragment).replace("\u00a0", " ")
    text = re.sub(r"\s+", " ", text).strip()
    # inline links introduce a space before punctuation / closing quotes — tidy it
    text = re.sub(r"\s+([,.;:!?])", r"\1", text)
    text = re.sub(r"\s+([”’])", r"\1", text)
    text = re.sub(r"([“‘])\s+", r"\1", text)
    return text


def _meta_row(page: str, label_pattern: str) -> str:
    """Read a <th>label</th><td>value</td> meta row from a NASA media page."""
    pat = rf'<th[^>]*>\s*(?:{label_pattern})\s*:?\s*</th>\s*<td[^>]*>(.*?)</td>'
    m = re.search(pat, page, re.S | re.I)
    return _strip_tags(m.group(1)) if m else ""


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
            credit = re.sub(r"\s+", " ", _s(data.get("copyright")))
            page_url = "https://apod.nasa.gov/apod/astropix.html"
            apod_date = _s(data.get("date"))
            if re.match(r"^\d{4}-\d{2}-\d{2}$", apod_date):
                page_url = f"https://apod.nasa.gov/apod/ap{apod_date[2:4]}{apod_date[5:7]}{apod_date[8:10]}.html"
            return {
                "date": apod_date,
                "title": _s(data.get("title")),
                "explanation": _s(data.get("explanation")),
                "image_url": image_url,
                "source_image_url": image_url,
                "credit": credit,
                "page_url": page_url,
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
    if not title:
        m = re.search(r'property="og:title"\s+content="([^"]+)"', page, re.S)
        if m:
            og_title = html_lib.unescape(m.group(1)).strip()
            m2 = re.match(r"^APOD:\s*\d{4}\s+\w+\s+\d+\s*-\s*(.+?)\s*-\s*NASA Science$", og_title)
            title = m2.group(1).strip() if m2 else og_title
    if not title:
        m = re.search(r'<h1[^>]*>(.*?)</h1>', page, re.S)
        if m:
            cand = _strip_tags(m.group(1))
            if cand.lower() not in ("astronomy picture of the day", "apod"):
                title = cand

    explanation = ""
    m = re.search(r'<p[^>]*class="[^"]*media-detail-hero__description[^"]*"[^>]*>(.*?)</p>', page, re.S)
    if m:
        explanation = _strip_tags(m.group(1))
        explanation = re.sub(r"^\s*Explanation:\s*", "", explanation, flags=re.I)
        explanation = re.sub(r"\s*Tomorrow['’]s picture:.*$", "", explanation, flags=re.I | re.S).strip()

    date_iso = _iso_from_long_date(_meta_row(page, r"Date"))
    # The meta row is labelled “Credit & Copyright” (colon optional) for
    # copyrighted APOD photos and “Credit” for NASA-produced ones.
    credit = _meta_row(page, r"(?:Image\s+)?Credit(?:\s*(?:&amp;|&)\s*Copyright)?")

    if not title or not explanation:
        return None
    return {
        "date": date_iso,
        "title": title,
        "explanation": explanation,
        "image_url": image_url,
        "source_image_url": image_url,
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


# ── image rights & image generation ────────────────────────────────────────
#
# APOD photos belong to the astrophotographer named in the credit line unless
# the credit clearly says they are NASA's own public-domain material.
#
#   reuse confirmed (NASA public domain) → download the NASA original (with credit)
#   otherwise → NEVER save or hotlink the original. Generate a brand-new image
#               by text-to-image from the scene description (never image-to-image
#               or an edit of the original), and show it as an “AI reconstruction”
#               next to the photographer credit and a link to the NASA page.
#   generation failed → render only the “View original NASA photo” link.

OPENAI_IMAGE_URL = "https://api.openai.com/v1/images/generations"
OPENAI_MODELS = ["gpt-image-1-mini", "gpt-image-1", "dall-e-3"]
IMAGE_USER_AGENT = "ICANHeralds-SpaceLab/2.0 (educational newsletter; +https://ican-heralds.vercel.app/)"


def _log(msg: str) -> None:
    print(f"  [space-lab] {msg}", file=sys.stderr, flush=True)


def _download_original_image(image_url: str, final_path: Path) -> bool:
    """Download a NASA original that is confirmed public domain."""
    if not image_url:
        return False
    try:
        req = urllib.request.Request(image_url, headers={"User-Agent": IMAGE_USER_AGENT, "Accept": "*/*"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read()
        if len(raw) < 2000:
            return False
        tmp = final_path.with_suffix(final_path.suffix + ".tmp")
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
            img.save(final_path, "JPEG", quality=84, optimize=True)
            tmp.unlink(missing_ok=True)
        except Exception:
            tmp.replace(final_path)
        return final_path.exists() and final_path.stat().st_size > 2000
    except Exception as exc:
        _log(f"original download failed: {exc}")
        return False


def build_image_prompt(apod: dict, date: str = "") -> str:
    """Text-only scene description for a brand-new image (never the original photo)."""
    title = _s(apod.get("title"))
    explanation = _s(apod.get("explanation") or apod.get("explanation_en"))
    summary = " ".join(re.split(r"(?<=[.!?])\s+", explanation)[:3]).strip()
    theme = theme_for_date(date) if date else {}
    bits = [
        "Create a brand-new, original high-resolution astrophotography-style image inspired by the astronomy topic below.",
        f"Topic: {title}." if title else "",
        f"Scene description: {summary}" if summary else "",
        f"Theme: {theme.get('en')}." if theme.get("en") else "",
        "Visual style: photorealistic deep-sky or night-sky astrophotography, natural colours, crisp fine detail, rich star field, wide landscape composition.",
        "Important: make a completely new picture — do not reproduce any existing photograph or composition; include no text, letters, numbers, watermarks, logos, borders or signatures, and no people.",
    ]
    return " ".join(b for b in bits if b)


def _http_post_json(url: str, payload: dict, headers: dict, timeout: int = 90) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "ignore")
        try:
            return exc.code, json.loads(body)
        except Exception:
            return exc.code, {"raw": body[:400]}
    except Exception as exc:
        return 0, {"error": {"message": str(exc)}}


def generate_similar_image(prompt: str, out_path: Path, timeout: int = 150) -> tuple[bool, dict]:
    """Generate a NEW image by text-to-image (OpenAI Images API when configured)."""
    import base64
    import time

    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        return False, {"reason": "no OPENAI_API_KEY"}
    forced = os.environ.get("OPENAI_IMAGE_MODEL", "").strip()
    models = ([forced] if forced else []) + [m for m in OPENAI_MODELS if m != forced]
    deadline = time.time() + timeout
    last = {"reason": "openai image generation failed"}
    for model in models:
        if time.time() > deadline:
            last = {"reason": "deadline"}
            break
        payload = {"model": model, "prompt": prompt, "n": 1}
        if model.startswith("dall-e"):
            payload.update({"size": "1792x1024", "quality": "standard", "response_format": "url"})
        else:
            payload.update({
                "size": "1536x1024",
                "quality": os.environ.get("OPENAI_IMAGE_QUALITY", "medium"),
                "output_format": "jpeg",
                "background": "opaque",
            })
        code, body = _http_post_json(
            OPENAI_IMAGE_URL, payload,
            {"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        )
        if code == 200 and isinstance(body, dict) and body.get("data"):
            item = body["data"][0]
            raw = None
            try:
                if item.get("b64_json"):
                    raw = base64.b64decode(item["b64_json"])
                elif item.get("url"):
                    req = urllib.request.Request(item["url"], headers={"User-Agent": IMAGE_USER_AGENT})
                    with urllib.request.urlopen(req, timeout=60) as resp:
                        raw = resp.read()
            except Exception as exc:
                last = {"reason": f"{model} download: {exc}"}
                continue
            if not raw or len(raw) < 2000:
                last = {"reason": f"{model}: empty response"}
                continue
            out_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = out_path.with_suffix(".tmp")
            tmp.write_bytes(raw)
            try:
                from PIL import Image  # type: ignore

                img = Image.open(tmp).convert("RGB")
                max_w = 1400
                if img.width > max_w:
                    h = int(img.height * max_w / img.width)
                    img = img.resize((max_w, h), Image.LANCZOS)
                img.save(out_path, "JPEG", quality=84, optimize=True)
                tmp.unlink(missing_ok=True)
            except Exception:
                tmp.replace(out_path)
            return True, {"provider": "openai", "model": model}
        msg = str((body.get("error") or {}).get("message", body))[:220] if isinstance(body, dict) else str(body)[:220]
        last = {"reason": f"{model} HTTP {code}: {msg}"}
        _log(f"openai {model} → HTTP {code}: {msg}")
        if code in (401, 403):
            break
        if code == 429:
            time.sleep(min(20, max(2, deadline - time.time())))
    return False, last


def save_apod_cache(date: str, apod: dict, update_latest: bool | None = None) -> None:
    payload = {"fetched_at": datetime.now(MANILA).isoformat(timespec="seconds"), "apod": apod}
    if date:
        Path(f"data/space-lab-apod-{date}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if update_latest is None:
        update_latest = (not date) or date == _latest_daily_date()
    if update_latest:
        Path("data/space-lab-apod-latest.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _apply_rights_fields(apod: dict) -> dict:
    rights = assess_apod_rights(apod)
    apod["license_status"] = rights["license_status"]
    apod["license_basis"] = rights["license_basis"]
    apod["reuse_confirmed"] = rights["reuse_confirmed"]
    source = _s(apod.get("source_image_url")) or _s(apod.get("image_url"))
    if source:
        apod["source_image_url"] = source
    if not rights["reuse_confirmed"]:
        apod["image_url"] = ""
    return apod


def _merge_api_page(api: dict | None, page: dict | None) -> dict | None:
    if not api:
        return page
    if not page:
        return api
    same = _s(api.get("title")).lower() == _s(page.get("title")).lower()
    if same:
        if page.get("page_url"):
            api["page_url"] = page["page_url"]
        if not api.get("credit"):
            api["credit"] = page.get("credit") or ""
        if not api.get("date"):
            api["date"] = page.get("date") or ""
        if not api.get("source_image_url"):
            api["source_image_url"] = page.get("source_image_url") or ""
    return api


def fetch_apod(date: str = "", use_cache: bool = True, cache_date: str = "") -> dict:
    """Fetch APOD metadata: cache → API + APOD page → static fallback. Saves the cache.
    No photo is downloaded or generated here — see prepare_space_lab_image()."""
    cache_key = cache_date or date or datetime.now(MANILA).strftime("%Y-%m-%d")
    cache_path = Path(f"data/space-lab-apod-{cache_key}.json")
    if use_cache and cache_path.exists():
        try:
            saved = json.loads(cache_path.read_text(encoding="utf-8"))
            if isinstance(saved, dict) and (saved.get("apod") or {}).get("title"):
                return _apply_rights_fields(saved.get("apod"))
        except Exception:
            pass

    api = page = None
    try:
        api = fetch_apod_api()
    except Exception:
        api = None
    try:
        page = fetch_apod_page()
    except Exception:
        page = None
    apod = _merge_api_page(api, page)
    if not apod or not apod.get("title") or not apod.get("explanation"):
        apod = page if (page and page.get("title") and page.get("explanation")) else api
    if not apod or not apod.get("title"):
        apod = load_static_fallback()

    _apply_rights_fields(apod)
    apod.setdefault("fetched_at", datetime.now(MANILA).isoformat(timespec="seconds"))
    save_apod_cache(cache_key, apod)
    return apod


def prepare_space_lab_image(apod: dict, date: str, force: bool = False) -> dict:
    """Decide and produce the photo slot for the edition.

    * Reuse clearly confirmed (NASA public domain) → download the original, show credit.
    * Otherwise → text-to-image a brand-new similar image (`space-lab-ai.jpg`).
      The original NASA photo is never saved, copied or hotlinked.
    * Generation unavailable/failed → link_only (a “View original NASA photo” link).
    """
    apod = _apply_rights_fields(apod)
    edition = date or datetime.now(MANILA).strftime("%Y-%m-%d")
    out_dir = Path("images/editions") / edition
    out_dir.mkdir(parents=True, exist_ok=True)
    rel_ai = f"images/editions/{edition}/space-lab-ai.jpg"
    rel_orig = f"images/editions/{edition}/space-lab-apod.jpg"

    if apod.get("reuse_confirmed"):
        src = _s(apod.get("source_image_url")) or _s(apod.get("image_url"))
        if src and _download_original_image(src, out_dir / "space-lab-apod.jpg"):
            apod.update({"image_mode": "licensed", "local_image": rel_orig,
                         "image_url": src, "ai_generated": False})
            return apod
        _log(f"public-domain original unavailable for {edition} — building an AI reconstruction instead")

    # Not confirmed to be reusable → remove any leftover original copy and never link it.
    try:
        (out_dir / "space-lab-apod.jpg").unlink(missing_ok=True)
    except Exception:
        pass
    ai_path = Path(rel_ai)
    if (not force and apod.get("image_mode") == "ai_reconstruction"
            and _s(apod.get("local_image")) == rel_ai
            and ai_path.exists() and ai_path.stat().st_size > 20000):
        apod["image_url"] = ""
        apod["ai_generated"] = True
        return apod

    prompt = build_image_prompt(apod, edition)
    ok, info = generate_similar_image(prompt, ai_path, timeout=150)
    if ok:
        apod.update({
            "image_mode": "ai_reconstruction",
            "local_image": rel_ai,
            "image_url": "",
            "ai_generated": True,
            "ai_prompt": prompt,
            "ai_provider": _s(info.get("provider")),
            "ai_model": _s(info.get("model")),
            "ai_generated_at": datetime.now(MANILA).isoformat(timespec="seconds"),
        })
    else:
        _log(f"AI reconstruction unavailable for {edition} ({info.get('reason', 'unknown')}) — link-only fallback")
        apod.update({
            "image_mode": "link_only",
            "local_image": "",
            "image_url": "",
            "ai_generated": False,
            "ai_error": _s(info.get("reason"))[:300],
        })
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
- Source page: {apod.get('page_url')}
- Note: the photo itself is not shown as-is (copyright). Ask students to picture the scene from this description, not a specific image.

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
    ap.add_argument("--fetch-only", action="store_true", help="only fetch the APOD metadata and save the cache")
    ap.add_argument("--generate-image", action="store_true", help="(re)prepare the Space Lab photo slot (licensed original or AI reconstruction)")
    ap.add_argument("--force-image", action="store_true", help="regenerate the AI reconstruction even when it already exists")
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

    if args.generate_image:
        cached_apod = prepare_space_lab_image(cached_apod, date, force=args.force_image)
        save_apod_cache(date, cached_apod)
        print(f"  Space Lab image for {date}: {cached_apod.get('image_mode')} · {cached_apod.get('local_image') or '(link only)'}")
        return 0

    if args.prompt:
        print(build_prompt(date, cached_apod, daily))
        return 0

    # --fill: decide and build the photo slot before rendering the lesson
    cached_apod = prepare_space_lab_image(cached_apod, date, force=args.force_image)
    save_apod_cache(date, cached_apod)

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
