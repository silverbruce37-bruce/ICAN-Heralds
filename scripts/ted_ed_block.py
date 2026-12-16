#!/usr/bin/env python3
"""ICAN Heralds — TED-Ed Daily · Layered Learning workbook block.

Turns the day's TED-Ed Daily newsletter (``data/ted-ed-daily-<date>.json``,
made by ``scripts/parse-ted-ed-email.py``) into the ``ted_ed_daily_lesson``
field of the daily edition and renders it as one interactive section:

    Layer 1 · Core Mechanism      — think first, then open a step-by-step solution
    Layer 2 · Concept Cross-Link  — other subjects + today's paper word/story
    Layer 3 · Dig Deeper          — the mail's 3 related TED-Ed talks + questions
    Layer 4 · Layered Output      — write 2-3 English sentences, live concept check,
                                    then compare with the model answer

Safety net
----------
``build_lesson()`` merges, in order: generic defaults → curated lesson overlay
(``data/ted-ed-lesson-<date>.json``) → optional LLM output.  Every missing field
is filled, so a day with only the parsed mail still gets a complete, renderable
lesson.  ``scripts/ted-ed-layered.py`` is the CLI around this module.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

DATA_DIR = Path("data")


# ── small helpers ────────────────────────────────────────────────────────────

def _s(value) -> str:
    return str(value or "").strip()


def _esc(value) -> str:
    return html.escape(_s(value), quote=False)


def _attr(value) -> str:
    return html.escape(_s(value), quote=True)


def spans(en, kr) -> str:
    """Bilingual pair in the site's language-toggle convention."""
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
    """Overlay non-empty values from `overlay` onto `base` (dicts merged, lists replaced)."""
    if not _is_dict(overlay):
        return base
    out = dict(base) if _is_dict(base) else {}
    for key, val in overlay.items():
        if key.startswith("_"):
            continue
        if val is None:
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


# ── loading raw inputs ───────────────────────────────────────────────────────

def load_mail(date: str = "", data_dir: str | Path = DATA_DIR) -> dict | None:
    """Today's parsed TED-Ed mail, falling back to ted-ed-daily-latest.json."""
    d = Path(data_dir)
    if date:
        p = d / f"ted-ed-daily-{date}.json"
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                pass
    latest = d / "ted-ed-daily-latest.json"
    if latest.exists():
        try:
            return json.loads(latest.read_text(encoding="utf-8"))
        except Exception:
            return None
    return None


def load_curated(date: str = "", data_dir: str | Path = DATA_DIR) -> dict:
    d = Path(data_dir)
    for name in (f"ted-ed-lesson-{date}.json", "ted-ed-lesson-latest.json"):
        if not date and name.startswith("ted-ed-lesson-2"):
            continue
        p = d / name
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8")) or {}
            except Exception:
                continue
    return {}


def load_llm(date: str = "", data_dir: str | Path = DATA_DIR) -> dict:
    if not date:
        return {}
    p = Path(data_dir) / f"ted-ed-lesson-llm-{date}.json"
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8")) or {}
        except Exception:
            return {}
    return {}


# ── defaults (so any day's mail still renders) ───────────────────────────────

