# Atom Marketing — open marketing operating system

> Historical engineering snapshot. The shipped product guides in the documentation site (`/docs/`, source in `docs/site/content.mjs`) describe the newer implemented workflows. This earlier scope and research record is retained for provenance; do not use its older capability list as the current product matrix.

## Product principle
User-owned data, exportable artefacts, transparent measurements, optional local models, no hidden paid-service dependency in basic workflows. A public repository is not automatically open-source licensed. Repository owner must confirm rights to the code, Crowther assets and bundled dependencies and explicitly approve the license (Apache-2.0 for permissive reuse or AGPL-3.0 for network-use copyleft). Do not represent this branch as licensed until approved.

## Current functionality
- Brand profile and revision history; grounded templates for ad copy, social, email, landing pages, SEO briefs and launch plans. Optional approved OpenAI-compatible model drafts; human review is required. Script-free landing HTML export, no hosting or publishing.
- Observed AI answers: capture manual/imported evidence and optional server-collected model API responses. Keep platform surface, prompt intent, locale, model and failed samples separate. Never infer citations from generated links or treat a model API as consumer search. One probe per explicit request, max 30 attempts per tenant per UTC day, idempotent receipts. Interrupted receipts are not silently retried.
- UTM links, immutable dated paid campaign evidence, Google/Meta native read integrations, normalized imports, controlled pause requests disabled by default, recurring monitoring, A/B and budget analysis.
- Standalone administrator-provisioned accounts, Argon2id, bounded login attempts, revocable sessions; optional Crowther SSO. New account mode is not public registration or MFA.
- Growth workspace UI; supplied Crowther Design Standard v1.3 tokens and original logo retained. Product label Marketing is a provisional short lockup. Existing legacy sample modules remain labeled prototypes. Customer-facing landing pages are brand content, not Crowther-branded application UI.

## Research and integration targets (not installed)
| System | Capability to evaluate |
|---|---|
| https://github.com/coreyhaines31/marketingskills | Positioning, growth playbooks, CRO, onboarding and channel strategy; validate skill license and version |
| https://github.com/mautic/mautic | Consent-aware email campaigns, segmentation and lifecycle automation |
| https://github.com/gitroomhq/postiz-app | Social calendar, approvals, platform publishing |
| https://github.com/twentyhq/twenty | CRM, contacts, pipelines and account enrichment |
| https://github.com/growthbook/growthbook | Feature experiments and experimentation workflows |
| https://github.com/activepieces/activepieces | Integrations, workflows and automation |
| https://github.com/google/meridian | Marketing mix measurement and causal assumptions |
| https://github.com/facebookexperimental/Robyn | Marketing mix modeling and budget allocation |
| https://developers.google.com/webmaster-tools/v1/searchanalytics/query | Native organic search measurement; account scopes, pagination, top-row limits |
| https://docs.vllm.ai/ | Self-hosted OpenAI-compatible inference |

The above are independent projects; linking them is not integration, and licenses/edition restrictions must be checked before incorporating or distributing any code. The target is a cohesive first-party experience with replaceable providers, not a collection of dashboards.

## Standalone setup
Set AUTH_MODE=local, a unique random SESSION_SECRET_KEY (at least 32 characters), DEBUG=false, HTTPS FRONTEND_URL, a strong database password and vault key in production. Use the API container CLI to provision an administrator, entering a password of at least 15 characters interactively:

    docker compose exec atom-api python -m app.local_admin create --org-id example --org-name "Example" --email admin@example.com --name "Administrator" --role app_admin

Existing installations using an earlier development schema need migration/backup before deploying. Do not enable DEBUG on a public instance. Optional model configuration: MARKETING_MODEL_BASE_URL (e.g. http://model:8000/v1 on a private network), MARKETING_MODEL_NAME and optional MARKETING_MODEL_API_KEY. MARKETING_MODEL_BRAND_CONTEXT=true allows brand data to the approved endpoint. MARKETING_VISIBILITY_PROBES_ENABLED=true enables explicit model-only observation checks; keep off unless the administrator approves data flow and compute cost. No external model is required for deterministic templates or imported evidence.

## Release gates and remaining capabilities
1. Real provider and PostgreSQL verification, schema migrations, end-to-end standalone account verification, security and tenant isolation review; MFA/passkey and recovery policy.
2. Full replacement of prototype surfaces; mobile, dark-mode, empty/error/loading, accessible navigation and visual review against the design kit.
3. Native Search Console, GA4, social and email read/write providers with consent, safe approval, idempotency, quotas, verification and rollback.
4. Landing-page hosting with custom domains, conversion tracking, forms, accessibility and experiments; CRM journeys, attribution and lifecycle analytics.
5. Repeatable consumer-search/GEO collection with permitted APIs, citations, sampling, competitor intelligence and localized queries.
6. Open model/provider benchmarking, campaign strategy planning, reusable skills, agent scheduling, model costs, evaluation, semantic retrieval and reproducible independent tests.
7. Competitive benchmark on identical authorized accounts, date ranges and prompts; measure quality, action safety, evidence freshness, cost and operator effort. No claim of superiority without comparative results.

Self-hosting avoids mandatory SaaS subscriptions but hosting, model compute, ad spend and some API access still cost money.
