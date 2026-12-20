# Secret Santa, Sorted — Time-Boxed Implementation Plan

Anchor: **Sunday, Dec 20, 2026, 15:05 IST** (checked at Phase 0). Hard deadline: **00:00 IST tonight** (8h55m available). Target: **code freeze 22:30 IST**, submission complete **23:30 IST** (30 min hard buffer before midnight).

> Every milestone has a **verification gate**. Do not start the next milestone until the gate passes (or an explicit cut is recorded). Push to GitHub after each green gate so commits are dated Dec 20, 2026 and history exists.

## Milestone Overview

| # | Window (IST) | Duration | Deliverable | Verification gate |
| :- | :--- | :--- | :--- | :--- |
| **P0** | 15:05–15:40 | 35m | Phase 0 docs + user approval + tool installs + GitHub repo | User approves; `aws sts get-caller-identity` OK; `cdk --version` OK; empty public repo exists |
| **M1** | 15:40–16:55 | 75m | Pure engine + tests | `pytest backend/tests -q` all green incl. 100+ fuzz, Ryser/DM brute-force cross-checks, repair locked-refusal |
| **M2** | 16:55–18:05 | 70m | Lambda router + handlers + fake-store tests | Handler tests green; route matrix (200/403/404/409/422) covered; demo isolation + privacy tests green |
| **M3** | 18:05–19:00 | 55m | CDK stack + **first real AWS deploy** (backend) | `cdk deploy` success; `POST /demo/sessions` via deployed API returns 201; `/v1/me` without token returns 401; CloudWatch log scan clean |
| **M4** | 19:00–21:00 | 120m | Frontend (all 5 views + landing + real auth + demo persona switcher) | `npm run build` green; local browser walkthrough of full demo flow + real sign-in |
| **M5** | 21:00–21:35 | 35m | Amplify live deploy + E2E smoke + CloudWatch zero-leak audit | Live Amplify URL 200; `/demo` refresh works (SPA rule); `scripts/smoke.ps1` green; log audit finds no pairs/subs/wishlists |
| **M6** | 21:35–22:30 | 55m | README, write-up (AI tools disclosed), <3-min video | Video public/unlisted; write-up includes AWS + honest caveats; repo public & clean |
| **P7** | 22:30–23:30 | 60m | Freeze, verification, submission buffer | Final smoke from live URL; submission form complete; code freeze 22:30 (only demo-blocking fixes after) |

## P0 — Phase 0: Design & Readiness (15:05–15:40)

- [x] Read `Agent.md` fully.
- [x] Write `docs/DESIGN.md`, `docs/PLAN.md`, `TODO.md`, `docs/AWS_SETUP.md`.
- [ ] **User approves** design choices, CDK/IaC pick, schema, API contract, and cut list.
- [ ] User installs missing tools **in parallel** (see `docs/AWS_SETUP.md`): AWS CLI v2, CDK (`npm i -g aws-cdk`), runs `aws login`/`aws configure` (region `ap-south-1`), verifies `aws sts get-caller-identity`.
- [ ] User creates fresh **public** GitHub repo (e.g., `secret-santa-sorted`) and provides the remote URL; first commit pushed.
- [ ] User confirms AWS account/credits, `ap-south-1`, Free Tier, and that reserved/provisioned Lambda concurrency is untouched (we do not set any).

Note: tool installation is the critical-path risk. If approval arrives by 15:40, installs run alongside M1/M2, so AWS CLI must be ready by **18:05** at the latest.

## M1 — Engine + Tests (15:40–16:55, 75m)

Files: `backend/src/engine/{model,solver,ryser,decomposition,feasibility,repair,invariants}.py`, `backend/tests/test_{solver,ryser,decomposition,repair,fuzz}.py`.

1. (10m, 15:40–15:50) `model.py`: `Scope`, `Member`, `ForbiddenRule`, `MatchResult`, `HallBottleneck`, `RepairResult`; admissibility matrix builder (self-loops, manual exclusions, year-history merge ignoring departed members); `invariants.validate`.
2. (15m, 15:50–16:05) `solver.py`: randomized Kuhn + 2-switch; `banTwoCycles` MRV backtracking with node budget + honest `INFEASIBLE` / `SEARCH_LIMIT`.
3. (15m, 16:05–16:20) `ryser.py`: Gray-code Ryser permanent; constrained backtracking count for `banTwoCycles` (n ≤ 10); explicit count modes.
4. (10m, 16:20–16:30) `decomposition.py`: giver-digraph + iterative Tarjan SCC; forced/dead counts only; mode labels.
5. (15m, 16:30–16:45) `feasibility.py`: feasibility result, Hall bottleneck via alternating reachability (`Z_L`/`Z_R`), rule-restoration search, rule damage + candidate ranking with exact/structural modes and caps.
6. (10m, 16:45–16:55) `repair.py`: fast splice, shortest alternating BFS with lock skipping, 2-cycle guard, manual-reset result; full invariant validation before return.

