#!/usr/bin/env python3
"""ICAN Heralds — Learning Boost blocks.

Four interactive layers that turn the edition from reading into practice:

  1. Think-First Gate   — every Conundrum algorithm step is locked behind a short
                          checkpoint (choice / cloze) before its conclusion opens.
  2. Steelman Counter   — at step 04 the learner picks a stance, meets the sharpest
                          attack on it, and answers with rebuttal frames.
  3. Vocab Transfer     — today's word travels article -> my life -> DET skeleton.
  4. Essay Lab          — three-sentence answer, instant rubric, teacher card.

`normalize_learning()` fills every missing piece from what the edition already
carries, so an edition written before these fields existed still renders and an
older daily JSON never breaks the build.  The same data is embedded once as JSON
(``learning_data_script``) and read by js/learning.js; the HTML below is the
no-JS state (all conclusions readable), which the script then gates.
"""

import html
import json
import re

# ── small helpers ────────────────────────────────────────────────────────────


def _s(value):
    return str(value or "").strip()


def _esc(value):
    return html.escape(_s(value), quote=False)


def _attr(value):
    return html.escape(_s(value), quote=True)


def spans(en, kr):
    """Bilingual pair in the site's language-toggle convention."""
    kr = kr or en
    return (
        f'<span class="en-content">{_esc(en)}</span>'
        f'<span class="kr-content">{_esc(kr)}</span>'
    )


def _pair(item, en_key="en", kr_key="kr"):
    if isinstance(item, dict):
        en = _s(item.get(en_key) or item.get("text_en") or item.get("label_en") or "")
        kr = _s(item.get(kr_key) or item.get("text_kr") or item.get("label_kr") or "")
        return en, kr or en
    return _s(item), _s(item)


def _word_forms(word):
    """Strings a learner's sentence may plausibly contain for today's word."""
    w = _s(word).lower()
    if not w:
        return []
    forms = [w, w + "s", w + "ed", w + "ing", "the " + w]
    stem = ""
    for suffix in ("ation", "ition", "ment", "ness", "ity", "ing", "ed", "ion", "s"):
        if w.endswith(suffix) and len(w) - len(suffix) >= 4:
            stem = w[: -len(suffix)]
            break
    if len(w) > 6 and w.endswith("e"):
        stem = stem or w[:-1]
    if stem and len(stem) >= 4:
        forms.extend([stem, stem + "e", stem + "es", stem + "ed", stem + "ing"])
    seen, out = set(), []
    for f in forms:
        if f not in seen:
            seen.add(f)
            out.append(f)
    return out


def _vocab_pairs(dilemma, word):
    """Linked vocabulary as [(word, meaning_en, meaning_kr), ...]."""
    out = []
    for item in dilemma.get("linked_vocab") or []:
        if not isinstance(item, dict):
            continue
        w = _s(item.get("word"))
        if not w:
            continue
        out.append((w, _s(item.get("meaning_en")), _s(item.get("meaning_kr")) or _s(item.get("meaning_en"))))
    today = _s((word or {}).get("word"))
    if today and all(w.lower() != today.lower() for w, _, _ in out):
        out.insert(0, (today, _s(word.get("definition_en")), _s(word.get("definition_kr"))))
    return out


# ── 1. Think-First Gate ──────────────────────────────────────────────────────


def _blank_word(text, candidates):
    """Blank the first candidate word found in `text`; returns (text, word) or (text, '')."""
    for cand in candidates:
        word = _s(cand[0])
        if not word or len(word) < 3:
            continue
        pattern = re.compile(r"\b" + re.escape(word) + r"(?:s|es|ed|d|ing)?\b", re.IGNORECASE)
        match = pattern.search(text or "")
        if match:
            return text[: match.start()] + " ______ " + text[match.end():], word
    return text, ""


