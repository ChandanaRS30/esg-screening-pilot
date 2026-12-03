"""Exclusion-list screening driven by a declarative policy file.

Every issuer gets exactly one status:
  EXCLUDED      at least one rule is breached (reasons listed)
  NEEDS_REVIEW  a screening input is missing or a blocking data-quality issue
                exists; never cleared automatically (human oversight)
  ELIGIBLE      all rules evaluated and passed on clean data
"""
from __future__ import annotations

import operator as op

import pandas as pd
import yaml

OPS = {">": op.gt, ">=": op.ge, "<": op.lt, "<=": op.le, "==": op.eq}


def load_policy(path) -> dict:
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def screen(df: pd.DataFrame, policy: dict, issues: pd.DataFrame) -> pd.DataFrame:
    blocked = issues[issues["severity"] == "blocking"].groupby("issuer_id")["detail"].apply(list).to_dict()
    rows = []
    for _, r in df.drop_duplicates("issuer_id").iterrows():
        reasons, review = [], []
        for rule in policy["rules"]:
            value = r[rule["field"]]
            if pd.isna(value):
                continue
            if OPS[rule["operator"]](value, rule["threshold"]):
                reasons.append(f"{rule['id']}: {rule['reason']}")
        for field in policy.get("review_if_missing", []):
            if pd.isna(r[field]):
                review.append(f"missing {field}")
        review += [f"data quality: {d}" for d in blocked.get(r["issuer_id"], []) if not d.startswith("screening input")]

        if reasons:
            status = "EXCLUDED"   # a breach on available data is enough to exclude
        elif review:
            status = "NEEDS_REVIEW"
        else:
            status = "ELIGIBLE"
        rows.append({
            "issuer_id": r["issuer_id"], "issuer_name": r["issuer_name"], "sector": r["sector"],
            "portfolio_weight_pct": r["portfolio_weight_pct"], "status": status,
            "exclusion_reasons": "; ".join(reasons), "review_reasons": "; ".join(sorted(set(review))),
        })
    return pd.DataFrame(rows)