Gate: `python -m pytest backend/tests -q` → all green; fuzz ≥ 100 trials; brute-force cross-checks for n ≤ 7 pass; timing sanity check: Ryser n=14 under ~1 s in-process.

## M2 — Backend Handlers + Tests (16:55–18:05, 70m)

Files: `backend/src/handlers/*.py`, `backend/src/seed/demo_seed.py`, `backend/tests/test_{handlers,privacy,demo_isolation}.py`, `backend/requirements-dev.txt` (pytest only).

1. (10m) `errors.py`, `logging.py` (whitelisted structured logger), `store.py` (key builders, scope guard, DynamoDB queries/transactions with injected client for tests).
2. (10m) `auth.py` (JWT claims extraction; demo persona validation) + `router.py` (path parsing, dispatch, JSON responses, error mapping, latency logging).
3. (20m) `exchanges.py`, `rules.py`, `wishlist.py`, `audit.py`, `match.py` (`my-match`, `gift-bought`), `archive.py` (history aggregation via COUNT).
4. (15m) `draw.py`, `dropout.py` (transaction payloads from DESIGN §2.3), `demo.py` + `seed/demo_seed.py` (6 members, 4 exclusions, 2024/2025 histories, sample wishlists, 2h TTL).
5. (15m) Handler tests with fake in-memory store: contract shapes, status codes (400/403/404/409/422), host-is-blind (no pair keys in any host response), wishlist access (self or assigned giver only), demo scope rejection with 403, 2-hour TTL fields present on every demo item, condition-failure → 409.

Gate: all pytest green; grep check that `engine/` has zero `boto3`/`aws` imports; push commit.

## M3 — CDK + First AWS Deploy (18:05–19:00, 55m)

Files: `infra/{bin/app.ts,lib/secret-santa-stack.ts,cdk.json,package.json,tsconfig.json}`, `.gitignore`, `scripts/smoke.ps1` (initial API smoke).

1. (10m, 18:05–18:15) Scaffold `infra/`, install `aws-cdk-lib` + `aws-cdk`, define stack per DESIGN §2.2 (table, GSI, TTL, user pool/client, HTTP API, JWT authorizer, routes, throttling, CORS incl. Amplify origin token, Lambda arm64 python3.13, Amplify app + branch + SPA rule, outputs).
2. (15m, 18:15–18:30) `cdk bootstrap aws://<ACCOUNT_ID>/ap-south-1` and `cdk synth`; fix type/token errors locally.
3. (20m, 18:30–18:50) `cdk deploy --require-approval never` (backend + Amplify resources; frontend not built yet). Record outputs to `infra/outputs.json`.
4. (10m, 18:50–19:00) API smoke: `POST <ApiUrl>/demo/sessions` → 201; `GET <ApiUrl>/v1/me` (no token) → 401; invalid JWT → 401; CloudWatch log group exists and shows only whitelisted fields.

Gate: deploy succeeds, smoke passes, outputs committed (no secrets). Push commit.

## M4 — Frontend (19:00–21:00, 120m)

Files: `frontend/src/**`, `frontend/{index.html,vite.config.ts,package.json,tsconfig.json,amplify.yml}`.

1. (10m, 19:00–19:10) Scaffold Vite React TS + Tailwind v4 (`@tailwindcss/vite`) + react-router; theme tokens/fonts; `lib/api.ts` (`authedFetch`, `demoFetch`, error normalization).
2. (10m, 19:10–19:20) `lib/authClient.ts` (Cognito IDP fetch calls) + `AuthContext` + `AuthPage`; `DemoContext`.
3. (20m, 19:20–19:40) `LandingPage`, `ThemeShell`, `MyRoomsPage` + `CreateExchangeModal`.
4. (35m, 19:40–20:15) `WorkspacePage` + `SetupView` (roster, exclusions, year toggles, banTwoCycles, feasibility badge, MathPanel: count/mode, bottleneck, rule damage, candidates, forced/dead) + `WishlistView`.
5. (20m, 20:15–20:35) `MatchView` (card, route arrow, wishlist read-only, bought toggle, reassigned notice, inference tooltip) + `HostView` (draw, dropout repair, archive, audit feed) + `DemoLayout` banner/persona switcher.
6. (20m, 20:35–20:55) Wiring polish: loading/error/empty states, 403/409/422 handling, responsive dark-winter styling; demo persona switching re-fetch.
7. (5m, 20:55–21:00) `npm run build` with env vars against deployed API.

Gate: build green; local dev walkthrough of the full demo path (create session → toggle year → see math change → draw → persona switch → my-match → bought toggle → dropout repair → audit → archive) and real sign-up/sign-in flow.

## M5 — Amplify Live Deploy + E2E Smoke + Log Audit (21:00–21:35, 35m)

Files: `scripts/deploy-frontend.ps1`, `scripts/seed-cognito-users.ps1`, `scripts/smoke.ps1` (full).

