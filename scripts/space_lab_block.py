#!/usr/bin/env python3
"""ICAN Heralds — Space Lab side corner (4-step space layered learning).

The data lives in daily["space_lab"] (built by scripts/space-lab.py):

    theme        weekday rotation (Mon planets … Thu rockets/exploration … Sat/Sun quiz)
    apod         NASA Astronomy Picture of the Day (image, title, credit, explanation)
    01 observe   — the photo + 1-2 sentence summary
    02 decode    — light / gravity / distance / temperature explained with everyday analogies
    03 scale     — size & distance compared with Earth and daily life + English vocabulary
    04 think     — one open question; student writes 1-2 English sentences, instant concept
                   check, then compares with the model answer

`normalize_space_lab(daily)` fills every missing field so an edition without an
LLM draft (or with only the fetched APOD) still renders completely.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

DATA_DIR = Path("data")

WEEKDAY_EN = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
WEEKDAY_KR = ["월요일", "화요일", "수요일", "목요일", "금요일", "토요일", "일요일"]

# Python weekday(): Monday=0 … Sunday=6
THEMES = {
    0: {"id": "solar_system", "icon": "🪐", "en": "Solar System · Planets", "kr": "태양계 · 행성"},
    1: {"id": "stars_galaxies", "icon": "✨", "en": "Stars · Galaxies", "kr": "별과 은하"},
    2: {"id": "black_holes", "icon": "🕳️", "en": "Black Holes · Gravity · Spacetime", "kr": "블랙홀 · 중력 · 시공간"},
    3: {"id": "rockets_exploration", "icon": "🚀", "en": "Rockets · Space Exploration", "kr": "로켓 · 우주탐사"},
    4: {"id": "exoplanets_life", "icon": "🔭", "en": "Exoplanets · Life", "kr": "외계행성 · 생명"},
    5: {"id": "space_quiz", "icon": "🧠", "en": "Space Quiz Review", "kr": "우주 퀴즈 복습"},
    6: {"id": "space_quiz", "icon": "🧠", "en": "Space Quiz Review", "kr": "우주 퀴즈 복습"},
}

# A small astronomy glossary used to derive vocabulary from any APOD text.
GLOSSARY = {
    "nebula": ("a cloud of gas and dust in space", "우주 공간의 가스와 먼지 구름"),
    "reflection nebula": ("a dust cloud that shines by reflecting nearby starlight", "가까운 별의 빛을 반사해 빛나는 먼지 구름"),
    "dust": ("tiny solid grains floating in space", "우주에 떠다니는 아주 작은 고체 알갱이"),
    "star": ("a huge ball of hot gas that makes its own light", "스스로 빛을 내는 거대한 뜨거운 가스 덩어리"),
    "galaxy": ("a huge system of stars, gas and dust held by gravity", "중력으로 묶인 별·가스·먼지의 거대한 체계"),
    "planet": ("a large round body that orbits a star", "별 주위를 도는 크고 둥근 천체"),
    "orbit": ("the curved path of an object around a planet or star", "천체가 행성이나 별 주위를 도는 굽은 길"),
    "light-year": ("the distance light travels in one year (about 9.46 trillion km)", "빛이 1년 동안 가는 거리(약 9조 4,600억 km)"),
    "telescope": ("an instrument that collects light to see distant objects", "멀리 있는 천체의 빛을 모아 보는 기구"),
    "gravity": ("the force that pulls objects with mass toward each other", "질량이 있는 물체를 서로 끌어당기는 힘"),
    "black hole": ("a place where gravity is so strong that not even light can escape", "빛조차 빠져나오지 못할 만큼 중력이 센 곳"),
    "supernova": ("the explosive death of a massive star", "무거운 별이 폭발하며 끝나는 순간"),
    "molecular cloud": ("a cold, dense cloud of gas and dust where stars are born", "별이 태어나는 차갑고 촘촘한 가스·먼지 구름"),
    "constellation": ("a pattern of stars that people name in the sky", "사람들이 하늘에서 이름 붙인 별의 무늬"),
    "infrared": ("light with wavelengths longer than red light — felt as heat", "붉은빛보다 파장이 긴 빛 — 열로 느껴짐"),
    "ultraviolet": ("light with wavelengths shorter than violet light", "보라빛보다 파장이 짧은 빛"),
    "exoplanet": ("a planet that orbits a star outside our solar system", "태양계 밖의 별 주위를 도는 행성"),
    "rocket": ("a vehicle that pushes itself forward by shooting out hot gas", "뜨거운 가스를 내뿜어 앞으로 나아가는 탈것"),
    "scatter": ("to spread light or particles in many directions", "빛이나 입자를 여러 방향으로 흩어지게 하다"),
    "astronaut": ("a person trained to travel and work in space", "우주를 여행하고 일하도록 훈련받은 사람"),
    "spacecraft": ("a vehicle or machine built to travel in space", "우주를 여행하도록 만든 탈것이나 기계"),
}


# ── small helpers ────────────────────────────────────────────────────────────

def _s(value) -> str:
    return str(value or "").strip()


def _esc(value) -> str:
    return html.escape(_s(value), quote=False)


def _attr(value) -> str:
    return html.escape(_s(value), quote=True)


def spans(en, kr) -> str:
    kr = kr or en
    return (
        f'<span class="en-content">{_esc(en)}</span>'
        f'<span class="kr-content">{_esc(kr)}</span>'
    )


def _is_dict(v) -> bool:
    return isinstance(v, dict)


def _is_list(v) -> bool:
    return isinstance(v, list)


def _deep_merge(base, overlay):
    if not _is_dict(overlay):
        return base
    out = dict(base) if _is_dict(base) else {}
    for key, val in overlay.items():
        if key.startswith("_") or val is None:
            continue
        if _is_dict(val) and _is_dict(out.get(key)):
            out[key] = _deep_merge(out[key], val)
        elif _is_list(val):
            if len(val) > 0:
                out[key] = val
        elif _is_dict(val):
            if val:
                out[key] = _deep_merge(out.get(key) if _is_dict(out.get(key)) else {}, val)
        elif _s(val) != "":
            out[key] = val
    return out


def theme_for_date(date_str: str) -> dict:
    """Weekday rotation for a YYYY-MM-DD date."""
    from datetime import datetime

    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        idx = dt.weekday()
    except Exception:
        idx = 3
    t = dict(THEMES[idx])
    t["weekday_index"] = idx
    t["weekday_en"] = WEEKDAY_EN[idx]
    t["weekday_kr"] = WEEKDAY_KR[idx]
    return t


def _first_sentences(text: str, count: int = 2) -> str:
    text = _s(text)
    if not text:
        return ""
    sentences = re.split(r"(?<=[.!?])\s+", text)
    return " ".join(s.strip() for s in sentences[:count] if s.strip())


def _clean_explanation(raw: str) -> str:
    text = _s(raw)
    text = re.sub(r"^\s*Explanation:\s*", "", text, flags=re.I)
    text = re.sub(r"\s*Tomorrow's picture:.*$", "", text, flags=re.I | re.S)
    return re.sub(r"\s+", " ", text).strip()


# ── image rights (NASA APOD) ─────────────────────────────────────────────────
# APOD photos are copyrighted by the individual astrophotographer unless the
# credit clearly says it is NASA's own public-domain material. We only reuse a
# downloaded original when that is unambiguous; otherwise the daily pipeline
# builds a text-to-image reconstruction (never editing the original) and links
# to the NASA page so the photographer is credited.

_NASA_PD_TOKENS = {
    "nasa", "nasa hq", "jpl", "jpl-caltech", "caltech", "gsfc", "goddard",
    "msfc", "marshall", "jsc", "johnson", "ksc", "kennedy", "ames",
    "langley", "nasa/gsfc", "nasa/jpl-caltech", "nasa/jpl", "nasa "
}


def is_public_domain_credit(credit: str) -> bool:
    """True only when the credit string clearly identifies NASA public-domain material."""
    text = _s(credit)
    if not text:
        return False
    norm = re.sub(r"\s+", " ", text).strip()
    if re.search(r"\bpublic\s+domain\b", norm, re.I):
        return not re.search(r"©|\(c\)|copyright", norm, re.I)
    if re.search(r"©|\(c\)|copyright|all rights reserved", norm, re.I):
        return False
    stripped = re.sub(r"^(?:image\s+)?(?:credit|courtesy)\s*:?\s*", "", norm, flags=re.I)
    stripped = re.sub(r"\s+via\s+.*$", "", stripped, flags=re.I)
    parts = [p.strip(" .()").lower() for p in re.split(r"\s*(?:,|/|;|&|\band\b)\s*", stripped) if p.strip(" .()")]
    if not parts:
        return False
    return all(part in _NASA_PD_TOKENS for part in parts)


def assess_apod_rights(apod: dict | None) -> dict:
    """Classify the APOD photo's reuse status from its credit / copyright line."""
    apod = apod if _is_dict(apod) else {}
    credit = _s(apod.get("credit"))
    if not credit:
        return {
            "credit": "",
            "license_status": "unconfirmed",
            "reuse_confirmed": False,
            "license_basis": "no photographer / permission statement found",
        }
    if is_public_domain_credit(credit):
        return {
            "credit": credit,
            "license_status": "public_domain",
            "reuse_confirmed": True,
            "license_basis": "NASA public-domain credit",
        }
    return {
        "credit": credit,
        "license_status": "copyrighted",
        "reuse_confirmed": False,
        "license_basis": "individual copyright holder named",
    }


