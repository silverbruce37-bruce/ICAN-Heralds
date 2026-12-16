#!/usr/bin/env python3
"""ICAN Heralds — fill and verify `ted_ed_daily_lesson` in a daily edition.

    python3 scripts/ted-ed-layered.py --date 2026-12-17          # fill (default)
    python3 scripts/ted-ed-layered.py --date 2026-12-17 --check  # verify only, exit 1 on gaps
    python3 scripts/ted-ed-layered.py --date 2026-12-17 --prompt # print the LLM prompt
    python3 scripts/ted-ed-layered.py --date 2026-12-17 --print  # print the lesson JSON

Where the content comes from (each step only fills what is still missing):
    1. generic defaults built from the parsed mail  (always available)
    2. data/ted-ed-lesson-<date>.json               (curated rich lesson overlay)
    3. data/ted-ed-lesson-llm-<date>.json           (optional LLM draft)

The result is written into data/daily-<date>.json as `ted_ed_daily_lesson`.
The daily pipeline calls this after learning-boost, so a missing LLM call never
breaks the TED-Ed section.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ted_ed_block import (  # noqa: E402
    build_lesson,
    lesson_problems,
    load_curated,
    load_llm,
    load_mail,
    normalize_ted_ed,
)


def _latest_daily_date() -> str:
    files = sorted(Path("data").glob("daily-*.json"))
    if not files:
        return ""
    return files[-1].stem.replace("daily-", "")


def build_prompt(mail: dict, daily: dict) -> str:
    word = daily.get("word_of_day") or {}
    cover = daily.get("cover_story") or {}
    questions = mail.get("core_questions") or []
    dig = mail.get("dig_deeper") or []
    q_lines = "\n".join(f"{i + 1}. {q}" for i, q in enumerate(questions))
    d_lines = "\n".join(f"{i + 1}. {d.get('title')} — {d.get('url')}" for i, d in enumerate(dig))
    return f"""You are an expert bilingual (English/Korean) science teacher writing a "Layered Learning" workbook page for ICAN Heralds students aged 12–18.

TODAY'S TED-ED DAILY (newsletter from education@ted.com)
- Title: {mail.get('title')}
- Speaker: {mail.get('speaker')}
- YouTube: {mail.get('youtube_url')}
- Summary: {mail.get('summary')}
- Core questions (in order):
{q_lines}
- Dig Deeper videos (in order):
{d_lines}

TODAY'S NEWSPAPER CONTEXT
- Word of the day: {word.get('word')} — {word.get('definition_en')} / {word.get('definition_kr')}
- Cover story: {cover.get('headline_en')} / {cover.get('headline_kr')}

Task: write the content of the four learning layers as ONE JSON object (no markdown fences).
Return ONLY valid JSON with exactly this shape:
{{
  "title_kr": "Korean title of the talk",
  "summary_kr": "Natural Korean translation of the mail summary",
  "question_kr": ["Korean for core question 1", "Korean for core question 2", "..."],
  "layer1": {{
    "title_en": "Core Mechanism — open each answer step by step",
    "title_kr": "핵심 원리 풀이 — 단계별로 답 열기",
    "intro_en": "one sentence instruction",
    "intro_kr": "한국어 안내 한 문장",
    "mechanisms": [
      {{
        "steps": [
          {{"step": "01", "title_en": "...", "title_kr": "...", "text_en": "...", "text_kr": "..."}},
          {{"step": "02", "title_en": "...", "title_kr": "...", "text_en": "...", "text_kr": "..."}},
          {{"step": "03", "title_en": "...", "title_kr": "...", "text_en": "...", "text_kr": "..."}}
        ],
        "answer_en": "one clear sentence answer",
        "answer_kr": "같은 답의 한국어"
      }}
    ]
  }},
  "layer2": {{
    "title_en": "Concept Cross-Link — one principle, many worlds",
    "title_kr": "개념 확장 레이어 — 원리 하나, 여러 세상",
    "intro_en": "...", "intro_kr": "...",
    "crosslinks": [
      {{"tag_en": "chemistry", "tag_kr": "화학", "title_en": "...", "title_kr": "...", "text_en": "2-3 sentences", "text_kr": "2-3문장"}}
    ]
  }},
  "layer3": {{
    "title_en": "Dig Deeper — three related TED-Ed talks",
    "title_kr": "Dig Deeper 탐구 — 이어지는 TED-Ed 3편",
    "intro_en": "...", "intro_kr": "...",
    "items": [
      {{"question_en": "one inquiry question line", "question_kr": "같은 질문의 한국어"}},
      {{"question_en": "...", "question_kr": "..."}},
      {{"question_en": "...", "question_kr": "..."}}
    ]
  }},
  "layer4": {{
    "title_en": "Layered Output Practice — write it yourself",
    "title_kr": "나만의 레이어드 출력 — 직접 써 보기",
    "intro_en": "...", "intro_kr": "...",
    "prompt_en": "write 2-3 English sentences that combine the layers...",
    "prompt_kr": "같은 과제의 한국어",
    "min_sentences": 2, "max_sentences": 3, "min_words": 12, "pass_at_least": 2,
    "concepts": [
      {{"id": "short_id", "label_en": "...", "label_kr": "...", "keywords": ["lowercase keyword", "..."]}}
    ],
    "model_en": "2-3 sentence model answer",
    "model_kr": "모범 답안의 한국어"
  }}
}}