1. (10m) Run `seed-cognito-users.ps1` (create + admin-confirm 2 real test users; temp passwords printed once; not saved to repo).
2. (10m) Run `deploy-frontend.ps1`: build with CDK outputs → zip `dist` → Amplify `create-deployment` → upload zip → `start-deployment` → poll job → GET `https://main.<appId>.amplifyapp.com` (200) and `/demo` (200 via SPA rewrite).
3. (10m) Full `smoke.ps1` against live URL: demo session create, rules toggle, draw, my-match, wishlist access rule (other persona gets 403/no leakage), gift bought, dropout repair, archive, audit feed; real mode: sign-in token, create exchange, join, rules, draw; negative: no-token 401; demo scope violation 403; host response key scan for forbidden keys.
4. (5m) CloudWatch audit: pull recent log events; assert none contain `receiverSub`, `giftBought` per-sub traces, wishlist text, `addressLine`, emails; verify demo TTL present by reading one demo item via AWS CLI.

Gate: live URL works; all smoke checks pass; log audit clean. Push commit.

## M6 — README, Write-Up, Video (21:35–22:30, 55m)

1. (15m, 21:35–21:50) `README.md`: what it is, screenshots/short GIF optional if time, architecture diagram, local dev, deploy steps, env vars, test commands, limits.
2. (15m, 21:50–22:05) `docs/WRITEUP.md`: problem, architecture, where AWS fits (DynamoDB single-table, Cognito, HTTP API JWT, Lambda arm64, Amplify, CloudWatch, TTL), zero-leak design, honest caveats (reassignment inference, 2-cycle counting limits, structural fallback >14, demo TTL, host cannot leave, seriesId sharing), **every AI coding tool used** (list exactly what was used).
3. (15m, 22:05–22:20) Record <3-min demo video: landing → `/demo` sandbox banner → year toggle changes math → draw → persona switch → my-match/wishlist privacy → gift bought → dropout repair with locked edge → blind audit; visibly show AWS console/CLI (DynamoDB items, Cognito, Lambda, CloudWatch) and architecture slide; upload public/unlisted; verify link in incognito.
4. (10m, 22:20–22:30) Final README links (live URL, video), public repo visibility check, commit.

Gate: repo public, all commits Dec 20, live URL verified, video link verified, write-up complete.

## P7 — Buffer & Submission (22:30–23:30)

- **Code freeze 22:30** (only demo-blocking fixes allowed after; commit each fix).
- 22:30–22:50 Re-run full smoke from live URL + fresh incognito browser check of `/` and `/demo`.
- 22:50–23:10 Fix any demo-blocking issue; verify no secrets in git (`git grep` for keys/passwords).
- 23:10–23:30 Submit with 30 min hard buffer before midnight; confirm submission confirmation.

## Cut List (apply in order if a milestone slips)

1. CandidateRuleList exact ranking → structural proxy only (already designed).
2. Landing decorative visuals → simpler gradient/typography.
3. ArchivePanel UI polish and optional archive re-archive tests.
4. Demo audit polling → refresh button only.
5. Skip optional GitHub-connected Amplify (`amplify.yml` remains for later).
6. Reduce video length (≤ 2 min) but keep AWS-visible segment.

Never cut: demo sandbox, zero-leak isolation, host-is-blind invariant tests, live deploy verification, video, AI-tools disclosure.

## Risk Register

| Risk | Trigger | Response |
| :--- | :--- | :--- |
| AWS CLI/CDK install late | Not ready by 18:05 | Install AWS CLI v2 MSI directly; CDK via `npx aws-cdk`; reorder M4 before M3 only if deploy still blocked; pressure user to finish setup |
| CDK bootstrap/deploy failure (IAM/unknown) | `cdk deploy` errors | Read exact CloudFormation event; fix smallest scope; redeploy; do not hand-edit console resources |
| Python 3.14 local vs 3.13 Lambda syntax drift | Local tests pass, Lambda import fails | Target 3.12-compatible syntax; smoke tests hit every route; check CloudWatch import errors immediately after M3 |
| Lambda 10-concurrency limit exhausted during demo traffic | Throttles under load | Stage throttling 20 rps; demo endpoints lightweight; no reserved/provisioned concurrency |
| Amplify manual deploy mismatch | 404 on assets or `/demo` refresh fails | Verify rewrite regex on `CfnApp`; check deployment job status; test both `/` and direct `/demo` |
| Ryser/backtracking latency in Lambda | Request near 15s timeout for n = 14 | Keep exact caps (n ≤ 14, n ≤ 10 constrained, candidate ranking n ≤ 10); measure in M1; fall back to structural above caps |
| Clock slippage | Midpoint check at 19:00 behind by >30m | Apply cut list; drop non-essential UI polish; protect M3/M5 deploy and M6 video time |
| Grocery of secrets in git | `.env` or passwords staged | `.gitignore` first; scan before every push; passwords only printed by script |
