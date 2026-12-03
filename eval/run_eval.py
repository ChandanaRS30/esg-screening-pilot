"""Evaluate ESG metric extraction on labelled snippets.

Metrics:
  precision   correct proposals / all proposals
  recall      correct proposals / expected values
  false facts wrong proposals that passed the evidence check, i.e. errors that
              would reach a reviewer looking verified (the number to drive to 0)

Usage: python eval/run_eval.py   (rule extractor; LLM too if ANTHROPIC_API_KEY is set)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from esg_pilot.extract import LLMExtractor, RuleExtractor, verify  # noqa: E402

CASES = json.loads((Path(__file__).parent / "extraction_cases.json").read_text(encoding="utf-8"))


def same(a: str, b: str) -> bool:
    try:
        return abs(float(a) - float(b)) < 1e-6
    except ValueError:
        return a == b


def evaluate(extractor) -> dict:
    tp = fp = expected = false_facts = 0
    misses = []
    for case in CASES:
        expected += len(case["expected"])
        props = [verify(p, case["text"]) for p in extractor.extract(case["id"], case["text"])]
        for p in props:
            want = case["expected"].get(p.metric)
            if want is not None and same(p.value, want):
                tp += 1
            else:
                fp += 1
                false_facts += int(p.verified)
                misses.append(f"{case['id']}: unexpected {p.metric}={p.value}")
        found = {p.metric for p in props}
        misses += [f"{case['id']}: missed {m}" for m in case["expected"] if m not in found]
    return {
        "extractor": extractor.name,
        "precision": tp / (tp + fp) if tp + fp else 1.0,
        "recall": tp / expected if expected else 1.0,
        "false_facts": false_facts,
        "misses": misses,
    }


def main() -> None:
    extractors = [RuleExtractor()]
    if LLMExtractor().available:
        extractors.append(LLMExtractor())
    for ex in extractors:
        r = evaluate(ex)
        print(f"== {r['extractor']} ==  precision {r['precision']:.0%}  recall {r['recall']:.0%}  "
              f"false facts {r['false_facts']}  ({len(CASES)} cases)")
        for m in r["misses"]:
            print("   -", m)


if __name__ == "__main__":
    main()
