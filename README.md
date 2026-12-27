# Instead

[![CI](https://github.com/simonlartey/Instead-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/simonlartey/Instead-ai/actions/workflows/ci.yml)

**An event-driven local demand intelligence platform that transforms unmet consumer demand into actionable business opportunities.**

Traditional search engines help people find what exists. Instead identifies what is missing.

Instead combines natural-language search, geospatial discovery, and demand aggregation to identify unmet local needs. Businesses turn these insights into targeted offers through a complete workflow, from demand discovery to offer redemption.

Built with React, TypeScript, Flask, Go, PostgreSQL, and Redis Streams, the platform emphasizes transactional consistency, fault tolerance, privacy, and explainable decision-making.

| 1,000 events/sec | Zero aggregate mismatches | 10 successful claims / 100 requests | 98% statement coverage |
| :---: | :---: | :---: | :---: |
| Go ingestion at 49 ms p95 | 122 aggregates verified after injected failures | Atomic capacity enforcement under concurrency | Python application coverage |

![Business Market page comparing unmet local demand with the business's prices and opening hours](docs/images/market.png)

<sub>Product screenshots use synthetic demonstration data. Search results may include locations retrieved through Google Places.</sub>

[Quick Start](#getting-started) · [Architecture](#architecture) · [Engineering](#engineering-highlights) · [Performance](#performance-and-validation) · [Documentation](#documentation)

## Product Overview

**Consumers** discover nearby businesses through natural-language search and conversational follow-ups, submit unmet requests, and claim relevant offers.

| Natural-language discovery | Requests and offer claims |
| --- | --- |
| ![Consumer search interface](docs/images/search.png) | ![Consumer requests and redemption codes](docs/images/my-requests.png) |

**Businesses** explore unmet market demand, compare consumer requirements against their pricing and operating hours, publish limited-capacity offers, and monitor claims and redemption.

![Business intelligence dashboard](docs/images/business-home.png)

**Administrators** verify business ownership and review offers, while role-based permissions distinguish owners, managers, staff, and consumers.

## Getting Started

Requires Docker and Docker Compose. The demonstration environment runs without external API keys.

```bash
git clone https://github.com/simonlartey/Instead-ai.git
cd Instead-ai
docker compose -f infra/compose.demo.yaml up --build --detach --wait
```

Generate four weeks of synthetic demand:

```bash
docker compose -f infra/compose.demo.yaml exec web flask --app run.py demo demand --people 60 --days 28
docker compose -f infra/compose.demo.yaml exec web flask --app run.py demand check --fix
docker compose -f infra/compose.demo.yaml exec web flask --app run.py daily
```

Open [localhost:8000/login](http://localhost:8000/login) and select a demonstration account.

| Account | Workflow |
| --- | --- |
| **Ada — Owner** | Explore market opportunities and create an offer |
| **Cleo — Consumer** | Submit a request and claim an offer |
| **Ben — Staff** | Redeem a consumer's code |
| **Dana — Administrator** | Review business registrations |

See the [end-to-end walkthrough](docs/walkthrough-offers.md) for the complete demand-to-redemption lifecycle.

## Architecture

```mermaid
flowchart TB
    consumer["Consumer Dashboard"] --> web["Flask Application / API"]
    business["React Business Portal"] --> web

    web -->|"Transactional writes"| pg[("PostgreSQL / PostGIS")]
    web -->|"Search measurement events"| ingest["Go Ingestion Service"]
    ingest -->|"Batched transactions"| pg

    web <-->|"Rate limits and chat state"| redis[("Redis / Redis Streams")]

    pg -->|"Transactional outbox"| relay["Go Event Relay"]
    relay -->|"Event publication"| redis

    redis -->|"Asynchronous consumption"| worker["Python Demand Worker"]
    worker -->|"Receipts and aggregates"| pg

    pg <-->|"Supply-demand analysis"| daily["Daily Analysis Worker"]
    pg <-->|"Offer notifications"| messenger["Notification Worker"]

    web -.->|"External integrations"| external["Google Places / OpenAI"]
```

PostgreSQL serves as the durable source of truth, while Redis Streams supports asynchronous event delivery. Five supporting services separate ingestion, event processing, demand analysis, and notifications from user-facing requests. Committed events remain recoverable independently of Redis availability.

[Architecture decisions](docs/adr) · [Event lifecycle](docs/walkthrough-phase-1.md)

## Engineering Highlights

**Distributed Systems and Event Processing.** Transactional outbox architecture, at-least-once delivery, idempotent consumers, and concurrent outbox processing using `FOR UPDATE SKIP LOCKED`. Lease-based recovery, retries, dead-letter handling, and event replay are validated through fault injection and independent SQL reconciliation. ([Architecture](docs/adr/0003-outbox-and-redis-streams.md), [Recovery tests](infra/crash_demo.py))

**High-Throughput Go Ingestion.** Dedicated ingestion service with bounded queues, backpressure, batched PostgreSQL transactions, and commit-before-acknowledgment semantics. Shared event-validation contracts maintain consistency across Go and Python services. ([Implementation and benchmarks](docs/adr/0002-go-for-ingestion-and-relay.md))

**Database Engineering and Concurrency.** PostgreSQL row locking, database constraints, and idempotency protection prevent offer oversubscription and duplicate redemption. Application-level authorization is reinforced by PostgreSQL row-level security across eight business-specific tables. ([Claims](docs/adr/0019-claims.md), [Redemption](docs/adr/0020-redemption.md), [Tenant isolation](docs/adr/0022-tenant-rows.md))

**Frontend Engineering.** Responsive React 19 and TypeScript business workspace with typed API contracts, backend contract verification, shared business data management, reusable design tokens, role-aware navigation, and interactive analytical visualizations. Component, browser, and accessibility tests support frontend reliability. ([Portal](portal/), [Frontend architecture](portal/README.md))

**Explainable Demand Intelligence.** Structured demand aggregation and constraint-based supply-demand matching across category, price, geography, and operating hours. Deterministic opportunity ranking exposes supporting evidence and distinguishes confirmed supply gaps from incomplete information. ([Matching](docs/adr/0008-gaps.md), [Ranking](docs/adr/0011-opportunities.md))

**Privacy and Security.** Explicit demand-sharing consent, privacy-preserving aggregate thresholds, server-enforced permissions, database-level tenant isolation, and account-deletion reconciliation during recovery when deletion records remain available. ([Privacy](docs/adr/0005-consent-and-privacy.md), [Threat model](docs/threat-model.md))

**Operational Reliability.** Prometheus metrics, structured logging, degraded-mode rate limiting, automated service-failure testing, and database backup and restore verification against containerized infrastructure. Operational recovery procedures are validated through CI. ([Runbook](docs/runbook/README.md))

## Performance and Validation

| Engineering area | Measured result |
| --- | --- |
| Go event ingestion | 1,000 events/sec at 49 ms p95 in a single 20-second run |
| Whole-pipeline fault recovery | 1,634 valid events; zero mismatches across 122 aggregates |
| Relay resilience | 5,000 events published at least once despite repeated relay failures |
| Concurrent claims | Exactly 10 successful claims from 100 requests for 10 places |
| Concurrent redemption | One successful redemption from eight simultaneous requests |
| Portal API latency | 379 ms p95 in the slowest of three rounds with 20 simulated concurrent users and two web processes |
| Disaster recovery | Full database restore in approximately 35–38 seconds in controlled CI tests |

Measurements use controlled synthetic workloads. Throughput and latency were measured on a 2017 laptop (Intel i5-7360U, with 2 CPUs and 3.9 GB of memory for Docker). Portal latency was measured before the latest redesign, with mocked external providers.

[Engineering evidence](docs/evidence.md) · [Benchmark methodology](docs/load-tests.md)

### Simulation and Evaluation

A deterministic evaluation framework supports reproducible workload generation, independent validation, and baseline comparisons.

| Largest generated dataset (`bench` profile) | Scale |
| --- | ---: |
| Demand events | 104,049 |
| Consumers | 11,685 |
| Businesses | 220 |
| Generated sentences | 32,441 |

Published evaluation scores use separate, smaller datasets.

An experimental demand-category classifier achieved **0.85 macro-F1**, compared with **0.38** for a rule-based baseline on 96 held-out, hand-written sentences. The classifier is evaluated separately from the live application.

[Evaluation methodology](docs/evaluation.md)

### Automated Testing

Continuous integration runs:

- **2,190 Python test cases** with 98% statement coverage of the application package.
- **167 Vitest frontend tests.**
- **42 Playwright browser scenarios** across desktop and mobile viewports.
- Go tests with race detection, axe accessibility checks, static analysis, dependency auditing, and containerized fault-injection and recovery tests.

[CI workflows](https://github.com/simonlartey/Instead-ai/actions)

## Technology Stack

| Layer | Technologies |
| --- | --- |
| Frontend | React 19, TypeScript, JavaScript, Vite, CSS |
| Backend | Python 3.11, Flask, SQLAlchemy, Alembic |
| Event processing | Go, Python, Redis Streams |
| Data | PostgreSQL 16, PostGIS, Redis 7 |
| Integrations | Google Places, OpenAI |
| Evaluation | Synthetic workload generation, pgvector experiments, k6 |
| Testing | pytest, Vitest, Playwright, axe, Go race detector |
| Infrastructure | Docker, Docker Compose, GitHub Actions |
| Observability | Prometheus, structured logging |

## Documentation

The repository includes 32 architecture decision records documenting system design, implementation strategies, and engineering trade-offs.

| Resource | Description |
| --- | --- |
| [Architecture decisions](docs/adr) | System design and technical trade-offs |
| [Engineering evidence](docs/evidence.md) | Verified results and reproducibility |
| [Evaluation](docs/evaluation.md) | Datasets, models, and baseline comparisons |
| [Development guide](docs/development.md) | Local development and configuration |
| [Testing guide](docs/testing.md) | Test suites, checks, and search scoring |
| [Search guide](docs/search.md) | Search, follow-ups, and result ranking |
| [API documentation](docs/api.md) | Application endpoints |
| [Deployment guide](docs/deployment.md) | Server deployment steps |
| [Offer lifecycle](docs/walkthrough-offers.md) | End-to-end product workflow |
| [Threat model](docs/threat-model.md) | Security and privacy architecture |
| [Operational runbook](docs/runbook/README.md) | Backup, recovery, and incident procedures |
| [Contributing](CONTRIBUTING.md) | Branch, commit, and pull request conventions |

## Project Status

Instead is a demonstration-ready platform validated through synthetic workloads and automated engineering tests. Production adoption and real-world demand outcomes have not yet been measured. Opportunity ranking uses deterministic heuristics. Automated accessibility checks are implemented, with a manual audit and a known contrast correction outstanding.

Detailed benchmark conditions and implementation limitations are available in the [engineering evidence](docs/evidence.md).

## Security

Report security vulnerabilities privately to [larteysimon124@gmail.com](mailto:larteysimon124@gmail.com).

## License

Copyright © 2026 Simon Lartey. All rights reserved.

This project is proprietary and is not open source. No permission is granted to use, copy, modify, or distribute its contents without prior written authorization from the copyright holder.