def _normalize_gate_step(raw, index, algo_step, vocab, word):
    step_no = _s(algo_step.get("step")) or f"{index + 1:02d}"
    body_en = _s(algo_step.get("body_en") or algo_step.get("body"))
    body_kr = _s(algo_step.get("body_kr"))

    gate = raw if isinstance(raw, dict) else {}
    question_en = _s(gate.get("question_en") or gate.get("question"))
    question_kr = _s(gate.get("question_kr"))
    options = []
    for item in gate.get("options") or []:
        en, kr = _pair(item)
        if en:
            note_en = _s(item.get("note_en")) if isinstance(item, dict) else ""
            note_kr = _s(item.get("note_kr")) if isinstance(item, dict) else ""
            options.append({"en": en, "kr": kr, "note_en": note_en, "note_kr": note_kr})
    answer = gate.get("answer")
    try:
        answer = int(answer)
    except (TypeError, ValueError):
        answer = None

    if question_en and len(options) >= 2 and answer is not None and 0 <= answer < len(options):
        return {
            "step": step_no,
            "kind": _s(gate.get("kind")) or ("cloze" if "______" in question_en or "___" in question_en else "choice"),
            "question_en": question_en,
            "question_kr": question_kr or question_en,
            "options": options,
            "answer": answer,
            "explain_en": _s(gate.get("explain_en")),
            "explain_kr": _s(gate.get("explain_kr")),
            "open": False,
        }

    # Fallback: a vocabulary cloze built from this step's own conclusion.
    blanked, hit = _blank_word(body_en, vocab)
    if not hit:
        return {"step": step_no, "open": True}

    pool, seen = [], set()
    for w, mean_en, mean_kr in vocab:
        key = w.lower()
        if key in seen:
            continue
        seen.add(key)
        pool.append({"en": w, "kr": w, "note_en": mean_en, "note_kr": mean_kr})
        if len(pool) == 3:
            break
    answer_index = next((i for i, opt in enumerate(pool) if opt["en"].lower() == hit.lower()), 0)
    meaning_en = next((m for w, m, _ in vocab if w.lower() == hit.lower()), "")
    return {
        "step": step_no,
        "kind": "cloze",
        "question_en": f"Complete the step: “{blanked}”",
        "question_kr": "이 단계의 결론을 열려면 빈칸에 들어갈 연결 어휘를 고르세요. (결론은 정답을 고른 뒤 열립니다)",
        "options": pool,
        "answer": answer_index,
        "explain_en": f"“{hit}” — {meaning_en}" if meaning_en else f"The step is carried by “{hit}”.",
        "explain_kr": f"이 단계는 ‘{hit}’라는 어휘가 사고를 운반합니다.",
        "open": False,
    }


def _normalize_gate(raw, algo, vocab, word):
    raw_steps = {}
    if isinstance(raw, dict):
        for item in raw.get("steps") or []:
            if isinstance(item, dict):
                raw_steps[_s(item.get("step"))] = item
    elif isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict):
                raw_steps[_s(item.get("step"))] = item

    steps = []
    for index, algo_step in enumerate(algo[:4]):
        if not isinstance(algo_step, dict):
            continue
        step_no = _s(algo_step.get("step")) or f"{index + 1:02d}"
        steps.append(_normalize_gate_step(raw_steps.get(step_no), index, algo_step, vocab, word))
    return {"steps": steps}


# ── 2. Steelman Counter ──────────────────────────────────────────────────────

DEFAULT_FRAMES = [
    {
        "label_en": "Concede, then pivot",
        "label_kr": "인정하고 전환",
        "template_en": "It is true that ______, but ______ because ______.",
        "template_kr": "______라는 점은 맞습니다. 그러나 ______ 때문에 ______입니다.",
    },
    {
        "label_en": "Reframe the choice",
        "label_kr": "선택의 틀 다시 잡기",
        "template_en": "The real choice is not ______ but ______, so ______.",
        "template_kr": "진짜 선택은 ______가 아니라 ______이며, 그래서 ______입니다.",
    },
    {
        "label_en": "Name the cost of giving in",
        "label_kr": "양보의 비용 짚기",
        "template_en": "Without ______, ______ will happen, which costs ______ most.",
        "template_kr": "______이 없다면 ______이 일어나고, 그 비용은 ______가 가장 크게 냅니다.",
    },
]