def _default_lesson(mail: dict) -> dict:
    questions = mail.get("core_questions") or []
    if not isinstance(questions, list):
        questions = []
    questions = [_s(q) for q in questions if _s(q)]

    mechanisms = []
    for q in questions:
        mechanisms.append({
            "steps": [
                {
                    "step": "01",
                    "title_en": "Think first",
                    "title_kr": "먼저 생각하기",
                    "text_en": "Before you open the solution, write or say your own guess: what could answer this question?",
                    "text_kr": "풀이를 열기 전에 스스로 답을 예상해 보세요. 이 질문에 답할 만한 원리는 무엇일까요?",
                },
                {
                    "step": "02",
                    "title_en": "Spot it in the talk",
                    "title_kr": "강연 속에서 찾기",
                    "text_en": "Watch the TED-Ed talk with this question in mind and listen for its cause-and-effect chain.",
                    "text_kr": "이 질문을 떠올리며 TED-Ed 강연을 보고, 원인과 결과가 이어지는 설명을 찾아보세요.",
                },
                {
                    "step": "03",
                    "title_en": "Say it in your own words",
                    "title_kr": "내 말로 정리하기",
                    "text_en": "Turn what you heard into one clear sentence, then write it next to the answer.",
                    "text_kr": "들은 내용을 한 문장으로 정리해 답 옆에 적어 보세요.",
                },
            ],
            "answer_en": "The TED-Ed talk answers this question with one clear mechanism. After watching, write your own one-line answer and compare it with the talk.",
            "answer_kr": "TED-Ed 강연이 이 질문에 명쾌한 원리 하나로 답합니다. 강연을 본 뒤 한 줄 답을 직접 적어 강연의 설명과 비교해 보세요.",
        })

    title = _s(mail.get("title"))
    topic_words = [w for w in re.findall(r"[A-Za-z]{4,}", title)][:2]
    concepts = []
    if topic_words:
        concepts.append({
            "id": "topic",
            "label_en": "Topic word: " + topic_words[0],
            "label_kr": "주제어: " + topic_words[0],
            "keywords": topic_words,
        })
    concepts.append({
        "id": "cause",
        "label_en": "Cause and effect (because / so / makes)",
        "label_kr": "원인과 결과 (because / so / makes)",
        "keywords": ["because", "so", "makes", "causes", "due to", "therefore"],
    })
    concepts.append({
        "id": "example",
        "label_en": "Real-life link (for example / like / everyday)",
        "label_kr": "실생활 연결 (for example / like / everyday)",
        "keywords": ["for example", "like", "everyday", "real life", "such as", "in daily life"],
    })

    dig_items = []
    for item in mail.get("dig_deeper") or []:
        dig_items.append({
            "title": _s(item.get("title")),
            "url": _s(item.get("url")),
            "youtube_id": _s(item.get("youtube_id")),
            "thumbnail": _s(item.get("thumbnail")),
            "question_en": "What does this talk add to today’s question?",
            "question_kr": "이 영상은 오늘의 질문에 무엇을 더해 줄까요?",
        })

    return {
        "date": _s(mail.get("date")),
        "source": _s(mail.get("source")) or "TED-Ed Daily <education@ted.com>",
        "message_id": _s(mail.get("message_id")),
        "title": title,
        "title_kr": title,
        "speaker": _s(mail.get("speaker")),
        "summary_en": _s(mail.get("summary")),
        "summary_kr": _s(mail.get("summary")),
        "youtube_url": _s(mail.get("youtube_url")),
        "youtube_id": _s(mail.get("youtube_id")),
        "thumbnail": _s(mail.get("thumbnail")),
        "core_questions": [{"q_en": q, "q_kr": q} for q in questions],
        "layer1": {
            "title_en": "Core Mechanism — open each answer step by step",
            "title_kr": "핵심 원리 풀이 — 단계별로 답 열기",
            "intro_en": "For each question the mail asks, think first. Then press “Open the solution” to reveal the science one step at a time.",
            "intro_kr": "메일이 던진 질문마다 먼저 스스로 생각해 보세요. 그다음 ‘풀이 열기’를 눌러 과학 원리를 단계별로 확인합니다.",
            "mechanisms": mechanisms,
        },
        "layer2": {
            "title_en": "Concept Cross-Link — one principle, many worlds",
            "title_kr": "개념 확장 레이어 — 원리 하나, 여러 세상",
            "intro_en": "Link today’s principle to other subjects, to everyday life, and to today’s newspaper word and story.",
            "intro_kr": "오늘의 원리를 다른 교과, 일상, 그리고 오늘 신문의 단어와 기사까지 연결해 배경지식을 한 겹 넓혀 보세요.",
            "crosslinks": [
                {
                    "tag_en": "Science",
                    "tag_kr": "과학",
                    "title_en": "The science underneath",
                    "title_kr": "밑에 흐르는 과학 원리",
                    "text_en": "Look for the one rule behind today’s video and find the same rule in a phenomenon you see every day.",
                    "text_kr": "오늘 영상 뒤에 흐르는 규칙 하나를 찾아, 매일 보는 현상 속에서 같은 규칙을 찾아보세요.",
                },
                {
                    "tag_en": "Math & Scale",
                    "tag_kr": "수학·규모",
                    "title_en": "Numbers and scale",
                    "title_kr": "숫자와 규모로 보기",
                    "text_en": "Ask how big, how fast or how far: putting a number on the idea makes it easier to picture.",
                    "text_kr": "얼마나 크고, 빠르고, 먼지 물어보세요. 숫자로 바꾸면 생각이 더 또렷해집니다.",
                },
                {
                    "tag_en": "Real life",
                    "tag_kr": "실생활",
                    "title_en": "From the video to my day",
                    "title_kr": "영상에서 내 하루로",
                    "text_en": "Where could you meet or use today’s idea in your own day — at home, in school or on the way?",
                    "text_kr": "오늘의 개념을 집에서, 학교에서, 길에서 어디서 만나거나 쓸 수 있을까요?",
                },
            ],
        },
        "layer3": {
            "title_en": "Dig Deeper — three related TED-Ed talks",
            "title_kr": "Dig Deeper 탐구 — 이어지는 TED-Ed 3편",
            "intro_en": "The mail’s Dig Deeper picks widen today’s question. Watch one and carry its one-line question with you.",
            "intro_kr": "메일의 Dig Deeper 세 편은 오늘의 질문을 더 넓혀 줍니다. 한 편을 골라 아래 탐구 질문 하나를 함께 생각해 보세요.",
            "items": dig_items,
        },
        "layer4": {
            "title_en": "Layered Output Practice — write it yourself",
            "title_kr": "나만의 레이어드 출력 — 직접 써 보기",
            "intro_en": "Connect Layers 1–3 in your own English. Write two or three sentences, check your key concepts, then compare with the model answer.",
            "intro_kr": "Layer 1~3에서 배운 개념을 엮어 영어로 직접 써 보세요. 2~3문장을 쓰고 핵심 개념이 들어갔는지 바로 확인한 뒤 모범 답안과 비교합니다.",
            "prompt_en": "In 2–3 English sentences, explain today’s TED-Ed idea in your own words and give one example.",
            "prompt_kr": "영어 문장 2~3개로 오늘의 TED-Ed 개념을 자기 말로 설명하고, 예를 하나 들어 보세요.",
            "min_sentences": 2,
            "max_sentences": 3,
            "min_words": 12,
            "pass_at_least": 2,
            "concepts": concepts,
            "model_en": f"Today’s TED-Ed talk, “{title}”, explains one key idea. I learned that a small cause can lead to a pattern we can see, because each part follows the same rule. For example, we can find the same idea at work in everyday life.",
            "model_kr": f"오늘의 TED-Ed 강연 ‘{title}’은 핵심 아이디어 하나를 설명합니다. 작은 원인이 같은 규칙을 따르면서 우리 눈에 보이는 무늬를 만든다는 점을 배웠습니다. 예를 들어 일상 속에서도 같은 원리를 찾아볼 수 있습니다.",
        },
    }


