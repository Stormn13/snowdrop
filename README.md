# Secret Santa, Sorted

> A multi-city, **zero-leak** Christmas gift exchange where **nobody — not even the host — can see who drew whom**.
> Hosted on AWS `ap-south-1` (Mumbai).

**Live app:** https://main.d2n9m9y3pc6bsl.amplifyapp.com
**Demo video (under 3 min):** _[paste YouTube URL here once recorded]_
**Demo sandbox (no account needed):** open the live app and click **Try Demo Sandbox** (seeded 6 friends, 2024+2025 blind history, persona switcher, marked for auto-expiry via 2-hour DynamoDB TTL — DynamoDB deletes expired items asynchronously).

---

## What it does

- **Zero organizer god-mode** — the host creates the room, sets rules, triggers the draw and repairs dropouts, then participates blindly like everyone else. There is no admin route, screen, or log that exposes `(giver, receiver)` pairs.
- **Pre-draw feasibility & math** — exact valid-draw counts (Ryser, n ≤ 14), blind Hall bottleneck reports when impossible, ranked rule damage, candidate rule suggestions, forced/dead edge counts (Dulmage–Mendelsohn) — always counts only, never names.
- **Private match-only wishlists** — wishlists, city, shipping notes and address lines are visible only to the one friend who drew that person (or the member themselves).
- **Multi-year blind history** — archive drawn runs into a series and toggle `Exclude 2024 pairs` / `Exclude 2025 pairs` without exposing history pairings; only year + pair count are returned.
- **Minimal-disruption dropout repair** — a 1-edge splice when possible, otherwise the shortest alternating augmenting path that never rewrites a locked **“I bought my gift”** assignment. If locks block a safe repair, nothing is written and the API returns `MANUAL_HOST_RESET_REQUIRED`.
- **Dual modes** — Real Mode (`/v1/*`, Cognito JWT authorizer) and a judge-friendly Demo Sandbox (`/demo/*`, no auth, isolated `DEMO#<sessionId>` keys, marked for auto-expiry via 2-hour DynamoDB TTL — DynamoDB deletes expired items asynchronously) sharing the **same Lambda engine and DynamoDB table**.
- **Fast, obvious controls** — clean dark-winter UI (with an optional light mode toggle), one-click persona buttons, a top “Next step: Lock & Draw” banner for hosts, and no blocking browser dialogs.

## Architecture

```mermaid
flowchart LR
  SPA["React SPA (Vite + TS + Tailwind)<br/>Amplify Hosting"] -->|POST /v1/* Bearer IdToken| API["API Gateway HTTP API"]
  SPA -->|POST /demo/* + X-Demo-Persona| API
  SPA -->|SignUp / InitiateAuth| COG["Cognito User Pool"]
  COG -->|JWT issuer + audience| API
  API --> LAM["Lambda secret-santa-api<br/>python3.13 · arm64 · 256 MB"]
  LAM --> DDB[("DynamoDB secret-santa-main<br/>PK/SK + GSI1 + TTL")]
  LAM --> CW["CloudWatch Logs<br/>structured whitelist"]
```

| Layer | AWS service | Notes |
| :--- | :--- | :--- |
| Frontend | **AWS Amplify Hosting** | SPA with 200 rewrite rule for deep links; manual zip deploys via `scripts/deploy-frontend.ps1` |
| Identity | **Amazon Cognito** | Email sign-up/in, JWT authorizer on `/v1/*`; public app client with `USER_PASSWORD_AUTH` + refresh |
| API | **API Gateway HTTP API** | JWT authorizer on `/v1/{proxy+}`; unauthenticated `/demo/{proxy+}`; CORS locked to localhost + Amplify origin; stage throttling 20 rps / burst 40 |
| Compute | **AWS Lambda** | Single router, `python3.13` (`arm64`), 256 MB, 15 s, zero third-party deps, **no reserved/provisioned concurrency** |
| Database | **Amazon DynamoDB** | Single table `secret-santa-main`: `PK`/`SK`, GSI1 for “my rooms”, TTL on demo items, conditional `TransactWriteItems` for draw/repair/toggle/archive |
| Observability | **CloudWatch Logs** | Whitelisted JSON records only: route, status, latency, drawVersion, blind counts — never pairs, wishlists, shipping notes or subs |

### Core algorithms (`backend/src/engine/`, pure Python, zero AWS imports)

- Randomized Kuhn augmenting-path matching + 2-switch refinement.
- `banTwoCycles`: randomized MRV backtracking with a node budget; exhaustive results are proven, budget hits return an honest `SEARCH_LIMIT_REACHED` / `UNDETERMINED`.
- Ryser permanent in Gray-code order for exact draw counting (`n ≤ 14`); constrained backtracking exact for `banTwoCycles` (`n ≤ 8`); honest upper-bound/structural labels above cutoffs.
- Dulmage–Mendelsohn via Tarjan SCC for blind `forcedPairCount` / `deadEdgeCount`.
- Minimal dropout repair: 1-edge splice → shortest alternating BFS skipping locked givers → `MANUAL_HOST_RESET_REQUIRED` when locks block; never mutates bought gifts.

## Repository layout

