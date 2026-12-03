# ESG Screening Pilot

**Sustainability data quality, exclusion-list screening and AI-assisted ESG data extraction, with human oversight built in.**

The pilot covers the daily work of a sustainability team at an asset manager:
1. **Check** issuer-level ESG data for quality problems.
2. **Screen** holdings against an exclusion policy.
3. **Fill data gaps** with AI-extracted figures from sustainability reports, as **proposals with evidence** that a person reviews, never as automatic decisions.
4. **Publish** Power BI-ready tables, a management summary and an audit log.

```
$ python -m esg_pilot
  issuers_screened             22
  excluded                     5
  needs_review                 6
  eligible                     11
  excluded_weight_pct          10.0
  data_quality_score           0.727
  carbon_intensity_all         166.5
  carbon_intensity_eligible    62.8
  ai_proposals                 6
  ai_proposals_verified        6
```

## How it works

```mermaid
flowchart LR
    D[(Issuer ESG data)] --> Q[Data quality checks<br/>completeness, validity,<br/>uniqueness, freshness]
    P[Exclusion policy<br/>YAML] --> S
    Q --> S{Screening}
    S -->|rule breached| X[EXCLUDED]
    S -->|data missing or<br/>blocking issue| R[NEEDS_REVIEW]
    S -->|all rules pass| E[ELIGIBLE]
    R --> A[AI extraction from<br/>sustainability reports]
    A --> V{Evidence check<br/>verbatim + value match}
    V --> H[Human review queue]
    X & R & E --> O[Power BI tables<br/>management summary<br/>audit log]
```

| Step | File | What it does |
|---|---|---|
| Data quality | `esg_pilot/quality.py` | Finds missing, duplicate, out-of-range and stale records; scores data quality |
| Exclusion screening | `esg_pilot/exclusions.py` | Applies a declarative policy (thermal coal, tobacco, controversial weapons, UN Global Compact); missing inputs go to review, never auto-cleared |
| AI-assisted extraction | `esg_pilot/extract.py` | Pulls thermal coal share, Scope 1+2 emissions and weapons involvement from report text (English and German); LLM version via the Anthropic API, rule-based fallback |
| Guardrail | `verify()` | A proposal counts only if its evidence sentence appears word for word in the source and contains the proposed number |
| Outputs | `esg_pilot/pipeline.py` | `fact_screening.csv`, `fact_quality_issues.csv`, `review_queue.csv`, `kpis.csv`, `management_summary.md`, `audit_log.jsonl` |

## Quickstart

```bash
pip install -r requirements.txt
python -m esg_pilot              # run on the sample portfolio, outputs in ./output
python -m pytest -q              # 8 tests
python eval/run_eval.py          # extraction evaluation
```

Optional: `export ANTHROPIC_API_KEY=...` to use the LLM extractor (add `--rules-only` to force the rule-based one).

## Controls and human oversight

- **No silent decisions:** an issuer with missing screening data or a blocking data-quality issue is `NEEDS_REVIEW`, never `ELIGIBLE`.
- **AI proposes, people decide:** every extracted value lands in `review_queue.csv` as `PENDING_HUMAN_REVIEW` with its evidence sentence; nothing is written back into the data automatically.
- **Evidence check:** proposals whose evidence isn't verbatim in the source, or doesn't contain the value, are marked unverified.
- **Targets aren't actuals:** sentences about targets and plans ("by 2030") are ignored.
- **Audit trail:** each step (load, checks, screening, every AI proposal, publication) is logged with a timestamp.

## Evaluation

`eval/extraction_cases.json` has 12 labelled snippets, including traps: prior-year values, metallurgical vs. thermal coal, Scope 3 only, and 2030 targets.

| Extractor | Precision | Recall | False facts* |
|---|---|---|---|
| Rule-based, first version | 90% | 90% | 1 (read a 2030 target as an actual) |
| Rule-based, current | 100% | 100% | 0 |
| LLM | run with `ANTHROPIC_API_KEY` | | |

\*False facts are wrong values that passed the evidence check: the errors most likely to slip through review.

12 cases are a smoke test, not proof of accuracy. Real use needs a larger labelled set from actual reports.

## Power BI

Load the CSVs from `output/` as tables. Suggested report:
- **Card visuals** from `kpis.csv`: excluded weight, data quality score, carbon intensity (all vs. eligible)
- **Bar chart:** `fact_screening` count by `status`, and exclusions by rule
- **Table:** `review_queue` with evidence, for the reviewers' daily worklist
- **Matrix:** `fact_quality_issues` by `check` and `severity`

## Scaling to Databricks

The logic uses pandas and plain functions, so it ports directly to a Databricks notebook or job: read issuer data from Delta tables, run the checks per batch with Spark, and write the output tables back to Delta for Power BI. The policy file and the review queue stay the same.

## Disclaimer

All companies, figures and the exclusion policy are **fictitious and illustrative**. Thresholds don't represent any real firm's policy.