def resolve_image_mode(apod: dict | None) -> str:
    """Decide how the photo slot may be rendered: licensed | ai_reconstruction | link_only."""
    apod = apod if _is_dict(apod) else {}
    rights = assess_apod_rights(apod)
    local = _s(apod.get("local_image"))
    mode = _s(apod.get("image_mode"))
    # An original APOD copy may only be displayed when reuse is clearly confirmed.
    if mode == "licensed" and not rights["reuse_confirmed"]:
        mode = ""
    if mode in ("", "licensed"):
        if rights["reuse_confirmed"] and local and not local.endswith("-ai.jpg"):
            return "licensed"
        if apod.get("ai_generated") and local and local.endswith("-ai.jpg"):
            return "ai_reconstruction"
        return "link_only"
    if mode == "ai_reconstruction":
        if local and local.endswith("-ai.jpg"):
            return "ai_reconstruction"
        return "link_only"
    return "link_only"


def reference_credit_line(apod: dict | None) -> str:
    apod = apod if _is_dict(apod) else {}
    credit = _s(apod.get("credit"))
    date_dot = _s(apod.get("date")).replace("-", ".")
    bits = ["NASA APOD"]
    if date_dot:
        bits.append(date_dot)
    if credit:
        bits.append(credit)
    return " · ".join(bits)


# ── fallback (any day with only an APOD) ────────────────────────────────────