```
Agent.md                 Hackathon spec / Phase 0 stop gate
TODO.md                  Task checklist
docs/
  DESIGN.md              HLD/LLD, schema, API contract, algorithms, threat model
  PLAN.md                Time-boxed plan, verification gates, risks
  AWS_SETUP.md           AWS access & manual setup checklist
  WRITEUP.md             Problem, architecture, AWS fit, caveats, AI tools
  VIDEO_SCRIPT.md        Under-3-minute demo video script
backend/
  src/engine/            Pure matching engine (no AWS imports)
  src/handlers/          Lambda router, repository, workspace ops, demo seeding
  src/seed/              Demo sandbox seed data
  tests/                 61 pytest tests incl. brute-force cross-checks & fuzz
infra/                   AWS CDK v2 (TypeScript) stack
frontend/                React + Vite + TypeScript + Tailwind v4 SPA
scripts/
  deploy-frontend.ps1    Build + zip (forward-slash entries) + Amplify deploy
  seed-cognito-users.ps1 Create + admin-confirm test accounts (prints temp passwords once)
  smoke.py / smoke.ps1   Live E2E API smoke + DynamoDB key/TTL audit + CloudWatch zero-leak audit
```

## Local development & verification

Requirements: Node ≥ 20, Python ≥ 3.12 (tests were run on Python 3.14; Lambda runs 3.13), AWS CLI v2 + AWS CDK v2 for deploys.

```powershell
# Backend engine + handler tests (no AWS/boto3 needed)
python -m pip install --user pytest
python -m pytest backend/tests -q

# Infrastructure
cd infra
npm install
cdk synth
cdk bootstrap aws://<ACCOUNT_ID>/ap-south-1
cdk deploy SecretSantaStack --require-approval never --outputs-file outputs.json

# Frontend local dev (build-time env comes from infra/outputs.json)
cd ../frontend
npm install
# set VITE_API_BASE_URL, VITE_AWS_REGION=ap-south-1,
#     VITE_COGNITO_USER_POOL_ID, VITE_COGNITO_CLIENT_ID, then:
npm run dev

# Deploy SPA to Amplify (builds with outputs.json values, forward-slash zip)
../scripts/deploy-frontend.ps1

# Seed real-mode test users (prints temporary passwords once; never saved)
../scripts/seed-cognito-users.ps1

# Live smoke suite (pass seeded creds to also exercise real Cognito mode)
../scripts/smoke.ps1 -HostEmail ... -HostPassword ... `
  -Friend1Email ... -Friend1Password ... -Friend2Email ... -Friend2Password ...
```

### API quick reference

Real mode (`Authorization: Bearer <Cognito IdToken>`):
`GET /v1/me`, `POST /v1/exchanges`, `POST /v1/exchanges/{id}/join`, `GET /v1/exchanges/{id}`, `PUT /v1/exchanges/{id}/wishlist`, `PUT /v1/exchanges/{id}/rules`, `POST /v1/exchanges/{id}/draw`, `GET /v1/exchanges/{id}/my-match`, `PUT /v1/exchanges/{id}/gift-bought`, `POST /v1/exchanges/{id}/dropout`, `POST /v1/exchanges/{id}/archive`, `GET /v1/exchanges/{id}/audit`, `DELETE /v1/exchanges/{id}/members/{sub}`.

Demo mode (no JWT; `X-Demo-Persona` header on all except session creation):
`POST /demo/sessions`, then the same actions under `/demo/sessions/{sessionId}/...`.

Full route contract and DynamoDB schema: [`docs/DESIGN.md`](docs/DESIGN.md).

## Security & privacy notes

- Real-mode caller identity is read **only** from the verified API Gateway JWT claims (`sub`), never from body/query/path.
- The host has no peek route; host views, audit events, archive responses and error payloads carry blind counts only.
- Structured logger hardcodes a field whitelist; request bodies, subs, names, wishlists, shipping notes and receiver ids are never logged.
- Demo handlers only ever touch `DEMO#<sessionId>` / `DEMO_SERIES#<sessionId>` partitions; `EX#`/`SERIES#` identifiers are rejected with `403 DEMO_SCOPE_VIOLATION`, and every demo item is marked for auto-expiry via 2-hour DynamoDB TTL (DynamoDB deletes expired items asynchronously).
- No secrets are committed: Cognito test passwords are printed once by the seed script; `.env*`, `infra/outputs.json`, build artifacts and caches are gitignored.

## Honest limitations

See [`docs/WRITEUP.md`](docs/WRITEUP.md) for the full caveats, including: minimal-disruption repair is **not** zero social inference for an individual (a 1-edge splice can let a giver infer who the dropped member had), 2-cycle counting is exact only up to 8 members, draw counting falls back to structural metrics above 14 members, the host cannot leave or drop themselves, and the demo sandbox is ephemeral (marked for auto-expiry via 2-hour DynamoDB TTL; DynamoDB deletes expired items asynchronously).

## AI Tools Used

- **Command Code** — agentic coding assistant used for the full build: Phase 0 design documents, pure Python matching engine, backend Lambda handlers and tests, AWS CDK infrastructure, the React/Vite/Tailwind frontend, deployment/smoke scripts, live AWS deployment actions, browser verification, README and write-up.
- **Gemini** — used for planning, design review, and the QA/audit prompt.

No other AI coding tools were used. The human operator installed/authenticated AWS CLI via `aws login`, approved the design and provided the AWS account and GitHub account.