def _normalize_stances(raw, dilemma, word):
    stances = []
    for item in (raw or {}).get("stances") or [] if isinstance(raw, dict) else []:
        if not isinstance(item, dict):
            continue
        label_en = _s(item.get("label_en") or item.get("label"))
        attack_en = _s(item.get("attack_en") or item.get("attack"))
        if not (label_en and attack_en):
            continue
        frames = []
        for frame in item.get("frames") or []:
            if not isinstance(frame, dict):
                continue
            f_en = _s(frame.get("template_en") or frame.get("template"))
            if not f_en:
                continue
            frames.append({
                "label_en": _s(frame.get("label_en")) or "Frame",
                "label_kr": _s(frame.get("label_kr")) or _s(frame.get("label_en")) or "프레임",
                "template_en": f_en,
                "template_kr": _s(frame.get("template_kr")) or f_en,
            })
        if len(frames) < 2:
            frames = [dict(f) for f in DEFAULT_FRAMES]
        stances.append({
            "id": _s(item.get("id")) or f"stance{len(stances) + 1}",
            "label_en": label_en,
            "label_kr": _s(item.get("label_kr")) or label_en,
            "summary_en": _s(item.get("summary_en")) or label_en,
            "summary_kr": _s(item.get("summary_kr")) or _s(item.get("summary_en")) or label_en,
            "attack_en": attack_en,
            "attack_kr": _s(item.get("attack_kr")) or attack_en,
            "frames": frames[:3],
        })
    if len(stances) >= 2:
        return stances

    # Fallback: two stances taken from the dilemma's own competing constraints.
    constraints = []
    for item in dilemma.get("constraints") or []:
        en, kr = _pair(item)
        if en:
            constraints.append((en, kr))
    attack_1 = constraints[2][0] if len(constraints) > 2 else (
        "While you slow the decision down to check it, the people waiting for that decision pay the price."
    )
    attack_1_kr = constraints[2][1] if len(constraints) > 2 else (
        "결정을 점검하려고 늦추는 동안, 그 결정을 기다리는 사람들이 비용을 냅니다."
    )
    attack_2 = constraints[0][0] if constraints else (
        "If the decision moves before anyone can examine it, the money can go where no one can trace it."
    )
    attack_2_kr = constraints[0][1] if constraints else (
        "아무도 살펴보기 전에 결정이 먼저 움직이면, 자금은 아무도 추적할 수 없는 곳으로 갈 수 있습니다."
    )
    fallback = [
        {
            "id": "scrutiny_first",
            "label_en": "Protect scrutiny first",
            "label_kr": "점검을 먼저 지킨다",
            "summary_en": "Add the check before the money moves.",
            "summary_kr": "자금이 움직이기 전에 점검을 먼저 넣는다.",
            "attack_en": attack_1,
            "attack_kr": attack_1_kr,
            "frames": [dict(f) for f in DEFAULT_FRAMES],
        },
        {
            "id": "move_first",
            "label_en": "Move the decision forward",
            "label_kr": "결정을 먼저 진행한다",
            "summary_en": "Release the funds now with a follow-up check.",
            "summary_kr": "먼저 집행하고 점검은 뒤에 붙인다.",
            "attack_en": attack_2,
            "attack_kr": attack_2_kr,
            "frames": [dict(f) for f in DEFAULT_FRAMES],
        },
    ]
    return fallback


def _normalize_steelman(raw, dilemma, word):
    raw = raw if isinstance(raw, dict) else {}
    return {
        "headline_en": _s(raw.get("headline_en")) or "Steelman Counter · survive the sharpest attack",
        "headline_kr": _s(raw.get("headline_kr")) or "반대편 반격 방어전 · 가장 날카로운 반론을 견디기",
        "prompt_en": _s(raw.get("prompt_en")) or "Your opponent pushes back like this. How do you answer?",
        "prompt_kr": _s(raw.get("prompt_kr")) or "상대가 이렇게 반격합니다. 어떻게 막을래요?",
        "stances": _normalize_stances(raw, dilemma, word),
    }