# ── merging mail + curated + LLM into the final lesson ───────────────────────

def _apply_overlay(lesson: dict, overlay: dict) -> dict:
    """Apply a curated/LLM content overlay shaped like the lesson fields."""
    if not _is_dict(overlay):
        return lesson
    out = dict(lesson)

    for key in ("title_kr", "summary_kr"):
        if _s(overlay.get(key)):
            out[key] = _s(overlay.get(key))

    # questions: overlay may carry question_kr[] parallel to mail core questions
    q_kr = overlay.get("question_kr")
    if _is_list(q_kr):
        questions = []
        for i, q in enumerate(out.get("core_questions") or []):
            kr = _s(q_kr[i]) if i < len(q_kr) else ""
            questions.append({"q_en": q.get("q_en", ""), "q_kr": kr or q.get("q_kr") or q.get("q_en", "")})
        if questions:
            out["core_questions"] = questions

    # layer 1 mechanisms
    ov1 = overlay.get("layer1") if _is_dict(overlay.get("layer1")) else {}
    l1 = dict(out.get("layer1") or {})
    for key in ("title_en", "title_kr", "intro_en", "intro_kr"):
        if _s(ov1.get(key)):
            l1[key] = _s(ov1.get(key))
    ov_mechs = ov1.get("mechanisms") if _is_list(ov1.get("mechanisms")) else None
    base_mechs = l1.get("mechanisms") or []
    if ov_mechs:
        merged = []
        for i in range(max(len(base_mechs), len(ov_mechs))):
            base = base_mechs[i] if i < len(base_mechs) else {}
            ov = ov_mechs[i] if i < len(ov_mechs) and _is_dict(ov_mechs[i]) else {}
            steps = ov.get("steps") if _is_list(ov.get("steps")) and ov.get("steps") else base.get("steps") or []
            merged.append({
                "steps": steps,
                "answer_en": _s(ov.get("answer_en")) or _s(base.get("answer_en")),
                "answer_kr": _s(ov.get("answer_kr")) or _s(base.get("answer_kr")),
            })
        l1["mechanisms"] = merged
    out["layer1"] = l1

    # layer 2
    ov2 = overlay.get("layer2") if _is_dict(overlay.get("layer2")) else {}
    l2 = dict(out.get("layer2") or {})
    for key in ("title_en", "title_kr", "intro_en", "intro_kr"):
        if _s(ov2.get(key)):
            l2[key] = _s(ov2.get(key))
    if _is_list(ov2.get("crosslinks")) and ov2.get("crosslinks"):
        l2["crosslinks"] = ov2["crosslinks"]
    if _is_dict(ov2.get("paper_link")):
        l2["paper_link"] = ov2["paper_link"]
    out["layer2"] = l2

    # layer 3
    ov3 = overlay.get("layer3") if _is_dict(overlay.get("layer3")) else {}
    l3 = dict(out.get("layer3") or {})
    for key in ("title_en", "title_kr", "intro_en", "intro_kr"):
        if _s(ov3.get(key)):
            l3[key] = _s(ov3.get(key))
    if _is_list(ov3.get("items")) and ov3.get("items"):
        # overlay items may carry only questions (matched by order / youtube_id)
        base_items = list(l3.get("items") or [])
        ov_items = ov3["items"]
        merged_items = []
        for i in range(max(len(base_items), len(ov_items))):
            b = dict(base_items[i]) if i < len(base_items) and _is_dict(base_items[i]) else {}
            o = ov_items[i] if i < len(ov_items) and _is_dict(ov_items[i]) else {}
            for key in ("title", "url", "youtube_id", "thumbnail"):
                if _s(o.get(key)):
                    b[key] = _s(o.get(key))
            for key in ("question_en", "question_kr"):
                if _s(o.get(key)):
                    b[key] = _s(o.get(key))
            merged_items.append(b)
        l3["items"] = merged_items
    out["layer3"] = l3

    # layer 4
    ov4 = overlay.get("layer4") if _is_dict(overlay.get("layer4")) else {}
    l4 = dict(out.get("layer4") or {})
    for key in ("title_en", "title_kr", "intro_en", "intro_kr", "prompt_en", "prompt_kr",
                "model_en", "model_kr"):
        if _s(ov4.get(key)):
            l4[key] = _s(ov4.get(key))
    for key in ("min_sentences", "max_sentences", "min_words", "pass_at_least"):
        try:
            if ov4.get(key) is not None:
                l4[key] = int(ov4[key])
        except Exception:
            pass
    if _is_list(ov4.get("concepts")) and ov4.get("concepts"):
        l4["concepts"] = ov4["concepts"]
    out["layer4"] = l4
    return out


