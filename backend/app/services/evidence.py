"""Versioned, strict ingestion contract and transparent diagnostics.
Metrics are reported conversion value, not assumed business revenue.
"""
import hashlib
import json
import math
from collections import defaultdict
from datetime import date
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

SCHEMA = "atom-ads-evidence/1"
PLATFORMS = ("google_ads", "meta_ads", "tiktok_ads", "linkedin_ads", "microsoft_ads",
             "reddit_ads", "pinterest_ads", "snapchat_ads", "youtube_ads",
             "amazon_ads", "apple_ads", "x_ads")
Metric = Annotated[float, Field(ge=0, le=1e15)]
Text = Annotated[str, Field(min_length=1, max_length=300)]
KEYS = ("impressions", "clicks", "spend", "conversions", "conversion_value")


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, str_strip_whitespace=True)


class DailyRow(Contract):
    day: date
    campaign_id: Text
    campaign_name: Text
    impressions: Metric
    clicks: Metric
    spend: Metric
    conversions: Metric | None = None
    conversion_value: Metric | None = None
    status: Literal["active", "paused", "other", "unknown"] = "unknown"


class Totals(Contract):
    impressions: Metric
    clicks: Metric
    spend: Metric
    conversions: Metric | None = None
    conversion_value: Metric | None = None


class DatasetInput(Contract):
    provider: Text
    account_id: Text
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    attribution: Text
    start_date: date
    end_date: date
    rows: list[DailyRow] = Field(min_length=1, max_length=10000)
    declared_totals: Totals | None = None

    @model_validator(mode="after")
    def integrity(self):
        if self.provider not in PLATFORMS:
            raise ValueError("Unsupported advertising platform")
        if self.start_date > self.end_date or self.end_date >= date.today():
            raise ValueError("Use a completed reporting period")
        if (self.end_date - self.start_date).days > 365:
            raise ValueError("Reporting period cannot exceed 366 days")
        seen = set()
        for row in self.rows:
            key = (row.campaign_id, row.day)
            if key in seen:
                raise ValueError("Duplicate campaign/day row")
            seen.add(key)
            if not self.start_date <= row.day <= self.end_date:
                raise ValueError("Row outside reporting period")
        if self.declared_totals:
            totals = total_metrics(self.rows)
            for k in KEYS:
                expected, actual = getattr(self.declared_totals, k), totals[k]
                if expected is None:
                    continue
                if actual is None or abs(expected - actual) > max(0.01, abs(expected) * 0.005):
                    raise ValueError("Declared total does not reconcile: " + k)
        return self


def total_metrics(rows):
    return {k: (math.fsum(getattr(r, k) for r in rows)
                if rows and all(getattr(r, k) is not None for r in rows) else None) for k in KEYS}


def quotient(a, b, scale=1):
    return round(a / b * scale, 6) if a is not None and b is not None and b > 0 else None


def canonical_payload(data):
    result = data.model_dump(mode="json")
    result["rows"].sort(key=lambda r: (r["campaign_id"], r["day"]))
    return result


def fingerprint(data, source):
    canonical = json.dumps({"schema": SCHEMA, "source": source, "data": canonical_payload(data)},
                           sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


class AuditTargets(Contract):
    target_roas: float | None = Field(default=None, gt=0, le=1000)
    target_cpa: float | None = Field(default=None, gt=0, le=1e9)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    minimum_spend: float = Field(default=0, ge=0, le=1e9)
    minimum_conversions: int = Field(default=20, ge=1, le=10000)
    minimum_observed_days: int = Field(default=7, ge=1, le=366)

    @model_validator(mode="after")
    def currency_required(self):
        if self.target_cpa is not None and self.currency is None:
            raise ValueError("CPA requires an explicit currency")
        return self


def diagnostics(data, targets, *, source):
    if targets.target_cpa is not None and targets.currency != data.currency:
        raise ValueError("CPA target currency differs from dataset currency")
    grouped = defaultdict(list)
    for row in data.rows:
        grouped[row.campaign_id].append(row)
    findings = []
    for campaign_id, rows in sorted(grouped.items()):
        totals = total_metrics(rows)
        metrics = {**totals, "roas": quotient(totals["conversion_value"], totals["spend"]),
                   "cpa": quotient(totals["spend"], totals["conversions"]),
                   "ctr_pct": quotient(totals["clicks"], totals["impressions"], 100)}
        days = len({r.day for r in rows})
        sufficient = (days >= targets.minimum_observed_days and totals["spend"] > 0
                      and totals["spend"] >= targets.minimum_spend)
        evidence = {"campaign_id": campaign_id, "campaign_name": sorted(rows, key=lambda r:r.day)[-1].campaign_name,
                    "observed_days": days, "period_start": data.start_date.isoformat(),
                    "period_end": data.end_date.isoformat(), "currency": data.currency,
                    "attribution": data.attribution, "metrics": metrics,
                    "latest_reported_status": sorted(rows, key=lambda r:r.day)[-1].status}
        for check, target, actual, direction in (
            ("roas", targets.target_roas, metrics["roas"], "minimum"),
            ("cpa", targets.target_cpa, metrics["cpa"], "maximum"),
        ):
            if target is None:
                state, reason = "not_applicable", "No target supplied"
            elif (not sufficient or actual is None or totals["conversions"] is None
                  or totals["conversions"] < targets.minimum_conversions):
                state, reason = "unknown", "Insufficient observed days, spend or conversion evidence"
            else:
                failed = actual < target if direction == "minimum" else actual > target
                state, reason = ("fail", "Reported performance outside target; investigate") if failed else ("pass", "Reported performance within target")
            findings.append({"check": check, "state": state, "reason": reason,
                             "target": target, "direction": direction, "evidence": evidence,
                             "action": "review_only" if state == "fail" else "none"})
        state = "unknown" if not sufficient or totals["conversions"] is None else (
            "fail" if totals["conversions"] == 0 and totals["spend"] > 0 else "pass")
        findings.append({"check": "zero_recorded_conversions", "state": state,
                         "reason": {"unknown": "Insufficient evidence", "fail": "Recorded spend without conversions; verify tracking and lag", "pass": "No zero-conversion finding"}[state],
                         "evidence": evidence, "action": "review_only" if state == "fail" else "none"})
    applicable = [r for r in findings if r["state"] != "not_applicable"]
    covered = [r for r in applicable if r["state"] in ("pass", "fail")]
    return {"schema": SCHEMA, "fingerprint": fingerprint(data, source), "source": source,
            "reconciliation": "declared_totals_matched" if data.declared_totals else "no_independent_totals",
            "period": [data.start_date.isoformat(), data.end_date.isoformat()],
            "provider": data.provider, "account_id": data.account_id, "currency": data.currency,
            "attribution": data.attribution, "row_count": len(data.rows), "totals": total_metrics(data.rows),
            "coverage": {"applicable_checks": len(applicable), "evaluated_checks": len(covered),
                         "fraction": quotient(len(covered), len(applicable))},
            "findings": findings, "targets": targets.model_dump(),
            "limitations": ["Reported conversions and values may differ from causal business outcomes.",
                            "Missing daily rows are not inferred to be zero.",
                            "No spend changes or forecasts are authorised by this analysis."]}