def _theme_principles(theme_id: str) -> list[dict]:
    common = [
        {
            "icon": "💡",
            "tag_en": "Light",
            "tag_kr": "빛",
            "title_en": "We read the sky by its light",
            "title_kr": "우리는 빛으로 우주를 읽는다",
            "text_en": "Almost everything we know about space arrives as light. A photo is a record of photons that travelled across space and were caught by a lens or a mirror — like a letter that took years to reach your mailbox.",
            "text_kr": "우주에 대해 아는 거의 모든 것은 빛으로 옵니다. 사진은 먼 우주를 지나와 렌즈나 거울에 잡힌 빛 알갱이의 기록입니다. 몇 년이 걸려 도착한 편지와 같습니다.",
        },
        {
            "icon": "🧭",
            "tag_en": "Distance",
            "tag_kr": "거리",
            "title_en": "Looking far means looking back in time",
            "title_kr": "멀리 본다는 것은 과거를 보는 것",
            "text_en": "Light has a speed limit: about 300,000 km per second. So the farther an object is, the older the picture is — the Sun you see is already 8 minutes old.",
            "text_kr": "빛에는 속도 한계가 있습니다. 초속 약 30만 km입니다. 그래서 먼 곳을 볼수록 오래된 모습을 보게 됩니다. 지금 보는 태양도 8분 전의 태양입니다.",
        },
        {
            "icon": "🧲",
            "tag_en": "Gravity",
            "tag_kr": "중력",
            "title_en": "Gravity writes the rules",
            "title_kr": "중력이 규칙을 쓴다",
            "text_en": "Gravity pulls gas, dust, planets and stars together and keeps them moving in orbits. Where gravity squeezes material tightly enough, new stars and planets are born.",
            "text_kr": "중력은 가스와 먼지, 행성과 별을 서로 끌어당기며 궤도를 돌게 합니다. 중력이 물질을 충분히 꽉 눌러 주는 곳에서는 새로운 별과 행성이 태어납니다.",
        },
    ]
    extra = {
        "solar_system": {
            "icon": "🪐", "tag_en": "Planets", "tag_kr": "행성",
            "title_en": "Worlds made of the same stuff",
            "title_kr": "같은 재료로 만든 세계들",
            "text_en": "Planets form from the same disk of gas and dust around a young star. Their size and distance from the star decide whether they end up rocky, icy or made of gas.",
            "text_kr": "행성은 어린 별 주위의 같은 가스·먼지 원반에서 만들어집니다. 크기와 별에서 떨어진 거리에 따라 암석형, 얼음형, 가스형으로 갈립니다.",
        },
        "stars_galaxies": {
            "icon": "✨", "tag_en": "Stars", "tag_kr": "별",
            "title_en": "Stars are element factories",
            "title_kr": "별은 원소 공장",
            "text_en": "Inside a star, gravity squeezes hydrogen until it fuses into helium and releases energy. When a star dies it scatters the elements that later become planets — and us.",
            "text_kr": "별 안에서 중력은 수소를 눌러 헬륨으로 융합시키고 에너지를 뿜어냅니다. 별이 죽을 때 흩어지는 원소가 훗날 행성과 우리 몸이 됩니다.",
        },
        "black_holes": {
            "icon": "🕳️", "tag_en": "Gravity", "tag_kr": "중력",
            "title_en": "Where gravity wins completely",
            "title_kr": "중력이 완전히 이기는 곳",
            "text_en": "If enough mass is squeezed into a small enough space, gravity becomes so strong that not even light can escape — that is a black hole. Its pull bends the path of everything near it.",
            "text_kr": "충분한 질량이 아주 작은 공간에 눌려 들어가면 빛조차 빠져나오지 못할 만큼 중력이 강해집니다. 이것이 블랙홀이며, 주변 모든 것의 길을 휘게 만듭니다.",
        },
        "rockets_exploration": {
            "icon": "🚀", "tag_en": "Rockets", "tag_kr": "로켓",
            "title_en": "To go up, throw mass down",
            "title_kr": "위로 가려면 아래로 내뱉어라",
            "text_en": "A rocket moves forward by pushing hot gas backward — Newton’s third law in action. That is why rockets carry so much fuel, and why the first few minutes of flight are the hardest.",
            "text_kr": "로켓은 뜨거운 가스를 뒤로 내뿜으며 앞으로 나아갑니다. 뉴턴의 작용-반작용 법칙 그대로입니다. 그래서 로켓에는 연료가 가득 필요하고, 이륙 직후 몇 분이 가장 어렵습니다.",
        },
        "exoplanets_life": {
            "icon": "🔭", "tag_en": "Exoplanets", "tag_kr": "외계행성",
            "title_en": "Finding worlds by their shadow",
            "title_kr": "그림자로 다른 세계를 찾는다",
            "text_en": "Most exoplanets are too faint to see directly. Astronomers watch a star’s light dip slightly when a planet crosses in front of it — and sometimes the spectrum reveals what the planet’s air is made of.",
            "text_kr": "대부분의 외계행성은 직접 보기 어려울 만큼 희미합니다. 행성이 별 앞을 지날 때 별빛이 살짝 어두워지는 것을 관측하고, 스펙트럼으로 그 행성 대기의 성분을 알아내기도 합니다.",
        },
    }
    out = [extra.get(theme_id)] if extra.get(theme_id) else []
    out.extend(common)
    return out


def _derived_quiz(theme: dict) -> list[dict]:
    """Weekend review quiz — three general astronomy checkpoints."""
    return [
        {
            "q_en": "How long does light from the Sun take to reach Earth?",
            "q_kr": "태양의 빛이 지구에 도착하기까지 얼마나 걸릴까요?",
            "options": [
                {"en": "About 8 minutes", "kr": "약 8분"},
                {"en": "About 8 seconds", "kr": "약 8초"},
                {"en": "About 8 hours", "kr": "약 8시간"},
            ],
            "answer": 0,
            "explain_en": "Sunlight crosses about 150 million km at 300,000 km/s — roughly 8 minutes.",
            "explain_kr": "햇빛은 약 1억 5천만 km를 초속 30만 km로 날아와 약 8분이 걸립니다.",
        },
        {
            "q_en": "Why does ice float on liquid water?",
            "q_kr": "얼음은 왜 액체 물 위에 뜰까요?",
            "options": [
                {"en": "Ice is less dense than liquid water", "kr": "얼음이 액체 물보다 밀도가 작기 때문에"},
                {"en": "Ice is colder, so it becomes lighter", "kr": "얼음은 차가워서 가벼워지므로"},
                {"en": "Water pushes ice upward by magnetism", "kr": "물이 자력으로 얼음을 밀어 올리므로"},
            ],
            "answer": 0,
            "explain_en": "Hydrogen bonds hold ice in an open hexagonal structure, so the same mass takes more space and floats.",
            "explain_kr": "수소 결합이 얼음을 열린 육각 구조로 잡아 주어 같은 질량이 더 큰 부피를 차지해 뜹니다.",
        },
        {
            "q_en": "What force keeps planets in orbit around the Sun?",
            "q_kr": "행성이 태양 주위를 도는 것을 붙잡아 주는 힘은 무엇일까요?",
            "options": [
                {"en": "Gravity", "kr": "중력"},
                {"en": "Friction", "kr": "마찰력"},
                {"en": "Magnetism", "kr": "자력"},
            ],
            "answer": 0,
            "explain_en": "The Sun’s gravity continuously pulls the planets inward, bending their straight-line motion into orbits.",
            "explain_kr": "태양의 중력이 행성을 계속 안쪽으로 당겨, 직진하던 운동이 궤도로 휘어집니다.",
        },
    ]