def _paper_context(daily: dict | None) -> dict:
    daily = daily if _is_dict(daily) else {}
    word = daily.get("word_of_day") if _is_dict(daily.get("word_of_day")) else {}
    cover = daily.get("cover_story") if _is_dict(daily.get("cover_story")) else {}
    return {
        "word": _s(word.get("word")) or "today’s word",
        "word_def_en": _s(word.get("definition_en")) or "a key word from today’s paper.",
        "word_def_kr": _s(word.get("definition_kr")) or "오늘 신문의 핵심 단어입니다.",
        "cover_en": _s(cover.get("headline_en")) or "today’s top story.",
        "cover_kr": _s(cover.get("headline_kr")) or "오늘의 커버 스토리.",
    }


def _fill_placeholders(template: str, ctx: dict) -> str:
    text = _s(template)
    for key, val in ctx.items():
        text = text.replace("{" + key + "}", val)
    return text


def _finalize(lesson: dict, daily: dict | None) -> dict:
    """Guarantee every rendered field exists; align mechanisms to core questions."""
    out = dict(lesson)
    questions = []
    for i, q in enumerate(out.get("core_questions") or []):
        if _is_dict(q):
            q_en = _s(q.get("q_en")) or _s(q.get("question_en"))
            q_kr = _s(q.get("q_kr")) or _s(q.get("question_kr")) or q_en
        else:
            q_en = _s(q)
            q_kr = q_en
        if q_en:
            questions.append({"q_en": q_en, "q_kr": q_kr})
    out["core_questions"] = questions

    # Layer 1 — one mechanism per core question
    l1 = dict(out.get("layer1") or {})
    mechs = list(l1.get("mechanisms") or [])
    aligned = []
    for i, q in enumerate(questions):
        m = dict(mechs[i]) if i < len(mechs) and _is_dict(mechs[i]) else {}
        steps = [s for s in (m.get("steps") or []) if _is_dict(s)]
        if not steps:
            steps = [{
                "step": "01",
                "title_en": "Think first",
                "title_kr": "먼저 생각하기",
                "text_en": "Write or say your own guess before you open the answer.",
                "text_kr": "답을 열기 전에 스스로 예상해 보세요.",
            }]
        aligned.append({
            "index": i,
            "q_en": q["q_en"],
            "q_kr": q["q_kr"],
            "steps": [
                {
                    "step": _s(s.get("step")) or f"{j + 1:02d}",
                    "title_en": _s(s.get("title_en")) or _s(s.get("title")) or "",
                    "title_kr": _s(s.get("title_kr")) or _s(s.get("title_en")) or "",
                    "text_en": _s(s.get("text_en")) or _s(s.get("text")) or "",
                    "text_kr": _s(s.get("text_kr")) or _s(s.get("text_en")) or "",
                }
                for j, s in enumerate(steps)
            ],
            "answer_en": _s(m.get("answer_en")) or "Write your answer after watching the talk.",
            "answer_kr": _s(m.get("answer_kr")) or _s(m.get("answer_en")) or "강연을 본 뒤 답을 적어 보세요.",
        })
    l1["mechanisms"] = aligned
    out["layer1"] = l1

    # Layer 2 — cross-links + paper link (fill placeholders with today's edition)
    l2 = dict(out.get("layer2") or {})
    ctx = _paper_context(daily)
    paper = l2.get("paper_link") if _is_dict(l2.get("paper_link")) else {}
    paper = {
        "tag_en": _s(paper.get("tag_en")) or "Today’s Paper",
        "tag_kr": _s(paper.get("tag_kr")) or "오늘의 신문과 연결",
        "title_en": _fill_placeholders(paper.get("title_en") or "Today’s word: {word}", ctx),
        "title_kr": _fill_placeholders(paper.get("title_kr") or "오늘의 단어: {word}", ctx),
        "text_en": _fill_placeholders(
            paper.get("text_en") or "Today’s paper word is “{word}” — {word_def_en} Connect it with today’s cover story: {cover_en}", ctx),
        "text_kr": _fill_placeholders(
            paper.get("text_kr") or "오늘의 신문 단어는 ‘{word}’ — {word_def_kr} 오늘의 커버 스토리와 연결해 보세요: {cover_kr}", ctx),
        "word": ctx["word"],
        "word_def_en": ctx["word_def_en"],
        "word_def_kr": ctx["word_def_kr"],
        "cover_en": ctx["cover_en"],
        "cover_kr": ctx["cover_kr"],
        "links": paper.get("links") if _is_list(paper.get("links")) and paper.get("links") else [
            {"href": "#word-alg", "en": "Go to Word of the Day", "kr": "오늘의 단어로 이동"},
            {"href": "#coverStory", "en": "Read today’s cover story", "kr": "오늘의 커버 스토리 보기"},
        ],
    }
    l2["paper_link"] = paper
    out["layer2"] = l2

    # Layer 3 — one item per Dig Deeper video (must carry url + question)
    l3 = dict(out.get("layer3") or {})
    items = []
    for i, it in enumerate([x for x in (l3.get("items") or []) if _is_dict(x)]):
        items.append({
            "index": i,
            "title": _s(it.get("title")),
            "url": _s(it.get("url")),
            "youtube_id": _s(it.get("youtube_id")),
            "thumbnail": _s(it.get("thumbnail")),
            "question_en": _s(it.get("question_en")) or "What does this talk add to today’s question?",
            "question_kr": _s(it.get("question_kr")) or "이 영상은 오늘의 질문에 무엇을 더해 줄까요?",
        })
    l3["items"] = items
    out["layer3"] = l3

    # Layer 4 — concepts with clean, lowercase keyword lists
    l4 = dict(out.get("layer4") or {})
    concepts = []
    for i, c in enumerate([x for x in (l4.get("concepts") or []) if _is_dict(x)]):
        keywords = [_s(k).lower() for k in (c.get("keywords") or []) if _s(k)]
        label_en = _s(c.get("label_en")) or _s(c.get("label")) or f"Key concept {i + 1}"
        concepts.append({
            "id": _s(c.get("id")) or f"c{i + 1}",
            "label_en": label_en,
            "label_kr": _s(c.get("label_kr")) or label_en,
            "keywords": keywords,
        })
    l4["concepts"] = concepts
    out["layer4"] = l4

    # meta guards
    for key in ("date", "source", "message_id", "title", "title_kr", "speaker",
                "summary_en", "summary_kr", "youtube_url", "youtube_id", "thumbnail"):
        out[key] = _s(out.get(key))
    if not out["title_kr"]:
        out["title_kr"] = out["title"]
    if not out["summary_kr"]:
        out["summary_kr"] = out["summary_en"]
    return out