# ── 3. Vocab Transfer ────────────────────────────────────────────────────────


def _sentence_with_blank(sentence, word):
    if not sentence:
        return ""
    pattern = re.compile(r"\b" + re.escape(word) + r"(?:s|es|ed|d|ing)?\b", re.IGNORECASE)
    if pattern.search(sentence):
        return pattern.sub("______", sentence, count=1)
    return sentence


def _normalize_vocab(raw, word, practice, vocab):
    raw = raw if isinstance(raw, dict) else {}
    w = _s(word.get("word"))
    stage1 = raw.get("stage1") if isinstance(raw.get("stage1"), dict) else {}
    stage2 = raw.get("stage2") if isinstance(raw.get("stage2"), dict) else {}
    stage3 = raw.get("stage3") if isinstance(raw.get("stage3"), dict) else {}

    sentence_en = _s(stage1.get("sentence_en"))
    if not sentence_en:
        base = _s(word.get("example_en")) or _s(word.get("definition_en"))
        sentence_en = _sentence_with_blank(base, w)
    if sentence_en and "______" not in sentence_en and "___" not in sentence_en and w:
        sentence_en = _sentence_with_blank(sentence_en + f" The word is {w}.", w)

    accept = [_s(a) for a in (stage1.get("accept") or []) if _s(a)]
    if not accept:
        accept = _word_forms(w)

    skeleton = []
    for item in stage3.get("skeleton") or []:
        if not isinstance(item, dict):
            continue
        label_en = _s(item.get("label_en") or item.get("label"))
        if not label_en:
            continue
        skeleton.append({
            "label_en": label_en,
            "label_kr": _s(item.get("label_kr")) or label_en,
            "hint_en": _s(item.get("hint_en")),
            "hint_kr": _s(item.get("hint_kr")),
        })
    if len(skeleton) < 2:
        skeleton = [
            {"label_en": "Position", "label_kr": "입장", "hint_en": "I agree / disagree that …",
             "hint_kr": "나는 …에 동의한다 / 동의하지 않는다"},
            {"label_en": "Reason with today's word", "label_kr": "오늘의 단어로 이유",
             "hint_en": f"… because the {w or 'choice'} of …", "hint_kr": f"… 왜냐하면 {w or '그 선택'}의 배분이 …"},
            {"label_en": "Close", "label_kr": "마무리", "hint_en": "For this reason, …",
             "hint_kr": "이런 이유로 …"},
        ]

    return {
        "word": w,
        "stage1": {
            "sentence_en": sentence_en,
            "sentence_kr": _s(stage1.get("sentence_kr")) or _s(word.get("example_kr")),
            "answer": _s(stage1.get("answer")) or w,
            "accept": accept,
            "explain_en": _s(stage1.get("explain_en")) or _s(word.get("definition_en")),
            "explain_kr": _s(stage1.get("explain_kr")) or _s(word.get("definition_kr")),
        },
        "stage2": {
            "prompt_en": _s(stage2.get("prompt_en")) or (
                f"Your life: if you changed the {w or 'balance'} of your day — how you split study time or "
                f"allowance — what would you move, and what would you give up? One sentence."
            ),
            "prompt_kr": _s(stage2.get("prompt_kr")) or (
                f"내 삶: 하루의 {w or '균형'}을 바꾼다면 — 공부 시간이나 용돈을 어떻게 나눌지 — 무엇을 옮기고 "
                f"무엇을 포기하겠어요? 한 문장으로 쓰세요."
            ),
            "example_en": _s(stage2.get("example_en")) or (
                f"I would change the {w or 'balance'} of my evening: thirty minutes from scrolling to vocabulary, "
                f"and I would give up one game round."
            ),
            "example_kr": _s(stage2.get("example_kr")) or (
                f"저녁의 {w or '균형'}을 바꾸겠습니다. 스크롤 시간 30분을 어휘 학습으로 옮기고, 게임 한 판을 포기하겠습니다."
            ),
        },
        "stage3": {
            "prompt_en": _s(stage3.get("prompt_en")) or _s(practice.get("det_question_en")),
            "prompt_kr": _s(stage3.get("prompt_kr")) or _s(practice.get("det_question_kr")),
            "skeleton": skeleton[:4],
            "example_en": _s(stage3.get("example_en")) or _s(practice.get("det_structure_en")),
        },
    }


