"""End-to-end run: quality checks -> screening -> AI-assisted extraction ->
review queue -> Power BI-ready outputs, management summary and audit log."""
from __future__ import annotations

import json
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd

from .exclusions import load_policy, screen
from .extract import default_extractor, verify
from .quality import quality_score, run_checks


class AuditLog:
    def __init__(self, path: Path):
        self.path = path
        path.write_text("", encoding="utf-8")

    def record(self, event: str, **details) -> None:
        entry = {"ts": datetime.now(timezone.utc).isoformat(), "event": event, **details}
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, default=str) + "\n")


def carbon_intensity(df: pd.DataFrame) -> float:
    """Weighted average carbon intensity in tCO2e per EUR m revenue (valid rows only)."""
    d = df[(df["scope1_2_tco2e"] >= 0) & (df["revenue_eur_m"] > 0)].copy()
    d["intensity"] = d["scope1_2_tco2e"] / d["revenue_eur_m"]
    w = d["portfolio_weight_pct"]
    return round(float((d["intensity"] * w).sum() / w.sum()), 1) if w.sum() else 0.0


def run(data_dir: Path, out_dir: Path, extractor=None) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    audit = AuditLog(out_dir / "audit_log.jsonl")
    policy = load_policy(data_dir / "exclusion_policy.yaml")
    as_of = date.fromisoformat(policy["as_of"])

    df = pd.read_csv(data_dir / "issuers.csv")
    df["controversial_weapons"] = df["controversial_weapons"].where(df["controversial_weapons"].notna(), None)
    audit.record("loaded", issuers=int(df["issuer_id"].nunique()), rows=len(df), policy=policy["policy_name"])

    issues = run_checks(df, as_of, policy.get("max_data_age_days", 365))
    score = quality_score(df, issues)
    audit.record("quality_checked", issues=len(issues), quality_score=score)

    result = screen(df, policy, issues)
    audit.record("screened", **result["status"].value_counts().to_dict())

    # AI-assisted extraction only for issuers that need review; proposals never auto-applied.
    extractor = extractor or default_extractor()
    proposals = []
    for issuer_id in result.loc[result["status"] == "NEEDS_REVIEW", "issuer_id"]:
        report = data_dir / "reports" / f"{issuer_id}.txt"
        if not report.exists():
            continue
        text = report.read_text(encoding="utf-8")
        for p in extractor.extract(issuer_id, text):
            p = verify(p, text)
            proposals.append(p.to_dict())
            audit.record("proposal", **p.to_dict())
    review_queue = pd.DataFrame(proposals, columns=["issuer_id", "metric", "value", "evidence", "extractor", "confidence", "verified"])
    review_queue["review_status"] = "PENDING_HUMAN_REVIEW"

    # Power BI-ready outputs
    result.to_csv(out_dir / "fact_screening.csv", index=False)
    issues.to_csv(out_dir / "fact_quality_issues.csv", index=False)
    review_queue.to_csv(out_dir / "review_queue.csv", index=False)

    unique = df.drop_duplicates("issuer_id")
    eligible = unique[unique["issuer_id"].isin(result.loc[result["status"] == "ELIGIBLE", "issuer_id"])]
    excluded_weight = result.loc[result["status"] == "EXCLUDED", "portfolio_weight_pct"].sum()
    kpis = {
        "issuers_screened": int(len(result)),
        "excluded": int((result["status"] == "EXCLUDED").sum()),
        "needs_review": int((result["status"] == "NEEDS_REVIEW").sum()),
        "eligible": int((result["status"] == "ELIGIBLE").sum()),
        "excluded_weight_pct": round(float(excluded_weight), 1),
        "data_quality_score": score,
        "carbon_intensity_all": carbon_intensity(unique),
        "carbon_intensity_eligible": carbon_intensity(eligible),
        "ai_proposals": int(len(review_queue)),
        "ai_proposals_verified": int(review_queue["verified"].sum()) if len(review_queue) else 0,
    }
    pd.DataFrame([kpis]).to_csv(out_dir / "kpis.csv", index=False)
    (out_dir / "management_summary.md").write_text(summary_md(kpis, result, issues, policy), encoding="utf-8")
    audit.record("published", **kpis)
    return kpis


def summary_md(k: dict, result: pd.DataFrame, issues: pd.DataFrame, policy: dict) -> str:
    reasons = (result.loc[result["status"] == "EXCLUDED", "exclusion_reasons"]
               .str.split("; ").explode().str.split(":").str[0].value_counts())
    lines = [
        f"# Sustainability screening summary ({policy['as_of']})",
        "",
        f"**{k['excluded']} of {k['issuers_screened']} issuers are excluded ({k['excluded_weight_pct']}% of portfolio weight); "
        f"{k['needs_review']} need human review before any decision.**",
        "",
        "| KPI | Value |",
        "|---|---|",
        f"| Eligible issuers | {k['eligible']} |",
        f"| Excluded issuers | {k['excluded']} |",
        f"| Needs human review | {k['needs_review']} |",
        f"| Data quality score (issuers without blocking issues) | {k['data_quality_score']:.0%} |",
        f"| Carbon intensity, all holdings (tCO2e / EUR m) | {k['carbon_intensity_all']} |",
        f"| Carbon intensity, eligible holdings (tCO2e / EUR m) | {k['carbon_intensity_eligible']} |",
        f"| AI-extracted proposals (verified evidence) | {k['ai_proposals']} ({k['ai_proposals_verified']}) |",
        "",
        "## Exclusions by rule",
        "",
        "| Rule | Issuers |",
        "|---|---|",
        *[f"| {rule} | {n} |" for rule, n in reasons.items()],
        "",
        "## Data quality issues by check",
        "",
        "| Check | Issues |",
        "|---|---|",
        *[f"| {c} | {n} |" for c, n in issues["check"].value_counts().items()],
        "",
        "## Recommendation",
        "",
        "Resolve the review queue (AI proposals with evidence) and the blocking data issues before the next "
        "reporting cut-off; no excluded or unreviewed issuer should be included in sustainability disclosures.",
        "",
        f"_Policy: {policy['policy_name']}. Sample data is fictitious._",
    ]
    return "\n".join(lines) + "\n"