def build_lesson(mail: dict, daily: dict | None = None, curated: dict | None = None,
                 llm: dict | None = None) -> dict:
    """Merge defaults → curated overlay → LLM overlay → finalize."""
    base = _default_lesson(mail or {})
    # copy mail-level facts straight from the raw mail (they win over defaults)
    for key in ("date", "source", "message_id", "title", "speaker", "summary",
                "youtube_url", "youtube_id", "thumbnail"):
        if _s((mail or {}).get(key)):
            base["summary_en" if key == "summary" else key] = _s(mail.get(key))
    if curated:
        base = _apply_overlay(base, curated)
    if llm:
        base = _apply_overlay(base, llm)
    return _finalize(base, daily)


def normalize_ted_ed(daily: dict | None, data_dir: str | Path = DATA_DIR) -> dict | None:
    """Return the complete lesson for a daily edition (or None when no mail data)."""
    daily = daily if _is_dict(daily) else {}
    date = _s(daily.get("edition_date"))
    raw = daily.get("ted_ed_daily_lesson")
    if _is_dict(raw) and raw:
        # stored lesson: still fill any holes and refresh paper link placeholders
        return _finalize(raw, daily)

    mail = load_mail(date, data_dir)
    if not mail:
        return None
    curated = load_curated(_s(mail.get("date")) or date, data_dir)
    llm = load_llm(date, data_dir)
    return build_lesson(mail, daily, curated, llm)


# ── validation ───────────────────────────────────────────────────────────────

def lesson_problems(lesson: dict | None) -> list[str]:
    problems: list[str] = []
    if not _is_dict(lesson) or not lesson:
        return ["ted_ed_daily_lesson missing"]
    for key in ("title", "speaker", "summary_en", "youtube_url", "youtube_id", "thumbnail"):
        if not _s(lesson.get(key)):
            problems.append(f"{key} missing")
    qs = lesson.get("core_questions") or []
    if len(qs) < 2:
        problems.append("fewer than 2 core questions")
    mechs = ((lesson.get("layer1") or {}).get("mechanisms") or [])
    if len(mechs) < len(qs):
        problems.append("layer1 has fewer mechanisms than core questions")
    for i, m in enumerate(mechs):
        if len(m.get("steps") or []) < 2:
            problems.append(f"layer1 mechanism {i + 1} has fewer than 2 steps")
        if not _s(m.get("answer_en")):
            problems.append(f"layer1 mechanism {i + 1} answer missing")
    l2 = lesson.get("layer2") or {}
    if len([c for c in (l2.get("crosslinks") or []) if _is_dict(c)]) < 2:
        problems.append("layer2 needs at least 2 cross-links")
    if not _is_dict(l2.get("paper_link")):
        problems.append("layer2 paper_link missing")
    l3 = lesson.get("layer3") or {}
    items = [x for x in (l3.get("items") or []) if _is_dict(x)]
    if len(items) != 3:
        problems.append(f"layer3 has {len(items)} Dig Deeper items (expected 3)")
    for i, it in enumerate(items):
        if not _s(it.get("url")):
            problems.append(f"layer3 item {i + 1} url missing")
        if not _s(it.get("question_en")):
            problems.append(f"layer3 item {i + 1} question missing")
    l4 = lesson.get("layer4") or {}
    if not _s(l4.get("prompt_en")):
        problems.append("layer4 prompt missing")
    if len([c for c in (l4.get("concepts") or []) if _is_dict(c)]) < 2:
        problems.append("layer4 needs at least 2 concepts")
    if not _s(l4.get("model_en")):
        problems.append("layer4 model answer missing")
    return problems