# ── 4. Essay Lab rubric ──────────────────────────────────────────────────────

LINKERS = ["however", "therefore", "because", "for example", "although", "moreover",
           "as a result", "for instance", "in addition", "on the other hand", "so that",
           "while", "but", "thus", "since"]


def _normalize_rubric(raw, word, dilemma):
    raw = raw if isinstance(raw, dict) else {}
    w = _s(word.get("word"))
    evidence = [_s(e) for e in (raw.get("evidence_words") or []) if _s(e)]
    if not evidence:
        evidence = []
        for item in dilemma.get("linked_vocab") or []:
            if isinstance(item, dict) and _s(item.get("word")):
                evidence.append(_s(item.get("word")))
        for line in (dilemma.get("constraints") or [])[:2]:
            en, _ = _pair(line)
            for token in re.findall(r"[A-Za-z]{5,}", en)[:4]:
                evidence.append(token)
    seen, evidence_clean = set(), []
    for e in evidence:
        key = e.lower()
        if key not in seen and key != w.lower():
            seen.add(key)
            evidence_clean.append(e)
    linkers = [_s(l) for l in (raw.get("linkers") or []) if _s(l)] or LINKERS
    return {
        "word_forms": _word_forms(w)[:12],
        "evidence_words": evidence_clean[:10],
        "linkers": linkers[:16],
        "points": {"word": 40, "evidence": 35, "linker": 25},
        "target_sentences": 3,
        "sentence_range": [2, 4],
    }


def normalize_learning(daily):
    """Complete `learning_boost` for any edition — new fields win, else derived."""
    daily = daily if isinstance(daily, dict) else {}
    raw = daily.get("learning_boost")
    raw = raw if isinstance(raw, dict) else {}
    layer = daily.get("knowledge_layer") or {}
    dilemma = layer.get("complex_dilemma") if isinstance(layer.get("complex_dilemma"), dict) else {}
    word = daily.get("word_of_day") if isinstance(daily.get("word_of_day"), dict) else {}
    practice = daily.get("practice") if isinstance(daily.get("practice"), dict) else {}
    algo = [s for s in (dilemma.get("solving_algorithm") or []) if isinstance(s, dict)]
    vocab = _vocab_pairs(dilemma, word)

    return {
        "edition_date": _s(daily.get("edition_date")),
        "think_gate": _normalize_gate(raw.get("think_gate"), algo, vocab, word),
        "steelman": _normalize_steelman(raw.get("steelman"), dilemma, word),
        "vocab_transfer": _normalize_vocab(raw.get("vocab_transfer"), word, practice, vocab),
        "rubric": _normalize_rubric(raw.get("rubric"), word, dilemma),
    }


def learning_data_script(learning):
    """The single JSON blob js/learning.js reads."""
    payload = json.dumps(learning, ensure_ascii=False, separators=(",", ":"))
    payload = payload.replace("</", "<\\/")
    return f'<script type="application/json" id="ican-learning-data">{payload}</script>'


# ── rendering ────────────────────────────────────────────────────────────────


