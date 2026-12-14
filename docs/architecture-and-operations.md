# Architecture, reliability and operations

## Deployment topology

The suite uses a modular FastAPI application and independently supervised workers,
rather than premature microservices. PostgreSQL is the durable shared state store.
SQLite with WAL is for local development or a single-instance deployment.

```mermaid
flowchart TD
  Browser[Crowther workspace / public landing page] --> Edge[Nginx / TLS ingress]
  Edge --> API[FastAPI: auth, policy, typed contracts]
  API --> DB[(PostgreSQL)]
  DB --> Agent[Read-only agent worker]
  DB --> Monitor[Monitoring worker]
  DB --> Delivery[Approved delivery worker]
  Agent --> Providers[Model and search providers]
  Monitor --> Providers
  Delivery --> Outbound[SMTP / approved social]
  API --> Ads[Approved ad changes]
  API --> Connect[Atom Connect read adapter]
  API --> Media[ComfyUI]
  API -. traces and metrics .-> Collector[Private OTLP collector]
  Agent -. traces and metrics .-> Collector
  Monitor -. traces and metrics .-> Collector
  Delivery -. traces and metrics .-> Collector
  Collector --> Prometheus
  Collector --> Jaeger
```

## Execution and trust boundaries

Server policy checks workspace membership, role, feature gates, and provider
account scope. Browser IDs do not establish ownership. Credentials remain in
server configuration or encrypted connection storage, never model prompts.
Public releases use distinct routes. TLS, restricted egress, ingress quotas and
private access to OpenSEO and observability services are deployment requirements.

| Domain | Durable records | Guarantees and failure behavior |
|---|---|---|
| Agents | AgentDefinition, AgentRun, AgentCheckpoint | Typed read-only tools, configuration snapshots, idempotent enqueue, conditional claim, bounded usage |
| Advertising | ExecutionIntent and evidence | Independent approval, live target revalidation, cap enforcement, reconciliation of uncertain changes |
| Delivery | DeliveryJob | Approval, current consent and unsubscribe checks; uncertain outcomes must not be blindly resent |
| Monitoring | MonitoringRun | Durable claims, observed outcomes and history |
| Visibility | Saved study / receipt | Model, platform, locale, citation and sample denominator; failed probes remain failures |
| Media | MediaJob | Configured workflow and provider receipt; refresh or reconcile uncertain submissions |
| Landing pages | Release, Exposure, Conversion, Contact | Approved content, consent, deduplication and attribution |

Agent step outputs are bounded. The scheduler coalesces missed slots, and each
definition has one active run. Expired leases become interrupted; they do not
prove a provider has stopped executing. Agents cannot send email, publish
content, change ad budgets or invoke arbitrary tools. Optional model summaries
require affirmative evidence-transfer permission and reference successful steps.

Critical transitions and their operation events share a transaction. Emit
committed-transition metrics only after commit. Authenticated HTTP mutation
history is best-effort and separate from the business audit; provider receipts
remain authoritative. Never retry an uncertain external side effect just
because a request timed out.

## Observability and incident response

Structured JSON stdout includes time, service, severity, event, request/trace
IDs, route template, elapsed time, outcome and safe error class. Raw URLs,
queries, SQL parameters, exception messages, tokens, passwords, recipients and
prompt/response contents are intentionally excluded. SQL metrics are grouped
by operation class, not SQL text. Metric dimensions omit tenant and user IDs.

Every HTTP request gets a server-generated X-Request-ID and X-Trace-ID.
The UI exposes failure correlation IDs. Workers link to recorded origin
context where available. Operator history is tenant-scoped and admin-only:
filter by kind, request, entity or trace ID and export matching events.
Worker heartbeats report last-observed loop activity, not guaranteed uptime.

Instrumented metrics:
- atom.http.requests and atom.http.duration
- atom.provider.requests and atom.provider.duration
- atom.db.operations and atom.db.duration
- atom.workflow.transitions and atom.operations.write_failures

Duration histograms use milliseconds. The Prometheus exporter normalizes names
and adds suffixes; inspect the real scrape before configuring alerts.
OTLP uses bounded asynchronous trace export and periodic metric export. Missing
traces can result from sampling, overload or retention. Independently inspect
the durable receipt and stdout. For central logs, ship stdout into an
access-controlled sink: the included collector stack is traces/metrics only.

Incident workflow: find the request ID in the Operations center or
GET /api/operations/events?request_id=ID (authenticated administrator). Locate
the trace in Jaeger; correlate service logs using request and entity IDs.
Check the recorded workflow result and reconcile uncertain provider state
before authorizing a replacement action.

## Deployment

Copy .env.docker.example to .env and provision strong secrets and an HTTPS
origin. DEBUG=true is for isolated local development only. External writes
default disabled. Enable matching flags on the API when starting optional
workers using Compose profiles monitoring, delivery and agents. Configure
provider credentials only for authorized workspaces. Crowther Search requires
a distinct key per organization. Consult backend/app/core/config.py.

Optional reference telemetry stack:

```sh
# In .env: OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318
docker compose -f docker-compose.yml -f docker-compose.observability.yml up -d --build
```

Prometheus and Jaeger UI bind to localhost (9090 and 16686). Collector
ingestion is private. Configure production trace retention, authentication,
durable storage and access controls separately. Sampling defaults to 1.0.
Operational event retention defaults to 90 days (7–365); maintenance removes
bounded batches. Business data needs its own retention and privacy policy.

The API uses /health for liveness and /ready for a database check. PostgreSQL
credentials are passed as separate settings so special password characters
are not parsed as URL syntax. Bounded connection pooling and pre-ping are
enabled. Startup serializes additive PostgreSQL table creation with an
advisory lock and rejects missing expected columns. This is not a full
versioned migration system. Test an explicit migration and backup restore
before changing an existing production schema; never delete data volumes to
fix schema incompatibility. Measure DB utilization, queue age, throughput and
contention before scaling workers or introducing a message broker.

## Proposed service targets (not measured)

Initial targets for load testing: 99.9% monthly API availability; p95 under
500 ms for local metadata reads; separate latency objectives for external
providers. Investigate stale 180-second heartbeat signals, sustained 5xx,
increasing latency, history write failures and interrupted/uncertain jobs.
These are proposed objectives, not production capacity or availability claims.

## UI and verification gates

Preserve the supplied Crowther tokens and mark exactly. Use the provided
typography, spacing, panels, neutral palette and status colors. Group related
tools, render observed metrics rather than mock KPIs, keep raw JSON behind
disclosure controls, and support keyboard focus, empty/error/pending states,
mobile overflow and dark mode. Browser artifacts are evidence for design
review, not an independent designer's acceptance.

CI covers SQLite, PostgreSQL claim/quota contention and Chromium journeys.
Provider contracts use fixtures; actual Google, Meta, SMTP, social, ComfyUI,
Crowther Search, Atom Connect and model API verification requires authorized
staging credentials. Never enable live outbound delivery or ad spend as an
unapproved smoke test. Search APIs do not establish consumer ChatGPT/Gemini
observations. Consumer evidence is imported and labelled separately.
Bayesian MMM estimates conditional associations, not proven causal effects.
The Crowther adapters implement documented contracts, not full ecosystem
access. Confirm licensing and redistribution rights before public release.
