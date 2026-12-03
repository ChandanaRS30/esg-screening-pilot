"""Extract ESG metrics from sustainability-report text, with evidence.

Two extractors share one interface:
  RuleExtractor  deterministic patterns (English and German), always available
  LLMExtractor   generative AI (Anthropic API) when ANTHROPIC_API_KEY is set

Responsible-AI design: an extracted value is only a *proposal*. It must carry
a verbatim evidence sentence from the source, the number in that sentence must
match the value, and every proposal goes to a human review queue. Nothing
extracted is written into the screening data automatically.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass

import httpx

METRICS = {
    "thermal_coal_revenue_pct": "Share of group revenue from thermal coal, in percent",
    "scope1_2_tco2e": "Combined Scope 1 and Scope 2 greenhouse-gas emissions, in tCO2e",
    "controversial_weapons": "Involvement in controversial weapons: yes or no",
}


@dataclass
class Proposal:
    issuer_id: str
    metric: str
    value: str
    evidence: str
    extractor: str
    confidence: float
    verified: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


def _sentences(text: str) -> list[str]:
    """Split into sentences without merging headings or separate lines."""
    out = []
    for line in text.splitlines():
        line = re.sub(r"\s+", " ", line).strip()
        if line:
            out += [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-ZÄÖÜ])", line) if s.strip()]
    return out


def _num(raw: str) -> float:
    """Parse '2,100,000', '3.900.000', '7,4' or '18.2' into a float."""
    s = raw.strip()
    if re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
        s = s.replace(".", "")
    elif re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", s):
        s = s.replace(",", "")
    else:
        s = s.replace(",", ".")
    return float(s)


def number_in(evidence: str, value: str) -> bool:
    """True if the evidence sentence contains the proposed value (format-tolerant)."""
    if value in ("yes", "no"):
        return True
    target = float(value)
    for raw in re.findall(r"\d[\d.,]*\d|\d", evidence):
        try:
            if abs(_num(raw) - target) < 1e-6:
                return True
        except ValueError:
            continue
    return False


class RuleExtractor:
    name = "rules"
    COAL = re.compile(r"(thermal coal|kraftwerkskohle).{0,80}?(\d+[.,]?\d*)\s?%", re.I)
    EMIS = re.compile(r"scope[- ]?1(?:[- ]|.{0,60}?scope[- ]?)(?:and |und )?2.{0,60}?(\d[\d.,]*\d)\s?t\s?co2e", re.I)
    TARGET = re.compile(r"\b(target|aim|goal|plan|ziel|bis 20\d\d|by 20\d\d)", re.I)
    WEAP_NO = re.compile(r"\bno involvement in controversial weapons\b|keine beteiligung an umstrittenen waffen", re.I)

    def extract(self, issuer_id: str, text: str) -> list[Proposal]:
        out = []
        for s in _sentences(text):
            if self.TARGET.search(s):
                continue  # targets and plans are not reported actuals
            if (m := self.COAL.search(s)):
                out.append(Proposal(issuer_id, "thermal_coal_revenue_pct", str(_num(m.group(2))), s, self.name, 0.9))
            if (m := self.EMIS.search(s)):
                out.append(Proposal(issuer_id, "scope1_2_tco2e", str(_num(m.group(1))), s, self.name, 0.85))
            if self.WEAP_NO.search(s):
                out.append(Proposal(issuer_id, "controversial_weapons", "no", s, self.name, 0.8))
        # keep the first proposal per metric
        seen, unique = set(), []
        for p in out:
            if p.metric not in seen:
                seen.add(p.metric)
                unique.append(p)
        return unique


def build_prompt(text: str) -> str:
    """Context engineering: the report text plus precise metric definitions, nothing else."""
    metrics = "\n".join(f"- {k}: {v}" for k, v in METRICS.items())
    return (
        "Extract these ESG metrics from the sustainability report below.\n"
        f"{metrics}\n\n"
        "Rules: only report a metric if the text states it; copy the supporting sentence "
        "word for word as evidence; never estimate.\n"
        'Answer with JSON only: {"proposals": [{"metric": "...", "value": "...", '
        '"evidence": "...", "confidence": 0.0-1.0}]}\n\n'
        f"REPORT:\n{text[:6000]}"
    )


class LLMExtractor:
    name = "llm"

    def __init__(self, api_key: str | None = None, model: str | None = None, http: httpx.Client | None = None):
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        self.model = model or os.environ.get("ESG_PILOT_MODEL", "claude-sonnet-5-5")
        self.http = http or httpx.Client(timeout=60)

    @property
    def available(self) -> bool:
        return bool(self.api_key)

    def extract(self, issuer_id: str, text: str) -> list[Proposal]:
        resp = self.http.post(
            "https://api.anthropic.com/v1/messages",
            headers={"x-api-key": self.api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
            json={"model": self.model, "max_tokens": 1024,
                  "messages": [{"role": "user", "content": build_prompt(text)}]},
        )
        resp.raise_for_status()
        raw = "".join(b.get("text", "") for b in resp.json()["content"])
        return parse_llm_output(issuer_id, raw)


def parse_llm_output(issuer_id: str, raw: str) -> list[Proposal]:
    match = re.search(r"\{.*\}", raw, re.S)
    if not match:
        return []
    data = json.loads(match.group(0))
    return [Proposal(issuer_id, p["metric"], str(p["value"]), p.get("evidence", ""), "llm",
                     float(p.get("confidence", 0.5))) for p in data.get("proposals", [])]


def verify(proposal: Proposal, source_text: str) -> Proposal:
    """Guardrail: evidence must be verbatim in the source and contain the value."""
    flat_src = re.sub(r"\s+", " ", source_text)
    ok = (proposal.metric in METRICS
          and proposal.evidence
          and re.sub(r"\s+", " ", proposal.evidence) in flat_src
          and number_in(proposal.evidence, proposal.value))
    proposal.verified = bool(ok)
    return proposal


def default_extractor():
    llm = LLMExtractor()
    return llm if llm.available else RuleExtractor()
