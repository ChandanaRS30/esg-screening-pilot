"""Run the pilot: python -m esg_pilot [--data data] [--out output]"""
from __future__ import annotations

import argparse
from pathlib import Path

from .extract import RuleExtractor, default_extractor
from .pipeline import run

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    ap = argparse.ArgumentParser(description="ESG screening pilot")
    ap.add_argument("--data", default=str(ROOT / "data"))
    ap.add_argument("--out", default=str(ROOT / "output"))
    ap.add_argument("--rules-only", action="store_true", help="use the rule-based extractor even if an API key is set")
    args = ap.parse_args()

    extractor = RuleExtractor() if args.rules_only else default_extractor()
    kpis = run(Path(args.data), Path(args.out), extractor)
    print(f"Extractor: {extractor.name}")
    for k, v in kpis.items():
        print(f"  {k:<28} {v}")
    print(f"\nOutputs in {args.out}: fact_screening.csv, fact_quality_issues.csv, review_queue.csv, kpis.csv, "
          "management_summary.md, audit_log.jsonl")


if __name__ == "__main__":
    main()
