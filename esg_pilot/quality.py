"""Data quality checks for issuer-level ESG data.

Each check returns issue rows (issuer, check, field, detail, severity).
Severity "blocking" means the record must not be used for an automated
decision; "warning" means it can be used but should be looked at.
"""
from __future__ import annotations

from datetime import date

import pandas as pd

REQUIRED = ["issuer_id", "issuer_name", "sector", "data_as_of", "portfolio_weight_pct"]
PCT_FIELDS = ["thermal_coal_revenue_pct", "tobacco_revenue_pct", "portfolio_weight_pct"]
FLAG_FIELDS = ["controversial_weapons", "ungc_violation"]


def _issue(issuer, check, field, detail, severity):
    return {"issuer_id": issuer, "check": check, "field": field, "detail": detail, "severity": severity}


def run_checks(df: pd.DataFrame, as_of: date, max_age_days: int = 365) -> pd.DataFrame:
    issues = []

    # Completeness
    for field in REQUIRED:
        for _, row in df[df[field].isna()].iterrows():
            issues.append(_issue(row["issuer_id"], "completeness", field, "required value missing", "blocking"))
    for field in ["thermal_coal_revenue_pct", "controversial_weapons"]:
        for _, row in df[df[field].isna()].iterrows():
            issues.append(_issue(row["issuer_id"], "completeness", field, "screening input missing", "blocking"))

    # Uniqueness
    dupes = df[df.duplicated("issuer_id", keep="first")]
    for _, row in dupes.iterrows():
        issues.append(_issue(row["issuer_id"], "uniqueness", "issuer_id", "duplicate record", "blocking"))

    # Validity
    for field in PCT_FIELDS:
        bad = df[(df[field] < 0) | (df[field] > 100)]
        for _, row in bad.iterrows():
            issues.append(_issue(row["issuer_id"], "validity", field, f"{row[field]} outside 0-100", "blocking"))
    bad = df[(df["esg_score"] < 0) | (df["esg_score"] > 100)]
    for _, row in bad.iterrows():
        issues.append(_issue(row["issuer_id"], "validity", "esg_score", f"{row['esg_score']} outside 0-100", "warning"))
    bad = df[df["scope1_2_tco2e"] < 0]
    for _, row in bad.iterrows():
        issues.append(_issue(row["issuer_id"], "validity", "scope1_2_tco2e", f"negative emissions {row['scope1_2_tco2e']}", "blocking"))
    for field in FLAG_FIELDS:
        bad = df[df[field].notna() & ~df[field].isin(["yes", "no"])]
        for _, row in bad.iterrows():
            issues.append(_issue(row["issuer_id"], "validity", field, f"unexpected value {row[field]!r}", "blocking"))

    # Freshness
    ages = (pd.Timestamp(as_of) - pd.to_datetime(df["data_as_of"])).dt.days
    for idx in df.index[ages > max_age_days]:
        row = df.loc[idx]
        issues.append(_issue(row["issuer_id"], "freshness", "data_as_of", f"data is {int(ages[idx])} days old", "blocking"))

    # Consistency (portfolio level)
    total = df.drop_duplicates("issuer_id")["portfolio_weight_pct"].sum()
    if abs(total - 100) > 0.5:
        issues.append(_issue("PORTFOLIO", "consistency", "portfolio_weight_pct", f"weights sum to {total:.1f}%", "warning"))

    return pd.DataFrame(issues, columns=["issuer_id", "check", "field", "detail", "severity"])


def quality_score(df: pd.DataFrame, issues: pd.DataFrame) -> float:
    """Share of unique issuers without blocking issues."""
    issuers = df["issuer_id"].unique()
    blocked = set(issues.loc[issues["severity"] == "blocking", "issuer_id"])
    return round(sum(i not in blocked for i in issuers) / len(issuers), 3)
