# Atom Marketing: evidence, measurement and release gates

> Historical engineering snapshot. The shipped product guides in the documentation site (`/docs/`, source in `docs/site/content.mjs`) describe the newer implemented workflows. This earlier scope and research record is retained for provenance; do not use its older capability list as the current product matrix.

This document records an independent implementation direction. No Ryze backend has been reverse engineered. Do not advertise superiority before controlled outcome evidence exists.

## External reference systems (reviewed 2026-12-14)

- [Ryze Marketing Engineering Skills](https://github.com/Ryze-AI-Adgent/marketing-engineering-skills): explicit data contracts, reconciliation and consistent rule outputs. MIT reference; no upstream code copied.
- [Claude Ads / Paid Ads](https://github.com/AgriciDaniel/claude-ads): source-grounded controls, capability gates, four-state diagnostics and versioned evidence. MIT reference; no upstream code copied.
- [MCP Ads](https://github.com/RoyAzran/mcp-ads): broad provider integration reference; not installed or vendored.
- [Get MCP Ads engine](https://github.com/get-mcp-ads/engine): workflow and account workspace reference; AGPL-3.0; no upstream code copied or linked into proprietary services.
- [Google Meridian](https://developers.google.com/meridian): experiment-calibrated MMM and optimisation. The current discrete planner consumes supplied curve points; it does NOT fit Meridian.
- [Meta Robyn](https://github.com/facebookexperimental/robyn): semi-automated MMM; external calibration reference, not installed.
- [Google Ads REST](https://developers.google.com/google-ads/api/rest/common/mutate): resource mutate endpoints and field masks; [v26 request](https://developers.google.com/google-ads/api/reference/rpc/v26/MutateCampaignsRequest) validates without execution with validateOnly.
- [Meta campaign reference](https://developers.facebook.com/docs/marketing-api/reference/adcampaigngroup/): current configured campaign status. API version must be configured for the authorised Meta app.

## Implemented scope

Evidence ingestion: versioned immutable dated campaign/day records, 12-platform normalized import, read-only Google Ads and Meta Ads adapters, encrypted OAuth credential storage, bounded responses, duplicate and reconciliation checks. Google defaults to v26 (reviewed 2026-12-14). Native provider credentials and developer app approvals are deployment prerequisites. Search Console, GA4, TikTok and other provider-specific native connectors are NOT implemented.

Measurement: deterministic per-campaign four-state checks, evidence coverage, explicit targets/currency and unknown values. Discrete budget scenario optimiser uses supplied calibrated curves and exact fixed-total constraints; no inference of causal ROI. Binary randomized experiment reporting uses a Newcombe difference interval. Neither produces a live budget change.

Assistant: explicit dataset selection, deterministic report separated from optional model commentary. External transfer of workspace evidence is opt-in via MARKETING_EXTERNAL_MODEL_CONTEXT, false by default. There is no model-generated live mutation.

Website: bounded HTTP/HTML observations and public DNS/IP validation. Missing search ranking, Core Web Vitals, AI citations and revenue impacts stay unknown. Production egress filtering is still mandatory.

Monitoring: durable schedules, claimed run ledger, stale-data reporting and interrupted-job detection. Start the optional worker with the monitoring Compose profile. Scheduled work is read-only.

Execution: Google/Meta campaign pause adapters only. Tenant policy, daily dispatch bound, immutable fresh preview, independent administrator approval, explicit execute request, no retry on ambiguity, read-back verification and reconciliation ledger. ALLOW_CAMPAIGN_PAUSE is false by default. The live adapters require sandbox or explicitly authorised test-account validation. Resume, budget increases, campaign creation and publication are intentionally not enabled. Manual resume is the current rollback path. A policy revocation can stop a future dispatch, not retroactively revoke a request already accepted by the provider.

## Deployment configuration

Set a unique Fernet key (generate locally with python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())") as MARKETING_VAULT_KEY through secret management, never Git. Set the Google developer token and OAuth client credentials if using refresh tokens, or a supported Meta API version and scoped access token. Supply only credentials that are authorised for the organisation. Rotate credentials by disconnecting and reconnecting. Do not enable provider mutations in production before provider-specific acceptance tests and security review.

Use DEBUG=false with a strong unique session secret, HTTPS frontend and Crowther SSO credentials in production. Local demo is explicitly separate. Legacy dashboard/static modules still contain demo presentation and require full migration; they are not verified telemetry.

## What must be proven before making a competitor claim

1. Provider contract tests against authorised sandbox/test accounts, including pagination, authentication expiry, throttling, changed campaign state, ambiguous timeout, account isolation and provider receipt verification. No external ad spend in CI.
2. Compare audits against expert-reviewed labeled datasets. Measure precision, recall, abstention correctness, evidence coverage and reproducibility. Reject unsupported findings rather than optimising only coverage.
3. Evaluate budget decisions with holdout periods, calibrated response curves and controlled experiments. Compare incremental conversion value or profit, not platform ROAS alone.
4. Run a matched-account head-to-head evaluation against Ryze, with consistent dates, objectives, budgets and attribution. Record cost, latency, false findings, approval errors, actual incremental outcome and operator effort.
5. Verify PostgreSQL concurrency, worker recovery, end-to-end browser flows, SSO and tenant isolation in production-like deployment.
6. Add native GA4/Search Console/social/ad-network data, experiment-calibrated model fitting, genuine creative and landing-page generation, observed AI citation monitoring, approved connector and Foundation integrations. These require dedicated implementations and contract tests; do not mark them complete because a connector or model exists.

Reference test checks: python compilation, unittest, JavaScript syntax, Compose config. No claim that these replace live integration or head-to-head evaluation.