def gate_markup(gate):
    """Checkpoint attached to one Conundrum algorithm step (empty when open)."""
    if not isinstance(gate, dict) or gate.get("open"):
        return ""
    options = gate.get("options") or []
    if len(options) < 2:
        return ""
    buttons = []
    for index, opt in enumerate(options):
        note = ""
        if opt.get("note_en"):
            note = f'<span class="cd-gate-note">{spans(opt.get("note_en"), opt.get("note_kr"))}</span>'
        buttons.append(
            f'<button type="button" class="cd-gate-opt" data-correct="1" data-index="{index}">'
            f'<span class="cd-gate-key">{chr(65 + index)}</span>'
            f'<span class="cd-gate-opt-text">{spans(opt.get("en"), opt.get("kr"))}{note}</span>'
            f'</button>'
            if index == gate.get("answer")
            else f'<button type="button" class="cd-gate-opt" data-correct="0" data-index="{index}">'
            f'<span class="cd-gate-key">{chr(65 + index)}</span>'
            f'<span class="cd-gate-opt-text">{spans(opt.get("en"), opt.get("kr"))}{note}</span>'
            f'</button>'
        )
    return f'''
                        <div class="cd-gate" data-step="{_attr(gate.get("step"))}">
                            <div class="cd-gate-head">
                                <span class="cd-gate-tag">🔒 {spans("STEP " + _s(gate.get("step")) + " · THINK FIRST", "STEP " + _s(gate.get("step")) + " · 먼저 생각하기")}</span>
                                <span class="cd-gate-hint">{spans("Unlock the conclusion", "결론 잠금 해제")}</span>
                            </div>
                            <p class="cd-gate-q">{spans(gate.get("question_en"), gate.get("question_kr"))}</p>
                            <div class="cd-gate-opts">{"".join(buttons)}</div>
                            <p class="cd-gate-fb" data-ok-en="Correct — the conclusion is open now." data-ok-kr="정답입니다. 이제 결론이 열립니다." data-no-en="Not yet. Read the step's question again and try another option." data-no-kr="아직입니다. 이 단계의 질문을 다시 읽고 다른 답을 골라 보세요." hidden></p>
                        </div>'''


def render_steelman(learning):
    stances = ((learning or {}).get("steelman") or {}).get("stances") or []
    if len(stances) < 2:
        return ""
    stone = learning["steelman"]
    buttons = []
    for index, stance in enumerate(stances):
        buttons.append(
            f'<button type="button" class="sm-stance" data-stance="{_attr(stance.get("id"))}" data-index="{index}">'
            f'<span class="sm-stance-label">{spans(stance.get("label_en"), stance.get("label_kr"))}</span>'
            f'<span class="sm-stance-summary">{spans(stance.get("summary_en"), stance.get("summary_kr"))}</span>'
            f'</button>'
        )
    return f'''
                <div class="sm-block" id="steelman-block">
                    <div class="sm-head">
                        <div>
                            <span class="sm-kicker">⚔️ {spans("STEP 04-B · STEELMAN COUNTER", "STEP 04-B · 반대편 반격 방어전")}</span>
                            <h4 class="sm-title">{spans(stone.get("headline_en"), stone.get("headline_kr"))}</h4>
                            <p class="sm-lede">{spans(stone.get("prompt_en"), stone.get("prompt_kr"))}</p>
                        </div>
                        <span class="sm-badge">{spans("Pick a side first", "먼저 입장을 고르세요")}</span>
                    </div>
                    <div class="sm-stances">{"".join(buttons)}</div>
                    <div class="sm-body" hidden>
                        <div class="sm-attack">
                            <span class="sm-attack-tag">🥊 {spans("Their sharpest counter", "상대의 가장 날카로운 반론")}</span>
                            <p class="sm-attack-text" id="smAttackText"></p>
                        </div>
                        <div class="sm-frames-wrap">
                            <span class="sm-frames-label">{spans("Choose a rebuttal frame (one or two) and fill the blanks", "반박 프레임을 하나 또는 둘 골라 빈칸을 채우세요")}</span>
                            <div class="sm-frames" id="smFrames"></div>
                        </div>
                        <label class="sm-input-wrap">
                            <span class="sm-input-label">{spans("Your defence in one sentence", "한 문장 방어 논리")}</span>
                            <textarea class="sm-input" id="smInput" rows="2" placeholder="It is true that …, but … because …"></textarea>
                        </label>
                        <div class="sm-actions">
                            <button type="button" class="lb-btn lb-btn-primary" id="smSave">{spans("Lock my defence", "방어 논리 확정")}</button>
                            <span class="sm-saved" id="smSaved" hidden></span>
                        </div>
                    </div>
                    <p class="sm-empty" id="smEmpty">{spans("Pick the side you would defend at step 04. The attack appears right away.", "04단계에서 지킬 입장을 고르면 곧바로 반격이 나타납니다.")}</p>
                </div>'''


