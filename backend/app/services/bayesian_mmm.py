"""Conjugate Bayesian national weekly MMM with fixed adstock and saturation.

Normal-inverse-gamma prior, analytic posterior and Student-t predictive intervals.
This is a conditional association model, not Meridian, a geo model, or causal proof.
"""
from datetime import date,timedelta
from typing import Annotated,Literal
from pydantic import Field,model_validator
import numpy as np
from scipy.stats import t as student_t
from app.services.growth import Contract,Short

Value=Annotated[float,Field(ge=0,le=1e12)]
SignedValue=Annotated[float,Field(ge=-1e12,le=1e12)]

class Channel(Contract):
    name:Short
    adstock:float=Field(ge=0,lt=.98)
    half_saturation:float=Field(gt=0,le=1e12)

class Week(Contract):
    week:date
    outcome:Value
    spend:dict[str,Value]
    controls:dict[str,SignedValue]=Field(default_factory=dict)

class MMMInput(Contract):
    title:Short
    currency:str=Field(pattern=r"^[A-Z]{3}$")
    outcome_name:Short
    evidence_reference:str=Field(min_length=3,max_length=1000)
    channels:list[Channel]=Field(min_length=2,max_length=12)
    control_names:list[Short]=Field(default_factory=list,max_length=6)
    weeks:list[Week]=Field(min_length=40,max_length=260)
    holdout_weeks:int=Field(default=8,ge=8,le=52)
    prior_scale:float=Field(default=1,ge=.05,le=10)
    @model_validator(mode="after")
    def valid(self):
        names=[c.name for c in self.channels];controls=self.control_names
        if len(set(names+controls))!=len(names+controls):raise ValueError("Distinct media and control names required")
        n=len(self.weeks)-self.holdout_weeks
        if n<max(32,3*(len(names)+len(controls)+2)):raise ValueError("Insufficient training weeks for model complexity")
        if self.weeks[-1].week+timedelta(days=7)>date.today():raise ValueError("Use completed reporting weeks")
        for i,w in enumerate(self.weeks):
            if i and w.week-self.weeks[i-1].week!=timedelta(days=7):raise ValueError("Weekly observations must be ordered and contiguous")
            if set(w.spend)!=set(names) or set(w.controls)!=set(controls):raise ValueError("Each week must include every channel and control")
        return self

def transform(spend,decay,half):
    stock=0.;values=[]
    for x in spend:
        stock=float(x)+decay*stock
        values.append(stock/(stock+half))
    return np.array(values)

def fit(body):
    n=len(body.weeks)-body.holdout_weeks
    y=np.array([w.outcome for w in body.weeks],dtype=float)
    ym,ys=y[:n].mean(),y[:n].std()
    if ys<=1e-12:raise ValueError("Training outcome has no measurable variation")
    cols=[np.arange(len(y),dtype=float)]
    names=["trend"]
    for c in body.channels:
        cols.append(transform([w.spend[c.name] for w in body.weeks],c.adstock,c.half_saturation));names.append(c.name)
    for name in body.control_names:
        cols.append(np.array([w.controls[name] for w in body.weeks],dtype=float));names.append(name)
    raw=np.column_stack(cols);means=raw[:n].mean(axis=0);scales=raw[:n].std(axis=0)
    if (scales<=1e-12).any():raise ValueError("One or more training media/control features have no variation")
    X=np.column_stack([np.ones(len(y)),(raw-means)/scales])
    A=X[:n];b=(y[:n]-ym)/ys
    cond=float(np.linalg.cond(A))
    def posterior(prior_scale):
        precision=np.diag([.01]+[1/(prior_scale**2)]*(X.shape[1]-1))
        precision+=A.T@A
        cov=np.linalg.solve(precision,np.eye(len(precision)))
        mu=np.linalg.solve(precision,A.T@b)
        alpha=2+n/2
        # Stable expression for posterior scale.
        residual=b-A@mu
        prior=np.diag([.01]+[1/(prior_scale**2)]*(X.shape[1]-1))
        beta=1+.5*(residual@residual+mu@prior@mu)
        return mu,cov,alpha,beta
    mu,cov,alpha,beta=posterior(body.prior_scale);df=2*alpha
    q=float(student_t.ppf(.975,df))
    pred=ym+ys*(X@mu);std=ys*np.sqrt(beta/alpha*(1+np.einsum("ij,jk,ik->i",X,cov,X)))
    lower=pred-q*std;upper=pred+q*std
    half_mu=posterior(body.prior_scale/2)[0]
    double_mu=posterior(body.prior_scale*2)[0]
    coefficients=[]
    for i,name in enumerate(names,1):
        s=float(np.sqrt(beta/alpha*cov[i,i])*ys)
        mean=float(mu[i]*ys)
        coefficients.append({"feature":name,"kind":"media" if name in {c.name for c in body.channels} else "control_or_trend",
            "coefficient_per_training_std":mean,"credible_95":[mean-q*s,mean+q*s],
            "posterior_probability_positive":float(student_t.cdf(mean/s,df)),
            "sensitivity_prior_half":float(half_mu[i]*ys),
            "sensitivity_prior_double":float(double_mu[i]*ys)})
    rmse=lambda actual,expected:float(np.sqrt(np.mean((actual-expected)**2)))
    return {"version":"bayesian-weekly-association/1","outcome":body.outcome_name,"currency":body.currency,
        "training_weeks":n,"holdout_weeks":body.holdout_weeks,"evidence_reference":body.evidence_reference,
        "condition_number":cond if np.isfinite(cond) else None,"collinearity_warning":not np.isfinite(cond) or cond>30,
        "holdout_rmse":rmse(y[n:],pred[n:]),"holdout_baseline_rmse":rmse(y[n:],np.full(len(y)-n,ym)),
        "holdout_predictive_95_coverage":float(np.mean((y[n:]>=lower[n:])&(y[n:]<=upper[n:]))),
        "coefficients":coefficients,"predictions":[{"week":w.week.isoformat(),"holdout":i>=n,"actual":float(y[i]),
            "mean":float(pred[i]),"predictive_95":[float(lower[i]),float(upper[i])]} for i,w in enumerate(body.weeks)],
        "limits":["Single national series, Gaussian likelihood and fixed user-specified adstock/saturation; zero initial carryover.",
            "Posterior associations are conditional on supplied controls and priors. Omitted confounders and correlated spend may bias estimates.",
            "Chronological holdout is never used to fit scaling or the posterior. Predictive accuracy does not establish causality.",
            "No causal ROI estimates, automatic spend changes or experiment-calibrated budget curves are asserted."]}