def _default_space_lab(date: str, apod: dict, theme: dict) -> dict:
    explanation = _clean_explanation(apod.get("explanation") or "")
    summary_en = _first_sentences(explanation, 2) or _s(apod.get("title"))
    title = _s(apod.get("title"))
    lower = (title + " " + explanation).lower()
    vocab_words = []
    for term in ("reflection nebula", "molecular cloud", "black hole", "light-year", "exoplanet",
                 "supernova", "nebula", "galaxy", "constellation", "infrared", "ultraviolet",
                 "telescope", "gravity", "orbit", "planet", "star", "dust", "rocket", "spacecraft"):
        if term in lower and term not in vocab_words:
            vocab_words.append(term)
        if len(vocab_words) == 4:
            break
    if len(vocab_words) < 3:
        for term in ("nebula", "star", "light-year", "telescope"):
            if term not in vocab_words:
                vocab_words.append(term)
            if len(vocab_words) == 3:
                break
    vocab = []
    for term in vocab_words[:4]:
        mean_en, mean_kr = GLOSSARY.get(term, ("a key word for reading today’s space photo", "오늘의 우주 사진을 읽는 핵심 단어"))
        vocab.append({
            "word": term,
            "meaning_en": mean_en,
            "meaning_kr": mean_kr,
            "example_en": f"Astronomers used the idea of “{term}” to describe what they saw.",
            "example_kr": f"천문학자들은 본 것을 설명할 때 ‘{term}’이라는 개념을 썼습니다.",
        })

    date_dot = _s(apod.get("date")).replace("-", ".") or date.replace("-", ".")
    credit = _s(apod.get("credit"))
    credit_line = f"NASA APOD · {date_dot}" + (f" · Credit & Copyright: {credit}" if credit else "")
    rights = assess_apod_rights(apod)
    mode = resolve_image_mode(apod)

    return {
        "schema": "ican-heralds/space-lab/v1",
        "date": date,
        "theme": theme,
        "apod": {
            "date": _s(apod.get("date")),
            "title": title,
            "title_kr": title,
            "image_url": _s(apod.get("image_url")) if mode == "licensed" else "",
            "source_image_url": _s(apod.get("source_image_url")) or _s(apod.get("image_url")),
            "local_image": _s(apod.get("local_image")) if mode in ("licensed", "ai_reconstruction") else "",
            "image_mode": mode,
            "ai_generated": mode == "ai_reconstruction",
            "ai_prompt": _s(apod.get("ai_prompt")),
            "ai_provider": _s(apod.get("ai_provider")),
            "ai_model": _s(apod.get("ai_model")),
            "ai_note_en": _s(apod.get("ai_note_en")) or "An AI-generated reference image inspired by today’s space scene — not the original NASA photo.",
            "ai_note_kr": _s(apod.get("ai_note_kr")) or "오늘의 우주 장면을 바탕으로 AI가 새로 그린 참고 이미지입니다. NASA 원본 사진이 아닙니다.",
            "credit": credit,
            "credit_line": credit_line,
            "reference_credit": reference_credit_line({"credit": credit, "date": apod.get("date")}),
            "license_status": rights["license_status"],
            "license_basis": rights["license_basis"],
            "reuse_confirmed": rights["reuse_confirmed"],
            "explanation_en": explanation,
            "explanation_kr": explanation,
            "page_url": _s(apod.get("page_url")) or "https://science.nasa.gov/apod/",
            "source": _s(apod.get("source")) or "NASA Astronomy Picture of the Day",
            "media_type": _s(apod.get("media_type")) or "image",
        },
        "observe": {
            "title_en": "Today’s space scene",
            "title_kr": "오늘의 우주 장면",
            "summary_en": summary_en,
            "summary_kr": summary_en,
            "caption_note_en": "Tap the photo to open the original NASA APOD page.",
            "caption_note_kr": "사진을 누르면 NASA APOD 원문 페이지가 열립니다.",
        },
        "decode": {
            "title_en": "Decode the principle",
            "title_kr": "원리 해독",
            "intro_en": "Light, gravity, distance and temperature run today’s space scene. Read each lens with a simple everyday picture.",
            "intro_kr": "빛·중력·거리·온도가 오늘의 우주 장면을 움직입니다. 각 원리를 일상 속 비유로 풀어 봅니다.",
            "principles": _theme_principles(theme.get("id") or ""),
        },
        "scale": {
            "title_en": "Scale & Link",
            "title_kr": "지구와 크기 연결",
            "intro_en": "Numbers make space feel real. Compare today’s object with Earth and with a trip you know.",
            "intro_kr": "숫자는 우주를 실감 나게 만듭니다. 오늘의 천체를 지구와 우리가 아는 거리와 비교해 보세요.",
            "facts": [
                {"label_en": "Light speed", "label_kr": "빛의 속도", "value": "300,000 km/s",
                 "note_en": "Light could circle Earth about 7.5 times in a single second.",
                 "note_kr": "빛은 1초에 지구를 약 7.5바퀴 돌 수 있습니다."},
                {"label_en": "Earth–Sun distance", "label_kr": "지구–태양 거리", "value": "1 AU",
                 "note_en": "Sunlight needs about 8 minutes and 20 seconds to reach us.",
                 "note_kr": "햇빛이 우리에게 오는 데 약 8분 20초가 걸립니다."},
                {"label_en": "Light-year", "label_kr": "1광년", "value": "≈ 9.46 trillion km",
                 "note_en": "The distance light travels in one year — a ruler for the night sky.",
                 "note_kr": "빛이 1년 동안 가는 거리, 밤하늘을 재는 자입니다."},
            ],
            "vocab": vocab,
        },
        "think": {
            "title_en": "Think & Write",
            "title_kr": "우주 사고 질문",
            "question_en": f"If you could send a small experiment or message to space to study “{title}”, what would you send and what would you hope to learn? Write 1–2 English sentences.",
            "question_kr": f"‘{title}’을 연구하기 위해 우주로 작은 실험이나 메시지를 보낼 수 있다면, 무엇을 보내고 무엇을 알고 싶나요? 영어로 1~2문장으로 써 보세요.",
            "hint_en": "Start with “I would send …” and give a reason with “because …”.",
            "hint_kr": "‘I would send …’로 시작하고 ‘because …’로 이유를 이어 보세요.",
            "min_sentences": 1,
            "max_sentences": 2,
            "min_words": 8,
            "pass_at_least": 2,
            "concepts": [
                {"id": "what", "label_en": "What you would send or ask", "label_kr": "보낼 것 또는 묻고 싶은 것",
                 "keywords": ["send", "ask", "telescope", "experiment", "message", "probe", "camera", "rocket"]},
                {"id": "because", "label_en": "A reason (because / so / to learn)", "label_kr": "이유 (because / so / to learn)",
                 "keywords": ["because", "so", "to learn", "in order to", "so that", "reason"]},
                {"id": "learn", "label_en": "What you hope to learn", "label_kr": "알고 싶은 것",
                 "keywords": ["learn", "discover", "understand", "find out", "know", "study"]},
            ],
            "model_en": f"I would send a small telescope to take a sharper picture of {title} because clearer images could show what it is made of. I would like to learn how this object is connected to the rest of the universe.",
            "model_kr": f"더 선명한 사진을 찍을 수 있는 작은 망원경을 보내겠습니다. 무엇으로 이루어졌는지 알 수 있기 때문입니다. 그리고 이 천체가 우주의 다른 것들과 어떻게 이어져 있는지 알고 싶습니다.",
        },
        "quiz": _derived_quiz(theme) if theme.get("id") == "space_quiz" else [],
    }


