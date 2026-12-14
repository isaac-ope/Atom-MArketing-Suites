"""Constrained budget planning from supplied incremental response curves.
This does not fit an MMM, infer causality, or submit platform mutations.
"""
from math import sqrt, isfinite
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, str_strip_whitespace=True)


class CurvePoint(Contract):
    spend_minor: int = Field(ge=0, le=10**12)
    expected_incremental_value_minor: float = Field(ge=0, le=1e15)
    lower_incremental_value_minor: float = Field(ge=0, le=1e15)

    @model_validator(mode="after")
    def interval(self):
        if self.lower_incremental_value_minor > self.expected_incremental_value_minor:
            raise ValueError("Lower bound exceeds expected value")
        return self


class ChannelCurve(Contract):
    channel: str = Field(min_length=1, max_length=120)
    baseline_spend_minor: int = Field(ge=0, le=10**12)
    min_spend_minor: int = Field(ge=0, le=10**12)
    max_spend_minor: int = Field(ge=0, le=10**12)
    points: list[CurvePoint] = Field(min_length=2, max_length=200)

    @model_validator(mode="after")
    def validate_points(self):
        spends = [p.spend_minor for p in self.points]
        if spends != sorted(set(spends)):
            raise ValueError("Curve spend points must be unique and increasing")
        if not self.min_spend_minor <= self.baseline_spend_minor <= self.max_spend_minor:
            raise ValueError("Baseline must be within channel bounds")
        if self.min_spend_minor < spends[0] or self.max_spend_minor > spends[-1]:
            raise ValueError("Budget bounds cannot extrapolate outside observed curve")
        if self.baseline_spend_minor not in spends:
            raise ValueError("Baseline must be an explicit curve point")
        if any(b.expected_incremental_value_minor < a.expected_incremental_value_minor or
               b.lower_incremental_value_minor < a.lower_incremental_value_minor for a,b in zip(self.points,self.points[1:])):
            raise ValueError("Non-monotonic response curve; review model diagnostics")
        return self


class BudgetRequest(Contract):
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    total_budget_minor: int = Field(gt=0, le=10**12)
    quantum_minor: int = Field(gt=0, le=10**12)
    evidence_reference: str = Field(min_length=3,max_length=1000)
    method: Literal["meridian_export", "robyn_export", "randomized_experiment", "external_calibrated_model"]
    confidence_level: float = Field(gt=0.5, lt=1)
    horizon_days: int = Field(ge=1,le=365)
    channels: list[ChannelCurve] = Field(min_length=2,max_length=20)

    @model_validator(mode="after")
    def coherent(self):
        if len({c.channel for c in self.channels}) != len(self.channels):
            raise ValueError("Duplicate channel")
        if self.total_budget_minor % self.quantum_minor or self.total_budget_minor // self.quantum_minor > 1500:
            raise ValueError("Total must be a multiple of quantum; at most 1500 allocation units")
        if sum(c.baseline_spend_minor for c in self.channels) != self.total_budget_minor:
            raise ValueError("Baseline must reconcile to the fixed total budget")
        if not sum(c.min_spend_minor for c in self.channels) <= self.total_budget_minor <= sum(c.max_spend_minor for c in self.channels):
            raise ValueError("Infeasible channel constraints")
        for c in self.channels:
            for p in c.points:
                if p.spend_minor % self.quantum_minor:
                    raise ValueError("Curve spend points must align to the allocation quantum")
        return self


