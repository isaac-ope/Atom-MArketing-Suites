"""Read-only campaign diagnostics; no provider mutations or invented forecasts."""
import math

VERSION = "campaign-audit-v1"
METRICS = ("impressions", "clicks", "conversions", "spend", "revenue")


def safe_number(value):
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if math.isfinite(result) and result >= 0 else None


def ratio(numerator, denominator, scale=1):
    if numerator is None or denominator is None or denominator == 0:
        return None
    result = numerator / denominator * scale
    return round(result, 6) if math.isfinite(result) else None


def evaluate(campaigns, *, target_roas=None, target_cpa=None,
             currency=None, min_conversions=20, source="workspace_unverified"):
    """Evaluate stored counters; periods and attribution are unknown."""
    results, findings = [], []
    for campaign in campaigns:
        values = {key: safe_number(getattr(campaign, key, None)) for key in METRICS}
        spend, conversions = values["spend"], values["conversions"]
        code = (campaign.budget_currency or "").upper()
        evidence = {
            "campaign_id": campaign.id, "platform": campaign.platform,
            "currency": code, **values,
            "roas": ratio(values["revenue"], spend),
            "cpa": ratio(spend, conversions),
            "ctr_pct": ratio(values["clicks"], values["impressions"], 100),
            "cpc": ratio(spend, values["clicks"]),
            "conversion_rate_pct": ratio(conversions, values["clicks"], 100),
            "source": source, "measurement_period": None,
        }
        results.append({"name": campaign.name, "status": campaign.status, **evidence})
        if campaign.status != "active":
            continue

        def add(kind, reason):
            findings.append({"campaign_id": campaign.id, "kind": kind,
                             "reason": reason, "evidence": dict(evidence),
                             "action": "manual_review"})

        if any(value is None for value in values.values()):
            add("invalid_metrics", "Some stored metrics are missing or invalid; reconcile the source before optimisation.")
            continue
        if values["clicks"] > values["impressions"]:
            add("inconsistent_counters", "Clicks exceed impressions; confirm reporting definitions and time windows.")
            continue
        if spend > 0 and conversions == 0:
            add("zero_recorded_conversions", "Spend is recorded but no conversions are recorded. Verify attribution and tracking before changing spend.")
            continue
        if conversions < min_conversions:
            continue
        if target_roas is not None and evidence["roas"] is not None and evidence["roas"] < target_roas:
            add("roas_below_target", f"Recorded ROAS is below your {target_roas:g}x target. Confirm attribution and reporting period, then review the campaign.")
            findings[-1]["evidence"]["target_roas"] = target_roas
        if (target_cpa is not None and code == currency and evidence["cpa"] is not None
                and evidence["cpa"] > target_cpa):
            add("cpa_above_target", f"Recorded CPA exceeds your {currency} {target_cpa:g} target. Confirm attribution and reporting period, then review the campaign.")
            findings[-1]["evidence"]["target_cpa"] = target_cpa
    return {"version": VERSION, "source": source, "campaigns": results, "findings": findings,
            "limitations": ["Stored counters have no verified reporting period or provider provenance.",
                            "Attribution and conversion definitions are unverified.",
                            "No financial changes, causal forecasts or cross-currency totals are generated."]}


def context_summary(report):
    campaigns = report["campaigns"]
    return {"source": report["source"], "campaign_count": len(campaigns),
            "active_campaign_count": sum(c["status"] == "active" for c in campaigns),
            "included_campaigns": campaigns[:50], "omitted_campaigns": max(0, len(campaigns) - 50),
            "findings": report["findings"][:50], "limitations": report["limitations"]}


def deterministic_reply(report):
    campaigns = report["campaigns"]
    if not campaigns:
        return "No stored campaigns are available in this organisation. Connect and verify a provider before analysis."
    lines = [f"Source: {report['source']}. {len(campaigns)} stored campaigns, "
             f"{sum(c['status'] == 'active' for c in campaigns)} active.",
             "Stored counters have no verified measurement period or provider provenance."]
    for c in campaigns[:12]:
        roas = f"{c['roas']:.2f}x" if c['roas'] is not None else "unavailable"
        cpa = f"{c['currency']} {c['cpa']:.2f}" if c['cpa'] is not None else "unavailable"
        lines.append(f"- {c['name']} ({c['platform']}, {c['status']}): ROAS {roas}; CPA {cpa}.")
    if len(campaigns) > 12:
        lines.append(f"{len(campaigns)-12} additional campaigns are available through the audit endpoint.")
    lines.append("Run a campaign audit with your own ROAS or CPA target for review recommendations. No advertising actions were executed.")
    return "\n".join(lines)