# ── normalize / build ────────────────────────────────────────────────────────

def normalize_space_lab(daily: dict | None, data_dir: str | Path = DATA_DIR) -> dict | None:
    """Complete daily['space_lab'], or build one from fetched APOD data if needed."""
    daily = daily if _is_dict(daily) else {}
    date = _s(daily.get("edition_date")) or ""
    raw = daily.get("space_lab")

    if _is_dict(raw) and raw:
        base = json.loads(json.dumps(raw))
    else:
        # try the fetched APOD JSON saved by scripts/space-lab.py
        fetched = None
        for name in (f"space-lab-apod-{date}.json", "space-lab-apod-latest.json"):
            p = Path(data_dir) / name
            if p.exists():
                try:
                    fetched = json.loads(p.read_text(encoding="utf-8"))
                    break
                except Exception:
                    continue
        if not fetched:
            return None
        theme = theme_for_date(date or _s(fetched.get("date")))
        base = _default_space_lab(date or _s(fetched.get("date")), fetched.get("apod") or fetched, theme)

    # theme falls back to the date's rotation when missing / stale
    if not _is_dict(base.get("theme")) or not _s((base.get("theme") or {}).get("id")):
        base["theme"] = theme_for_date(date)
    theme = base["theme"]
    if not _s(theme.get("weekday_en")):
        t = theme_for_date(date)
        theme = {**t, **{k: v for k, v in theme.items() if _s(v)}}
        base["theme"] = theme

    # fill sections with defaults derived from the APOD in the data
    apod = base.get("apod") if _is_dict(base.get("apod")) else {}
    apod_seed = dict(apod)
    apod_seed["explanation"] = apod.get("explanation_en")
    defaults = _default_space_lab(date, apod_seed, theme)
    base = _deep_merge(defaults, base)

    # make sure every section exists and is renderable
    apod = base.get("apod") or {}
    if not _s(apod.get("title_kr")):
        apod["title_kr"] = _s(apod.get("title"))
    if not _s(apod.get("explanation_kr")):
        apod["explanation_kr"] = _s(apod.get("explanation_en"))
    if not _s(apod.get("credit_line")):
        date_dot = _s(apod.get("date")).replace("-", ".")
        credit = _s(apod.get("credit"))
        apod["credit_line"] = f"NASA APOD · {date_dot}" + (f" · Credit & Copyright: {credit}" if credit else "")

    # Re-assess the photo rights on every pass and lock down what may be rendered.
    rights = assess_apod_rights(apod)
    mode = resolve_image_mode(apod)
    apod["license_status"] = rights["license_status"]
    apod["license_basis"] = rights["license_basis"]
    apod["reuse_confirmed"] = rights["reuse_confirmed"]
    apod["image_mode"] = mode
    apod["ai_generated"] = mode == "ai_reconstruction"
    if mode == "licensed":
        apod["image_url"] = _s(apod.get("image_url")) or _s(apod.get("source_image_url"))
    else:
        apod["image_url"] = ""
    if mode == "link_only":
        apod["local_image"] = ""
    if not _s(apod.get("reference_credit")):
        apod["reference_credit"] = reference_credit_line(apod)
    apod.setdefault("ai_note_en", "An AI-generated reference image inspired by today’s space scene — not the original NASA photo.")
    apod.setdefault("ai_note_kr", "오늘의 우주 장면을 바탕으로 AI가 새로 그린 참고 이미지입니다. NASA 원본 사진이 아닙니다.")
    base["apod"] = apod

    for key, defaults_key in (("observe", "observe"), ("decode", "decode"), ("scale", "scale"), ("think", "think")):
        if not _is_dict(base.get(key)):
            base[key] = defaults[defaults_key]
        else:
            base[key] = _deep_merge(defaults[defaults_key], base[key])

    base["date"] = _s(base.get("date")) or date
    base["schema"] = "ican-heralds/space-lab/v1"
    return base