# ── rendering ────────────────────────────────────────────────────────────────

def _render_steps(steps: list[dict]) -> str:
    parts = []
    for j, st in enumerate(steps):
        parts.append(
            f'<li class="ted-step" data-step="{_attr(st.get("step") or f"{j + 1:02d}")}">'
            f'<span class="ted-step-num">{_esc(st.get("step") or f"{j + 1:02d}")}</span>'
            f'<div class="ted-step-body">'
            f'<span class="ted-step-title">{spans(st.get("title_en"), st.get("title_kr"))}</span>'
            f'<p class="ted-step-text">{spans(st.get("text_en"), st.get("text_kr"))}</p>'
            f'</div></li>'
        )
    return "".join(parts)


def _render_mechanisms(layer1: dict) -> str:
    cards = []
    for i, m in enumerate(layer1.get("mechanisms") or []):
        cards.append(f'''
                <article class="ted-mech" data-mech="{i}">
                    <div class="ted-mech-head">
                        <span class="ted-mech-qnum">Q{i + 1}</span>
                        <p class="ted-mech-q">{spans(m.get("q_en"), m.get("q_kr"))}</p>
                    </div>
                    <p class="ted-mech-think">
                        <span class="ted-mech-think-icon" aria-hidden="true">💭</span>
                        {spans("Think first — say or note your own guess before you open the solution.", "먼저 생각하기 — 풀이를 열기 전에 스스로 예상한 답을 말하거나 적어 보세요.")}
                    </p>
                    <div class="ted-mech-solution">
                        <ol class="ted-steps">{_render_steps(m.get("steps") or [])}</ol>
                        <div class="ted-mech-answer">
                            <span class="ted-answer-tag">KEY ANSWER</span>
                            <p class="ted-answer-text">{spans(m.get("answer_en"), m.get("answer_kr"))}</p>
                        </div>
                    </div>
                    <div class="ted-mech-foot">
                        <button type="button" class="lb-btn lb-btn-primary ted-open-btn" data-ted-open="{i}" aria-expanded="false" aria-controls="tedMechSolution{i}">
                            <span class="ted-open-when-closed">{spans("Open the solution", "풀이 열기")}</span>
                            <span class="ted-open-when-open">{spans("Close the solution", "풀이 닫기")}</span>
                            <span class="ted-open-arrow" aria-hidden="true">▾</span>
                        </button>
                    </div>
                </article>''')
    return "".join(cards)


def _render_crosslinks(layer2: dict) -> str:
    cards = []
    for c in layer2.get("crosslinks") or []:
        cards.append(f'''
                    <article class="ted-cross-card">
                        <span class="ted-cross-tag">{spans(c.get("tag_en"), c.get("tag_kr"))}</span>
                        <h4 class="ted-cross-title">{spans(c.get("title_en"), c.get("title_kr"))}</h4>
                        <p class="ted-cross-text">{spans(c.get("text_en"), c.get("text_kr"))}</p>
                    </article>''')
    paper = layer2.get("paper_link") or {}
    links_html = "".join(
        f'<a class="ted-cross-link" href="{_attr(l.get("href"))}">{spans(l.get("en"), l.get("kr"))} <span aria-hidden="true">→</span></a>'
        for l in (paper.get("links") or []) if _is_dict(l)
    )
    cards.append(f'''
                    <article class="ted-cross-card ted-cross-paper">
                        <span class="ted-cross-tag ted-cross-tag-paper">{spans(paper.get("tag_en"), paper.get("tag_kr"))}</span>
                        <h4 class="ted-cross-title">{spans(paper.get("title_en"), paper.get("title_kr"))}</h4>
                        <p class="ted-cross-text">{spans(paper.get("text_en"), paper.get("text_kr"))}</p>
                        <div class="ted-cross-links">{links_html}</div>
                    </article>''')
    return "".join(cards)