def render_vocab_transfer(learning):
    vt = (learning or {}).get("vocab_transfer") or {}
    word = _s(vt.get("word"))
    if not word:
        return ""
    s1 = vt.get("stage1") or {}
    s2 = vt.get("stage2") or {}
    s3 = vt.get("stage3") or {}

    slots = []
    for index, item in enumerate(s3.get("skeleton") or []):
        hint = item.get("hint_en") or ""
        slots.append(f'''
                            <div class="vt-slot" data-slot="{index}">
                                <span class="vt-slot-num">{index + 1:02d}</span>
                                <div class="vt-slot-body">
                                    <span class="vt-slot-label">{spans(item.get("label_en"), item.get("label_kr"))}</span>
                                    <span class="vt-slot-hint">{spans(hint, item.get("hint_kr"))}</span>
                                    <input type="text" class="vt-slot-input" data-slot="{index}" placeholder="…">
                                </div>
                            </div>''')

    return f'''
        <section class="vt-sec" id="vocab-transfer">
            <div class="vt-head">
                <div>
                    <span class="vt-kicker">🔁 {spans("VOCAB TRANSFER · 3 STAGES", "어휘 3단 전이 훈련 · 세 단계")}</span>
                    <h3 class="vt-title">{spans("One word, three places: the article, my life, the test", "단어 하나를 세 곳으로: 기사 속 · 내 삶 · 시험 실전")}</h3>
                    <p class="vt-lede">{spans("Knowing the meaning is stage zero. Move “" + word + "” into a sentence you own.", "뜻을 아는 것은 0단계입니다. ‘" + word + "’, 이 단어를 내 문장으로 옮겨 보세요.")}</p>
                </div>
                <span class="vt-badge">{spans("Today’s word · " + word, "오늘의 단어 · " + word)}</span>
            </div>
            <div class="vt-grid">
                <article class="vt-card vt-card-1">
                    <span class="vt-stage">STAGE 1 · {spans("In the article", "기사 속")}</span>
                    <p class="vt-prompt">{spans(s1.get("sentence_en"), s1.get("sentence_kr"))}</p>
                    <div class="vt-row">
                        <input type="text" class="vt-input" id="vtStage1" autocomplete="off" spellcheck="false" placeholder="{_attr(word)}">
                        <button type="button" class="lb-btn" id="vtStage1Check">{spans("Check", "확인")}</button>
                    </div>
                    <p class="vt-feedback" id="vtStage1Fb" hidden></p>
                    <p class="vt-explain" id="vtStage1Explain" hidden>{spans(s1.get("explain_en"), s1.get("explain_kr"))}</p>
                </article>
                <article class="vt-card vt-card-2">
                    <span class="vt-stage">STAGE 2 · {spans("In my life", "내 삶 속")}</span>
                    <p class="vt-prompt">{spans(s2.get("prompt_en"), s2.get("prompt_kr"))}</p>
                    <textarea class="vt-textarea" id="vtStage2" rows="2" placeholder="{_attr(s2.get('prompt_en'))}"></textarea>
                    <div class="vt-row vt-row-end">
                        <button type="button" class="lb-btn lb-btn-quiet" id="vtStage2Example">{spans("See a model line", "모범 문장 보기")}</button>
                        <span class="vt-count" id="vtStage2Count">0</span>
                    </div>
                    <p class="vt-explain" id="vtStage2Model" hidden>{spans(s2.get("example_en"), s2.get("example_kr"))}</p>
                </article>
                <article class="vt-card vt-card-3">
                    <span class="vt-stage">STAGE 3 · {spans("Test run · DET skeleton", "시험 실전 · DET 뼈대")}</span>
                    <p class="vt-prompt">{spans(s3.get("prompt_en"), s3.get("prompt_kr"))}</p>
                    <div class="vt-wordcard" id="vtWordCard" role="button" tabindex="0">
                        <span class="vt-wordcard-tag">{spans("Required card", "필수 카드")}</span>
                        <span class="vt-wordcard-word">{_esc(word)}</span>
                        <span class="vt-wordcard-hint">{spans("Tap to drop it into the focused line", "누르면 커서가 있는 줄에 들어갑니다")}</span>
                    </div>
                    <div class="vt-slots">{"".join(slots)}</div>
                    <p class="vt-model" id="vtModel" hidden>{spans(s3.get("example_en"), "DET 구조: 입장 → 이유(오늘의 단어) → 마무리")}</p>
                    <div class="vt-row vt-row-end">
                        <button type="button" class="lb-btn" id="vtStage3Check">{spans("Check my skeleton", "뼈대 점검")}</button>
                    </div>
                    <p class="vt-feedback" id="vtStage3Fb" hidden></p>
                </article>
            </div>
        </section>'''