def space_lab_problems(sl: dict | None) -> list[str]:
    problems: list[str] = []
    if not _is_dict(sl) or not sl:
        return ["space_lab missing"]
    apod = sl.get("apod") or {}
    if not _s(apod.get("title")):
        problems.append("apod.title missing")
    if not _s(apod.get("explanation_en")):
        problems.append("apod.explanation missing")
    mode = resolve_image_mode(apod)
    if mode in ("licensed", "ai_reconstruction"):
        if not _s(apod.get("local_image")):
            problems.append("apod image missing")
        if mode == "licensed" and not _s(apod.get("credit")):
            problems.append("licensed image needs a credit name")
    elif not _s(apod.get("page_url")):
        problems.append("apod original link missing")
    if not _s((sl.get("observe") or {}).get("summary_en")):
        problems.append("observe summary missing")
    principles = [p for p in ((sl.get("decode") or {}).get("principles") or []) if _is_dict(p)]
    if len(principles) < 2:
        problems.append("decode needs at least 2 principles")
    facts = [f for f in ((sl.get("scale") or {}).get("facts") or []) if _is_dict(f)]
    if len(facts) < 2:
        problems.append("scale needs at least 2 facts")
    vocab = [v for v in ((sl.get("scale") or {}).get("vocab") or []) if _is_dict(v)]
    if len(vocab) < 2:
        problems.append("scale needs at least 2 vocabulary words")
    think = sl.get("think") or {}
    if not _s(think.get("question_en")):
        problems.append("think question missing")
    if len([c for c in (think.get("concepts") or []) if _is_dict(c)]) < 2:
        problems.append("think needs at least 2 concepts")
    if not _s(think.get("model_en")):
        problems.append("think model answer missing")
    return problems


# ── rendering ────────────────────────────────────────────────────────────────

def _render_principles(principles: list[dict]) -> str:
    out = []
    for p in principles:
        out.append(f'''
                    <div class="space-principle">
                        <span class="space-principle-icon" aria-hidden="true">{_esc(p.get("icon") or "✦")}</span>
                        <div class="space-principle-body">
                            <span class="space-principle-tag">{spans(p.get("tag_en"), p.get("tag_kr"))}</span>
                            <h4 class="space-principle-title">{spans(p.get("title_en"), p.get("title_kr"))}</h4>
                            <p class="space-principle-text">{spans(p.get("text_en"), p.get("text_kr"))}</p>
                        </div>
                    </div>''')
    return "".join(out)


def _render_facts(facts: list[dict]) -> str:
    out = []
    for f in facts:
        out.append(f'''
                        <div class="space-fact">
                            <span class="space-fact-label">{spans(f.get("label_en"), f.get("label_kr"))}</span>
                            <span class="space-fact-value">{_esc(f.get("value"))}</span>
                            <span class="space-fact-note">{spans(f.get("note_en"), f.get("note_kr"))}</span>
                        </div>''')
    return "".join(out)


def _render_vocab(vocab: list[dict]) -> str:
    out = []
    for v in vocab:
        out.append(f'''
                        <div class="space-vocab-item">
                            <div class="space-vocab-top">
                                <span class="space-vocab-word">{_esc(v.get("word"))}</span>
                                <span class="space-vocab-meaning">{spans(v.get("meaning_en"), v.get("meaning_kr"))}</span>
                            </div>
                            <p class="space-vocab-example">{spans(v.get("example_en"), v.get("example_kr"))}</p>
                        </div>''')
    return "".join(out)


def _render_quiz(quiz: list[dict]) -> str:
    if not quiz:
        return ""
    items = []
    for i, q in enumerate(quiz):
        opts = "".join(
            f'<li class="space-quiz-opt" data-correct="{1 if j == q.get("answer") else 0}">'
            f'<span class="space-quiz-key">{chr(65 + j)}</span> {spans(o.get("en"), o.get("kr"))}</li>'
            for j, o in enumerate(q.get("options") or []) if _is_dict(o)
        )
        items.append(f'''
                    <div class="space-quiz-item" data-quiz="{i}">
                        <p class="space-quiz-q"><span class="space-quiz-num">Q{i + 1}</span> {spans(q.get("q_en"), q.get("q_kr"))}</p>
                        <ul class="space-quiz-opts">{opts}</ul>
                        <p class="space-quiz-explain" hidden>{spans(q.get("explain_en"), q.get("explain_kr"))}</p>
                    </div>''')
    return f'''
                <div class="space-quiz" id="spaceQuiz">
                    <div class="space-quiz-head">
                        <span class="space-quiz-kicker">WEEKEND REVIEW</span>
                        <h4 class="space-quiz-title">{spans("Space quiz review — check what stuck", "주말 우주 퀴즈 복습 — 기억에 남은 것 확인")}</h4>
                    </div>
                    {"".join(items)}
                </div>'''