def _render_dig_deeper(layer3: dict) -> str:
    cards = []
    for i, it in enumerate(layer3.get("items") or []):
        thumb = _s(it.get("thumbnail"))
        img = (
            f'<img class="ted-dig-thumb-img" src="{_attr(thumb)}" alt="{_attr(it.get("title"))} thumbnail" loading="lazy">'
            if thumb else ""
        )
        cards.append(f'''
                    <article class="ted-dig-card">
                        <a class="ted-dig-thumb" href="{_attr(it.get("url"))}" target="_blank" rel="noopener noreferrer" aria-label="{_attr(it.get("title"))}">
                            {img}
                            <span class="ted-dig-play" aria-hidden="true">▶</span>
                            <span class="ted-dig-watch">{spans("Watch on YouTube", "유튜브에서 보기")}</span>
                        </a>
                        <div class="ted-dig-body">
                            <span class="ted-dig-kicker">DIG DEEPER {i + 1:02d}</span>
                            <h4 class="ted-dig-title">{_esc(it.get("title"))}</h4>
                            <p class="ted-dig-q">
                                <span class="ted-dig-q-mark" aria-hidden="true">Q</span>
                                {spans(it.get("question_en"), it.get("question_kr"))}
                            </p>
                            <a class="ted-dig-link" href="{_attr(it.get("url"))}" target="_blank" rel="noopener noreferrer">
                                ▶ <span class="en-content">Watch this talk</span><span class="kr-content">이 영상 보기</span>
                            </a>
                        </div>
                    </article>''')
    return "".join(cards)


def _render_output(layer4: dict) -> str:
    checks = []
    for i, c in enumerate(layer4.get("concepts") or []):
        checks.append(
            f'<li class="ted-out-check" data-concept="{_attr(c.get("id")) or i}" data-index="{i}">'
            f'<span class="ted-check-mark" aria-hidden="true">○</span>'
            f'<span class="ted-check-label">{spans(c.get("label_en"), c.get("label_kr"))}</span>'
            f'</li>'
        )
    concepts = layer4.get("concepts") or []
    model_box = ""
    if _s(layer4.get("model_en")) or _s(layer4.get("model_kr")):
        model_box = f'''
                    <div class="ted-out-model" id="tedOutModel" hidden>
                        <span class="ted-model-tag">MODEL ANSWER</span>
                        <p class="ted-model-en">{_esc(layer4.get("model_en"))}</p>
                        <p class="ted-model-kr">{_esc(layer4.get("model_kr"))}</p>
                    </div>'''
    return f'''
                <div class="ted-out" id="tedOut">
                    <p class="ted-out-prompt">{spans(layer4.get("prompt_en"), layer4.get("prompt_kr"))}</p>
                    <div class="ted-out-concepts">
                        <span class="ted-out-concepts-label">{spans("Key concepts to include (at least " + str(layer4.get("pass_at_least", 2)) + ")", "넣어야 할 핵심 개념 (" + str(layer4.get("pass_at_least", 2)) + "개 이상)")}</span>
                        <ul class="ted-out-checks" id="tedOutChecks">{"".join(checks)}</ul>
                    </div>
                    <textarea class="ted-out-input" id="tedOutInput" rows="4" spellcheck="false"
                        placeholder="{_attr(_s(layer4.get("prompt_en"))[:180])}"></textarea>
                    <div class="ted-out-meta">
                        <span id="tedOutCount">0 words · 0 sentences</span>
                        <span class="ted-out-goal">{spans("Goal: " + str(layer4.get("min_sentences", 2)) + "–" + str(layer4.get("max_sentences", 3)) + " sentences", "목표: " + str(layer4.get("min_sentences", 2)) + "~" + str(layer4.get("max_sentences", 3)) + "문장")}</span>
                    </div>
                    <div class="ted-out-actions">
                        <button type="button" class="lb-btn lb-btn-primary" id="tedOutCheckBtn">{spans("Check my answer", "답안 체크")}</button>
                        <button type="button" class="lb-btn lb-btn-quiet" id="tedOutModelBtn">{spans("Compare with model answer", "모범 답안 보기")}</button>
                    </div>
                    <p class="ted-out-feedback" id="tedOutFb" hidden></p>
                    {model_box}
                </div>'''