def optimize_budget(body: BudgetRequest):
    """Exact discrete DP; only explicit points, no extrapolation or invented curve."""
    target = body.total_budget_minor // body.quantum_minor
    # state: total units -> (lower value, expected value, selected indices)
    states = {0: (0.0, 0.0, ())}
    for ch in body.channels:
        choices = [(i, p) for i,p in enumerate(ch.points)
                   if ch.min_spend_minor <= p.spend_minor <= ch.max_spend_minor]
        next_states = {}
        for used, (lower, expected, selected) in states.items():
            for i,p in choices:
                new = used + p.spend_minor // body.quantum_minor
                if new > target:
                    continue
                candidate = (lower + p.lower_incremental_value_minor,
                             expected + p.expected_incremental_value_minor,
                             selected + (i,))
                previous = next_states.get(new)
                if previous is None or candidate[:2] > previous[:2]:
                    next_states[new] = candidate
        states = next_states
        if not states:
            break
    if target not in states:
        raise ValueError("No exact allocation with supplied curve points and bounds")
    lower, expected, indices = states[target]
    baseline_lower = baseline_expected = 0.0
    allocations = []
    for ch, i in zip(body.channels, indices):
        p = ch.points[i]
        baseline = next(b for b in ch.points if b.spend_minor == ch.baseline_spend_minor)
        baseline_lower += baseline.lower_incremental_value_minor
        baseline_expected += baseline.expected_incremental_value_minor
        allocations.append({"channel":ch.channel, "baseline_spend_minor":baseline.spend_minor,
                            "proposed_spend_minor":p.spend_minor,
                            "change_minor":p.spend_minor-baseline.spend_minor,
                            "lower_scenario_value_minor":p.lower_incremental_value_minor,
                            "expected_scenario_value_minor":p.expected_incremental_value_minor})
    return {"version":"discrete-curve-planner/1","status":"scenario_only",
            "currency":body.currency,"total_budget_minor":body.total_budget_minor,
            "objective":"maximize sum of supplied lower scenario values; expected value as tie-break",
            "method":body.method,"evidence_reference":body.evidence_reference,
            "horizon_days":body.horizon_days,"input_confidence_level":body.confidence_level,
            "allocations":allocations,"baseline":{"lower_scenario_value_minor":baseline_lower,
                                                 "expected_scenario_value_minor":baseline_expected},
            "proposed":{"lower_scenario_value_minor":lower,"expected_scenario_value_minor":expected},
            "limits":["Curve provenance and calibration are asserted by the caller, not independently verified.",
                      "The sum of marginal lower bounds is a conservative scenario objective, not a joint confidence interval.",
                      "Cross-channel interactions and changing attribution are not modeled.",
                      "No provider changes have been made. Validate using a controlled experiment before rollout."]}


class ExperimentArm(Contract):
    visitors: int = Field(ge=1, le=10**9)
    conversions: int = Field(ge=0, le=10**9)

    @model_validator(mode="after")
    def valid(self):
        if self.conversions > self.visitors:
            raise ValueError("Conversions cannot exceed visitors for a binary outcome")
        return self


class ExperimentInput(Contract):
    reference: str = Field(min_length=3,max_length=500)
    randomized: bool
    fixed_horizon_complete: bool
    single_prespecified_outcome: bool
    control: ExperimentArm
    treatment: ExperimentArm


def wilson(arm):
    p = arm.conversions / arm.visitors
    n, z = arm.visitors, 1.959963984540054
    centre = (p + z*z/(2*n))/(1+z*z/n)
    half = z*sqrt(p*(1-p)/n+z*z/(4*n*n))/(1+z*z/n)
    return max(0,centre-half), min(1,centre+half)


def experiment(body):
    c,t=body.control,body.treatment
    pc,pt=c.conversions/c.visitors,t.conversions/t.visitors
    delta=pt-pc
    lc,uc=wilson(c);lt,ut=wilson(t)
    # Newcombe hybrid score interval for difference of independent proportions.
    lower=max(-1,delta-sqrt((pt-lt)**2+(uc-pc)**2))
    upper=min(1,delta+sqrt((ut-pt)**2+(pc-lc)**2))
    eligible=body.randomized and body.fixed_horizon_complete and body.single_prespecified_outcome
    status="inconclusive"
    if not eligible:
        status="not_eligible_for_confirmatory_inference"
    elif lower>0:
        status="positive_difference"
    elif upper<0:
        status="negative_difference"
    return {"version":"binary-experiment/1","reference":body.reference,"status":status,
            "control_rate":pc,"treatment_rate":pt,"absolute_difference":delta,
            "difference_95_interval":[lower,upper],
            "relative_difference":delta/pc if pc else None,
            "limits":["Requires independent randomized units and a prespecified binary outcome.",
                      "The declared study design is not independently verified.",
                      "No automatic rollout or revenue projection."]}