def _render_space_photo(apod: dict, page_url: str) -> str:
    """Photo slot honouring the APOD image rights.

    licensed          → NASA public-domain original shown with its credit line
    ai_reconstruction → a brand-new AI-generated image (text-to-image) shown with
                        an “AI reconstruction” note, the original credit and a
                        link to view the NASA original
    link_only         → no <img> at all, only the “View original NASA photo” link
    """
    mode = resolve_image_mode(apod)
    title = _s(apod.get("title")) or "NASA APOD"
    credit = _s(apod.get("credit"))
    ref_en = "Reference: " + reference_credit_line(apod)
    ref_kr = "참고: " + reference_credit_line(apod)
    orig_link = (
        f'<a class="space-orig-link" href="{_attr(page_url)}" target="_blank" rel="noopener noreferrer">'
        f'↗ <span class="en-content">View original NASA photo</span>'
        f'<span class="kr-content">NASA 원본 사진 보기</span></a>'
    )

    if mode == "ai_reconstruction":
        local = _s(apod.get("local_image"))
        note_en = _s(apod.get("ai_note_en")) or "An AI-generated reference image inspired by today’s space scene — not the original NASA photo."
        note_kr = _s(apod.get("ai_note_kr")) or "오늘의 우주 장면을 바탕으로 AI가 새로 그린 참고 이미지입니다. NASA 원본 사진이 아닙니다."
        return f'''\n                    <div class="space-photo-wrap">
                        <a class="space-photo" href="{_attr(page_url)}" target="_blank" rel="noopener noreferrer" aria-label="{_attr(title)} — NASA APOD original page">
                            <img class="space-photo-img" src="{_attr(local)}" alt="AI-reconstructed reference image — {_attr(title)}" loading="lazy">
                            <span class="space-photo-badge"><span class="en-content">AI reconstruction</span><span class="kr-content">AI 재구성 이미지</span></span>
                            <span class="space-photo-zoom" aria-hidden="true">↗</span>
                        </a>
                        <p class="space-photo-note">
                            <span class="en-content">{_esc(note_en)}</span>
                            <span class="kr-content">{_esc(note_kr)}</span>
                        </p>
                        <div class="space-photo-meta">
                            <span class="space-photo-ref"><span class="en-content">{_esc(ref_en)}</span><span class="kr-content">{_esc(ref_kr)}</span></span>
                            {orig_link}
                        </div>
                    </div>'''

    if mode == "licensed":
        local = _s(apod.get("local_image"))
        credit_line = _s(apod.get("credit_line"))
        return f'''\n                    <div class="space-photo-wrap">
                        <a class="space-photo" href="{_attr(page_url)}" target="_blank" rel="noopener noreferrer" aria-label="{_attr(title)} — NASA APOD">
                            <img class="space-photo-img" src="{_attr(local)}" alt="{_attr(title)} — NASA Astronomy Picture of the Day" loading="lazy">
                            <span class="space-photo-badge">NASA APOD</span>
                            <span class="space-photo-zoom" aria-hidden="true">↗</span>
                            <span class="space-photo-credit">{_esc(credit_line)}</span>
                        </a>
                        <div class="space-photo-meta">
                            <span class="space-photo-ref"><span class="en-content">{_esc(ref_en)}</span><span class="kr-content">{_esc(ref_kr)}</span></span>
                            {orig_link}
                        </div>
                    </div>'''

    # link_only — never render the original photo or a thumbnail
    sub_en = "Opens the NASA APOD page in a new tab" + (f" · Photo: {credit}" if credit else "")
    sub_kr = "NASA APOD 원문 페이지가 새 탭에서 열립니다" + (f" · 촬영: {credit}" if credit else "")
    return f'''\n                    <div class="space-photo-wrap">
                        <a class="space-photo space-photo-linkonly" href="{_attr(page_url)}" target="_blank" rel="noopener noreferrer" aria-label="{_attr(title)} — view original NASA photo">
                            <span class="space-photo-linkonly-icon" aria-hidden="true">🛰️</span>
                            <span class="space-photo-linkonly-title"><span class="en-content">View original NASA photo</span><span class="kr-content">NASA 원본 사진 보기</span></span>
                            <span class="space-photo-linkonly-sub"><span class="en-content">{_esc(sub_en)}</span><span class="kr-content">{_esc(sub_kr)}</span></span>
                            <span class="space-photo-zoom" aria-hidden="true">↗</span>
                        </a>
                    </div>'''


