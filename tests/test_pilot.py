from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from esg_pilot.exclusions import load_policy, screen
from esg_pilot.extract import Proposal, RuleExtractor, number_in, parse_llm_output, verify
from esg_pilot.pipeline import run
from esg_pilot.quality import quality_score, run_checks

DATA = Path(__file__).resolve().parent.parent / "data"


@pytest.fixture
def df():
    return pd.read_csv(DATA / "issuers.csv")


@pytest.fixture
def policy():
    return load_policy(DATA / "exclusion_policy.yaml")


def test_quality_checks_find_each_planted_problem(df, policy):
    issues = run_checks(df, date.fromisoformat(policy["as_of"]))
    found = set(zip(issues["issuer_id"], issues["check"]))
    assert ("ISS009", "uniqueness") in found       # duplicate record
    assert ("ISS020", "validity") in found         # negative emissions
    assert ("ISS019", "validity") in found         # ESG score 140
    assert ("ISS018", "freshness") in found        # stale data
    assert ("ISS010", "completeness") in found     # missing coal share
    assert quality_score(df, issues) < 1


def test_screening_statuses(df, policy):
    issues = run_checks(df, date.fromisoformat(policy["as_of"]))
    status = screen(df, policy, issues).set_index("issuer_id")["status"]
    assert status["ISS002"] == "EXCLUDED"           # coal 34.5% > 10%
    assert status["ISS016"] == "EXCLUDED"           # coal 12.5% > 10%
    assert status["ISS013"] == "ELIGIBLE"           # coal 6% is below the threshold
    assert status["ISS003"] == "EXCLUDED"           # tobacco
    assert status["ISS004"] == "EXCLUDED"           # controversial weapons
    assert status["ISS007"] == "EXCLUDED"           # UNGC
    assert status["ISS010"] == "NEEDS_REVIEW"       # missing data is never auto-cleared
    assert status["ISS011"] == "NEEDS_REVIEW"
    assert status["ISS020"] == "NEEDS_REVIEW"       # blocking data-quality issue


def test_rule_extractor_english_and_german():
    ex = RuleExtractor()
    en = {p.metric: p.value for p in ex.extract("X", (DATA / "reports" / "ISS010.txt").read_text())}
    de = {p.metric: p.value for p in ex.extract("Y", (DATA / "reports" / "ISS022.txt").read_text())}
    assert en["thermal_coal_revenue_pct"] == "18.2"
    assert en["scope1_2_tco2e"] == "2100000.0"
    assert de["thermal_coal_revenue_pct"] == "7.4"
    assert de["scope1_2_tco2e"] == "3900000.0"


def test_targets_are_not_read_as_actuals():
    assert RuleExtractor().extract("Z", "We target a thermal coal revenue share of 0% by 2030.") == []


def test_guardrail_rejects_invented_evidence():
    text = "Thermal coal accounted for 18.2% of group revenue."
    invented = Proposal("X", "thermal_coal_revenue_pct", "18.2", "Coal was 18.2% of sales.", "llm", 0.9)
    wrong_number = Proposal("X", "thermal_coal_revenue_pct", "21", text, "llm", 0.9)
    good = Proposal("X", "thermal_coal_revenue_pct", "18.2", text, "llm", 0.9)
    assert verify(invented, text).verified is False
    assert verify(wrong_number, text).verified is False
    assert verify(good, text).verified is True


def test_number_matching_handles_formats():
    assert number_in("emissions of 2,100,000 tCO2e", "2100000")
    assert number_in("Emissionen: 3.900.000 t CO2e", "3900000")
    assert number_in("lag bei 7,4 %", "7.4")


def test_parse_llm_output():
    raw = 'Sure: {"proposals": [{"metric": "scope1_2_tco2e", "value": 97000, "evidence": "x", "confidence": 0.7}]}'
    p = parse_llm_output("ISS011", raw)[0]
    assert (p.metric, p.value, p.extractor) == ("scope1_2_tco2e", "97000", "llm")


def test_end_to_end_outputs(tmp_path):
    kpis = run(DATA, tmp_path, RuleExtractor())
    for f in ["fact_screening.csv", "fact_quality_issues.csv", "review_queue.csv", "kpis.csv",
              "management_summary.md", "audit_log.jsonl"]:
        assert (tmp_path / f).exists()
    queue = pd.read_csv(tmp_path / "review_queue.csv")
    assert (queue["review_status"] == "PENDING_HUMAN_REVIEW").all()   # AI never decides alone
    assert kpis["excluded"] == 5 and kpis["needs_review"] == 6
    assert kpis["carbon_intensity_eligible"] < kpis["carbon_intensity_all"]