def render_essay_lab(learning, daily):
    practice = (daily.get("practice") or {}) if isinstance(daily, dict) else {}
    word = (daily.get("word_of_day") or {}) if isinstance(daily, dict) else {}
    w = _s(word.get("word"))
    question_en = _s(practice.get("det_question_en"))
    question_kr = _s(practice.get("det_question_kr"))
    if not question_en:
        return ""
    rubric = (learning or {}).get("rubric") or {}
    points = rubric.get("points") or {}
    return f'''
            <article class="el-card" id="essay-lab">
                <div class="el-head">
                    <div>
                        <span class="el-kicker">🧪 {spans("3-SENTENCE LAB · INSTANT RUBRIC", "3문장 랩 · 즉시 루브릭")}</span>
                        <h3 class="el-title">{spans("Three sentences, then an honest check", "세 문장으로 쓰고, 바로 점검받기")}</h3>
                    </div>
                    <span class="el-word-chip">{spans("today’s word", "오늘의 단어")} · <b>{_esc(w)}</b></span>
                </div>
                <p class="el-question">{spans(question_en, question_kr)}</p>
                <div class="el-criteria">
                    <span class="el-criterion"><b>1</b> {spans("Use today’s word", "오늘의 단어 사용")} <em>{points.get("word", 40)}</em></span>
                    <span class="el-criterion"><b>2</b> {spans("Bring evidence or the counter-view", "근거 또는 반론 고려")} <em>{points.get("evidence", 35)}</em></span>
                    <span class="el-criterion"><b>3</b> {spans("Link the sentences (3 sentences)", "연결어 + 3문장")} <em>{points.get("linker", 25)}</em></span>
                </div>
                <textarea class="el-input" id="elEssay" rows="5" spellcheck="false" placeholder="Sentence 1 — my position. Sentence 2 — because … . Sentence 3 — however / therefore …"></textarea>
                <div class="el-actions">
                    <button type="button" class="lb-btn lb-btn-primary" id="elCheck">{spans("Check my 3 sentences", "3문장 점검하기")}</button>
                    <span class="el-meta" id="elMeta">{spans("0 words · 0 sentences", "0단어 · 0문장")}</span>
                </div>
                <div class="el-result" id="elResult" hidden>
                    <div class="el-score-row">
                        <span class="el-score" id="elScore">0</span>
                        <span class="el-grade" id="elGrade">–</span>
                        <span class="el-score-note">{spans("100-point rubric", "100점 루브릭")}</span>
                    </div>
                    <ul class="el-checks" id="elChecks"></ul>
                    <p class="el-feedback" id="elFeedback"></p>
                </div>
                <div class="el-teacher" id="elTeacher" hidden>
                    <div class="el-teacher-head">
                        <span class="el-teacher-tag">📤 {spans("Teacher card · one-tap copy", "선생님 제출 카드 · 원클릭 복사")}</span>
                        <button type="button" class="lb-btn lb-btn-primary" id="elCopy">{spans("Copy card", "카드 복사")}</button>
                    </div>
                    <pre class="el-teacher-body" id="elTeacherBody"></pre>
                </div>
            </article>'''


def build_learning_assets_note():
    """Marker so inject-direct.py keeps the four blocks together (documentation only)."""
    return ""