def render_space_lab_section(sl: dict | None) -> str:
    if not _is_dict(sl) or not sl:
        return ""
    sl = normalize_space_lab({"edition_date": _s(sl.get("date")), "space_lab": sl}) or sl
    theme = sl.get("theme") or {}
    apod = sl.get("apod") or {}
    obs = sl.get("observe") or {}
    dec = sl.get("decode") or {}
    sc = sl.get("scale") or {}
    think = sl.get("think") or {}

    page_url = _s(apod.get("page_url")) or "https://science.nasa.gov/apod/"
    photo_html = _render_space_photo(apod, page_url)
    checks = "".join(
        f'<li class="space-out-check" data-concept="{_attr(c.get("id")) or i}" data-index="{i}">'
        f'<span class="space-check-mark" aria-hidden="true">○</span>'
        f'<span class="space-check-label">{spans(c.get("label_en"), c.get("label_kr"))}</span></li>'
        for i, c in enumerate(think.get("concepts") or [])
    )
    model_box = ""
    if _s(think.get("model_en")) or _s(think.get("model_kr")):
        model_box = f'''
                    <div class="space-out-model" id="spaceOutModel" hidden>
                        <span class="space-model-tag">MODEL ANSWER</span>
                        <p class="space-model-en">{_esc(think.get("model_en"))}</p>
                        <p class="space-model-kr">{_esc(think.get("model_kr"))}</p>
                    </div>'''

    return f'''
        <section class="space-sec" id="space-lab" data-date="{_attr(sl.get("date"))}" data-theme="{_attr(theme.get("id"))}">
            <div class="space-head">
                <div class="space-head-main">
                    <span class="space-kicker">🪐 SPACE LAB · 4-STEP SPACE LAYER</span>
                    <h2 class="space-title">{spans("Space Lab · Space Knowledge Side Corner", "Space Lab · 우주 지식 사이드 코너")}</h2>
                    <p class="space-lede">{spans("A daily NASA photo becomes a four-step space lesson: observe, decode the principle, connect the scale to Earth, then write your own cosmic question.", "매일의 NASA 천체 사진을 네 단계 우주 교재로: 관찰하고 → 원리를 해독하고 → 지구와 크기를 연결한 뒤 → 나만의 우주 사고 질문에 답합니다.")}</p>
                </div>
                <span class="space-theme-badge">
                    <span class="space-theme-icon" aria-hidden="true">{_esc(theme.get("icon") or "🪐")}</span>
                    <span class="space-theme-text">
                        <b>{spans(theme.get("weekday_en"), theme.get("weekday_kr"))}</b>
                        <span>{spans(theme.get("en"), theme.get("kr"))}</span>
                    </span>
                </span>
            </div>

            <div class="space-grid">
                <article class="space-card space-card-observe">
                    <div class="space-step-head">
                        <span class="space-step-num">01</span>
                        <div class="space-step-titles">
                            <span class="space-step-name">OBSERVE</span>
                            <h3 class="space-step-title">{spans(obs.get("title_en") or "Today’s space scene", obs.get("title_kr") or "오늘의 우주 장면")}</h3>
                        </div>
                    </div>
                    {photo_html}
                    <h4 class="space-apod-title">{spans(apod.get("title"), apod.get("title_kr"))}</h4>
                    <p class="space-observe-summary">{spans(obs.get("summary_en"), obs.get("summary_kr"))}</p>
                    <details class="space-explain-details">
                        <summary>{spans("NASA’s original explanation", "NASA 원문 설명 보기")}</summary>
                        <p class="space-explain-en">{_esc(apod.get("explanation_en"))}</p>
                        <p class="space-explain-kr">{_esc(apod.get("explanation_kr"))}</p>
                        <a class="space-source-link" href="{_attr(page_url)}" target="_blank" rel="noopener noreferrer">↗ <span class="en-content">Open the NASA APOD page</span><span class="kr-content">NASA APOD 원문 페이지 열기</span></a>
                    </details>
                </article>

                <article class="space-card space-card-decode">
                    <div class="space-step-head">
                        <span class="space-step-num">02</span>
                        <div class="space-step-titles">
                            <span class="space-step-name">DECODE</span>
                            <h3 class="space-step-title">{spans(dec.get("title_en") or "Decode the principle", dec.get("title_kr") or "원리 해독")}</h3>
                        </div>
                    </div>
                    <p class="space-card-intro">{spans(dec.get("intro_en"), dec.get("intro_kr"))}</p>
                    <div class="space-principles">{_render_principles([p for p in (dec.get("principles") or []) if _is_dict(p)])}</div>
                </article>

                <article class="space-card space-card-scale">
                    <div class="space-step-head">
                        <span class="space-step-num">03</span>
                        <div class="space-step-titles">
                            <span class="space-step-name">SCALE &amp; LINK</span>
                            <h3 class="space-step-title">{spans(sc.get("title_en") or "Scale & Link", sc.get("title_kr") or "지구와 크기 연결")}</h3>
                        </div>
                    </div>
                    <p class="space-card-intro">{spans(sc.get("intro_en"), sc.get("intro_kr"))}</p>
                    <div class="space-facts">{_render_facts([f for f in (sc.get("facts") or []) if _is_dict(f)])}</div>
                    <div class="space-vocab">
                        <span class="space-vocab-head">{spans("Space English vocabulary", "우주 영어 단어")}</span>
                        {_render_vocab([v for v in (sc.get("vocab") or []) if _is_dict(v)])}
                    </div>
                </article>

                <article class="space-card space-card-think">
                    <div class="space-step-head">
                        <span class="space-step-num">04</span>
                        <div class="space-step-titles">
                            <span class="space-step-name">THINK &amp; WRITE</span>
                            <h3 class="space-step-title">{spans(think.get("title_en") or "Think & Write", think.get("title_kr") or "우주 사고 질문")}</h3>
                        </div>
                    </div>
                    <p class="space-think-q">{spans(think.get("question_en"), think.get("question_kr"))}</p>
                    <p class="space-think-hint">💡 {spans(think.get("hint_en"), think.get("hint_kr"))}</p>
                    <div class="space-out-concepts">
                        <span class="space-out-concepts-label">{spans("Key ideas to include (at least " + str(think.get("pass_at_least", 2)) + ")", "넣어야 할 핵심 아이디어 (" + str(think.get("pass_at_least", 2)) + "개 이상)")}</span>
                        <ul class="space-out-checks" id="spaceOutChecks">{checks}</ul>
                    </div>
                    <textarea class="space-out-input" id="spaceOutInput" rows="3" spellcheck="false"
                        placeholder="{_attr(_s(think.get("question_en"))[:180])}"></textarea>
                    <div class="space-out-meta">
                        <span id="spaceOutCount">0 words · 0 sentences</span>
                        <span class="space-out-goal">{spans("Goal: " + str(think.get("min_sentences", 1)) + "–" + str(think.get("max_sentences", 2)) + " sentences", "목표: " + str(think.get("min_sentences", 1)) + "~" + str(think.get("max_sentences", 2)) + "문장")}</span>
                    </div>
                    <div class="space-out-actions">
                        <button type="button" class="lb-btn lb-btn-primary" id="spaceOutCheckBtn">{spans("Check my answer", "답안 체크")}</button>
                        <button type="button" class="lb-btn lb-btn-quiet" id="spaceOutModelBtn">{spans("See the model answer", "모범 답안 보기")}</button>
                    </div>
                    <p class="space-out-feedback" id="spaceOutFb" hidden></p>
                    {model_box}
                </article>
            </div>
            {_render_quiz([q for q in (sl.get("quiz") or []) if _is_dict(q)])}
        </section>'''


def space_lab_data_script(sl: dict | None) -> str:
    if not _is_dict(sl) or not sl:
        return ""
    payload = json.dumps({"date": sl.get("date"), "theme": sl.get("theme"), "think": sl.get("think") or {}},
                         ensure_ascii=False, separators=(",", ":"))
    payload = payload.replace("</", "<\\/")
    return f'<script type="application/json" id="ican-space-lab-data">{payload}</script>'