def render_ted_ed_section(lesson: dict | None) -> str:
    """Server-rendered HTML for the whole TED-Ed Daily · Layered Learning section."""
    if not _is_dict(lesson) or not lesson:
        return ""
    lesson = _finalize(lesson, None)
    q_items = "".join(
        f'<li class="ted-q" data-qid="{i}">'
        f'<span class="ted-q-num">Q{i + 1}</span>'
        f'<span class="ted-q-text">{spans(q.get("q_en"), q.get("q_kr"))}</span>'
        f'</li>'
        for i, q in enumerate(lesson.get("core_questions") or [])
    )
    l1 = lesson.get("layer1") or {}
    l2 = lesson.get("layer2") or {}
    l3 = lesson.get("layer3") or {}
    l4 = lesson.get("layer4") or {}

    return f'''
        <section class="ted-sec" id="ted-ed-daily" data-date="{_attr(lesson.get("date"))}">
            <div class="ted-head">
                <div class="ted-head-main">
                    <span class="ted-kicker">🎬 TED-ED DAILY · LAYERED LEARNING</span>
                    <h2 class="ted-title">{spans("TED-Ed Daily · Layered Learning Workbook", "TED-Ed Daily · 레이어드 러닝 교재")}</h2>
                    <p class="ted-lede">{spans("Today’s TED-Ed newsletter becomes a four-layer workbook: watch the question, open the core mechanism, cross-link the idea, then write it yourself in English.", "오늘 받은 TED-Ed 뉴스레터를 네 겹 교재로 풉니다. 질문을 보고 → 핵심 원리를 열고 → 개념을 넓게 연결한 뒤 → 영어로 직접 써 봅니다.")}</p>
                </div>
                <span class="ted-badge"><span class="ted-badge-dot" aria-hidden="true"></span>{spans("TODAY'S TED-ED", "오늘의 TED-Ed")} · {_esc(lesson.get("date"))}</span>
            </div>

            <div class="ted-hero">
                <a class="ted-video" href="{_attr(lesson.get("youtube_url"))}" target="_blank" rel="noopener noreferrer" aria-label="{_attr(lesson.get("title"))} — YouTube">
                    <img class="ted-video-thumb" src="{_attr(lesson.get("thumbnail"))}" alt="{_attr(lesson.get("title"))} thumbnail" loading="lazy">
                    <span class="ted-video-shade" aria-hidden="true"></span>
                    <span class="ted-play" aria-hidden="true">▶</span>
                    <span class="ted-video-cta">{spans("Watch on YouTube", "유튜브에서 보기")}</span>
                </a>
                <div class="ted-hero-body">
                    <span class="ted-tag">{spans("TED-Ed Daily", "TED-Ed 데일리")} · {_esc(lesson.get("speaker"))}</span>
                    <h3 class="ted-video-title">{spans(lesson.get("title"), lesson.get("title_kr"))}</h3>
                    <p class="ted-speaker"><span class="ted-speaker-label">{spans("Speaker", "발표자")}</span> {_esc(lesson.get("speaker"))}</p>
                    <p class="ted-summary">{spans(lesson.get("summary_en"), lesson.get("summary_kr"))}</p>
                    <a class="ted-watch-link" href="{_attr(lesson.get("youtube_url"))}" target="_blank" rel="noopener noreferrer">▶ <span class="en-content">Open the talk on YouTube</span><span class="kr-content">YouTube에서 강연 열기</span></a>
                </div>
            </div>

            <div class="ted-questions">
                <div class="ted-subhead">
                    <span class="ted-sub-kicker">CORE QUESTIONS</span>
                    <h3 class="ted-sub-title">{spans("The questions the mail asks", "메일이 던지는 핵심 질문")}</h3>
                </div>
                <ol class="ted-q-list">{q_items}</ol>
            </div>

            <div class="ted-layer ted-layer-1" id="ted-layer-1" data-layer="1">
                <div class="ted-layer-head">
                    <span class="ted-layer-badge">LAYER 1</span>
                    <div class="ted-layer-headtext">
                        <h3 class="ted-layer-title">{spans(l1.get("title_en"), l1.get("title_kr"))}</h3>
                        <p class="ted-layer-lede">{spans(l1.get("intro_en"), l1.get("intro_kr"))}</p>
                    </div>
                </div>
                <div class="ted-mech-grid">{_render_mechanisms(l1)}</div>
            </div>

            <div class="ted-layer ted-layer-2" id="ted-layer-2" data-layer="2">
                <div class="ted-layer-head">
                    <span class="ted-layer-badge">LAYER 2</span>
                    <div class="ted-layer-headtext">
                        <h3 class="ted-layer-title">{spans(l2.get("title_en"), l2.get("title_kr"))}</h3>
                        <p class="ted-layer-lede">{spans(l2.get("intro_en"), l2.get("intro_kr"))}</p>
                    </div>
                </div>
                <div class="ted-cross-grid">{_render_crosslinks(l2)}</div>
            </div>

            <div class="ted-layer ted-layer-3" id="ted-layer-3" data-layer="3">
                <div class="ted-layer-head">
                    <span class="ted-layer-badge">LAYER 3</span>
                    <div class="ted-layer-headtext">
                        <h3 class="ted-layer-title">{spans(l3.get("title_en"), l3.get("title_kr"))}</h3>
                        <p class="ted-layer-lede">{spans(l3.get("intro_en"), l3.get("intro_kr"))}</p>
                    </div>
                </div>
                <div class="ted-dig-grid">{_render_dig_deeper(l3)}</div>
            </div>

            <div class="ted-layer ted-layer-4" id="ted-layer-4" data-layer="4">
                <div class="ted-layer-head">
                    <span class="ted-layer-badge">LAYER 4</span>
                    <div class="ted-layer-headtext">
                        <h3 class="ted-layer-title">{spans(l4.get("title_en"), l4.get("title_kr"))}</h3>
                        <p class="ted-layer-lede">{spans(l4.get("intro_en"), l4.get("intro_kr"))}</p>
                    </div>
                </div>
                <div class="ted-out-wrap">{_render_output(l4)}</div>
            </div>
        </section>'''


def ted_ed_data_script(lesson: dict | None) -> str:
    """JSON blob js/learning.js reads for the Layer 4 concept check."""
    if not _is_dict(lesson) or not lesson:
        return ""
    payload = json.dumps({"date": lesson.get("date"), "layer4": lesson.get("layer4") or {}},
                         ensure_ascii=False, separators=(",", ":"))
    payload = payload.replace("</", "<\\/")
    return f'<script type="application/json" id="ican-ted-ed-data">{payload}</script>'
