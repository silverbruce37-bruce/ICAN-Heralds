#!/usr/bin/env python3
"""ICAN Heralds — fill and verify `learning_boost` in a daily edition.

    python3 scripts/learning-boost.py --date 2026-12-15   # fill gaps, then verify
    python3 scripts/learning-boost.py --check --date ...  # verify only, exit 1 on gaps

The daily prompt asks the model for `learning_boost` (Think-First Gate, Steelman
Counter, Vocab Transfer, Essay rubric). Models do not always return every field,
and editions written before the fields existed never have them — this script
derives whatever is missing from the edition's own Conundrum, word and practice
data so that the build and the four features always work.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from learning_block import normalize_learning  # noqa: E402


def report(daily, normalized):
    gates = (normalized.get("think_gate") or {}).get("steps") or []
    closed = [g for g in gates if not g.get("open")]
    stances = (normalized.get("steelman") or {}).get("stances") or []
    vt = normalized.get("vocab_transfer") or {}
    rubric = normalized.get("rubric") or {}
    print(f"  Think-First Gate : {len(closed)}/{len(gates)} steps gated")
    print(f"  Steelman Counter : {len(stances)} stances, "
          f"{sum(len(s.get('frames') or []) for s in stances)} rebuttal frames")
    print(f"  Vocab Transfer   : stage1={'ok' if vt.get('stage1', {}).get('sentence_en') else 'missing'} "
          f"stage2={'ok' if vt.get('stage2', {}).get('prompt_en') else 'missing'} "
          f"stage3={len(vt.get('stage3', {}).get('skeleton') or [])} slots")
    print(f"  Essay rubric     : {len(rubric.get('word_forms') or [])} word forms, "
          f"{len(rubric.get('evidence_words') or [])} evidence words, "
          f"{len(rubric.get('linkers') or [])} linkers")
    problems = []
    if not closed:
        problems.append("no gated step")
    if len(stances) < 2:
        problems.append("fewer than 2 stances")
    if not vt.get("stage1", {}).get("sentence_en"):
        problems.append("stage1 sentence missing")
    if not rubric.get("word_forms"):
        problems.append("word forms missing")
    return problems


def main():
    apr = argparse.ArgumentParser()
    apr.add_argument("--date", default="")
    apr.add_argument("--check", action="store_true", help="verify only; never write")
    args = apr.parse_args()

    if args.date:
        path = Path(f"data/daily-{args.date}.json")
    else:
        files = sorted(Path("data").glob("daily-*.json"))
        if not files:
            print("ERROR: no daily JSON found", file=sys.stderr)
            return 1
        path = files[-1]

    if not path.exists():
        print(f"ERROR: {path} not found", file=sys.stderr)
        return 1

    daily = json.loads(path.read_text(encoding="utf-8"))
    normalized = normalize_learning(daily)
    print(f"  Edition: {path}")
    problems = report(daily, normalized)

    if args.check:
        if problems:
            print("CHECK FAILED: " + ", ".join(problems), file=sys.stderr)
            return 1
        print("CHECK OK")
        return 0

    daily["learning_boost"] = normalized
    path.write_text(json.dumps(daily, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"  learning_boost written to {path}")
    if problems:
        print("  NOTE: " + ", ".join(problems), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