Rules:
- Science must be accurate and checkable; never invent facts, numbers, names or quotes that the talk does not support.
- layer1.mechanisms: exactly one item per core question, in the same order; 3 short steps each (cause → mechanism → visible result), 1–2 sentences per text field; answer is one clear sentence that begins with the question's idea.
- layer2.crosslinks: exactly 3 items linking today's principle to other school subjects / everyday phenomena (tag names the subject).
- layer3.items: exactly 3 items, same order as the Dig Deeper videos; each is ONE inquiry question line.
- layer4.concepts: 3 items; keywords are lowercase English words/phrases that a good 2–3 sentence answer would plausibly contain (include the key science term and 2–4 synonyms).
- Every *_kr field must read like natural Korean written for students, not a literal machine translation.
- Write for a 12–18 year old: concrete images, short sentences, no jargon without a plain explanation.
- Return ONLY the JSON object."""


def main() -> int:
    ap = argparse.ArgumentParser(description="Fill/verify ted_ed_daily_lesson in a daily edition")
    ap.add_argument("--date", default="", help="edition date YYYY-MM-DD (default: latest daily file)")
    ap.add_argument("--fill", action="store_true", help="fill/write ted_ed_daily_lesson (default action)")
    ap.add_argument("--check", action="store_true", help="verify only; never write")
    ap.add_argument("--prompt", action="store_true", help="print the LLM prompt for this date")
    ap.add_argument("--print", action="store_true", help="print the finalized lesson JSON")
    ap.add_argument("--llm-file", default="", help="merge this LLM JSON file (also saved as the llm draft)")
    args = ap.parse_args()

    date = args.date or _latest_daily_date()
    if not date:
        print("ERROR: no daily JSON found", file=sys.stderr)
        return 1
    daily_path = Path(f"data/daily-{date}.json")
    if not daily_path.exists():
        print(f"ERROR: {daily_path} not found", file=sys.stderr)
        return 1
    daily = json.loads(daily_path.read_text(encoding="utf-8"))

    mail = load_mail(date)
    if not mail:
        print(f"ERROR: no TED-Ed Daily mail data for {date} (data/ted-ed-daily-{date}.json or ted-ed-daily-latest.json)",
              file=sys.stderr)
        return 1

    if args.prompt:
        print(build_prompt(mail, daily))
        return 0

    llm = load_llm(date)
    if args.llm_file:
        try:
            incoming = json.loads(Path(args.llm_file).read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"WARNING: could not read --llm-file ({exc}) — using fallback only", file=sys.stderr)
            incoming = {}
        if isinstance(incoming, dict) and incoming:
            llm = incoming
            Path(f"data/ted-ed-lesson-llm-{date}.json").write_text(
                json.dumps(incoming, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if args.check:
        lesson = normalize_ted_ed(daily)
        problems = lesson_problems(lesson)
        print(f"  Edition : {daily_path}")
        if lesson:
            print(f"  Title   : {lesson.get('title')} — {lesson.get('speaker')}")
            print(f"  Layers  : L1 {len((lesson.get('layer1') or {}).get('mechanisms') or [])} mechanisms · "
                  f"L2 {len((lesson.get('layer2') or {}).get('crosslinks') or [])} cross-links · "
                  f"L3 {len((lesson.get('layer3') or {}).get('items') or [])} dig deeper · "
                  f"L4 {len((lesson.get('layer4') or {}).get('concepts') or [])} concepts")
        if problems:
            print("CHECK FAILED: " + "; ".join(problems), file=sys.stderr)
            return 1
        print("CHECK OK")
        return 0

    curated = load_curated(date)
    if not curated:
        curated = load_curated(mail.get("date") or date)
    lesson = build_lesson(mail, daily, curated, llm)
    problems = lesson_problems(lesson)

    if args.print:
        print(json.dumps(lesson, ensure_ascii=False, indent=2))
        return 0 if not problems else 1

    daily["ted_ed_daily_lesson"] = lesson
    daily_path.write_text(json.dumps(daily, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"  Edition : {daily_path}")
    print(f"  TED-Ed  : {lesson.get('title')} — {lesson.get('speaker')} ({lesson.get('youtube_id')})")
    print(f"  Layers  : L1 {len((lesson.get('layer1') or {}).get('mechanisms') or [])} mechanisms · "
          f"L2 {len((lesson.get('layer2') or {}).get('crosslinks') or [])} cross-links · "
          f"L3 {len((lesson.get('layer3') or {}).get('items') or [])} dig deeper · "
          f"L4 {len((lesson.get('layer4') or {}).get('concepts') or [])} concepts")
    print(f"  ted_ed_daily_lesson written to {daily_path}")
    if problems:
        print("  NOTE: " + "; ".join(problems), file=sys.stderr)
        return 1
    print("CHECK OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
