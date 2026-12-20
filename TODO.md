# TODO — Secret Santa, Sorted

Deadline: **midnight IST, Dec 20, 2026** · Code freeze target: **22:30 IST** · Submission target: **23:30 IST**
Plan & time boxes: `docs/PLAN.md` · Design: `docs/DESIGN.md` · AWS setup: `docs/AWS_SETUP.md`

## Phase 0 — Design & Readiness (STOP GATE)

- [x] Read `Agent.md` fully
- [x] Write `docs/DESIGN.md` (HLD/LLD, schema, API contract, algorithms, threat model, frontend tree, limits)
- [x] Write `docs/PLAN.md` (time-boxed milestones, gates, cut list, risks)
- [x] Write `docs/AWS_SETUP.md` (tools, permissions, console steps, guardrails, approval asks)
- [x] Write `TODO.md` (this file)
- [ ] **User approval** of design choices, IaC pick, and AWS readiness
- [ ] User installs AWS CLI v2 (`aws --version`) and CDK (`cdk --version`)
- [ ] User authenticates AWS (`aws login` or profile), region `ap-south-1`, `aws sts get-caller-identity` OK
- [ ] User creates fresh public GitHub repo; remote URL shared
- [ ] `.gitignore` created (`.env*`, `*.zip`, `node_modules/`, `dist/`, `cdk.out/`, `__pycache__/`, `.pytest_cache/`); no secrets or credentials committed
- [ ] `git init`, first commit pushed to public repo (single commit on Dec 20 acceptable; or preserve Dec 17–20 dates)
- [ ] Install dev pytest: `python -m pip install --user pytest`

## Phase 1 (M1) — Engine + Tests (15:40–16:55)

Files: `backend/src/engine/*.py`, `backend/tests/test_*.py`

- [ ] `engine/model.py`: Member, rules, matrix builder (self-loops, manual exclusions, year-history merge ignoring departed members), `validate_invariants`
- [ ] `engine/solver.py`: randomized Kuhn DFS + 2-switch refinement
- [ ] `engine/solver.py`: `banTwoCycles` MRV backtracking (node budget, exhaustive n ≤ 10, `SEARCH_LIMIT` above, verify no 2-cycles)
- [ ] `engine/ryser.py`: Gray-code Ryser permanent; count modes `EXACT_RYSER` (n ≤ 14), `STRUCTURAL_FALLBACK` (n > 14), exact constrained backtracking (n ≤ 10, 2-cycle), `UPPER_BOUND_RYSER_2CYCLE` label
- [ ] `engine/decomposition.py`: giver-digraph + iterative Tarjan SCC; `forcedPairCount` (singleton SCC), `deadEdgeCount`; blind counts only; `decompositionMode`
- [ ] `engine/feasibility.py`: feasibility result, Hall bottleneck (`Z_L`/`Z_R` counts + blind message), rule-restoration toggle search, rule damage ranking, candidate ranking (exact n ≤ 10, structural proxy), all mode labels
- [ ] `engine/repair.py`: 1-edge splice fast path; shortest alternating BFS skipping locked givers; 2-cycle guard retry loop; `MANUAL_HOST_RESET_REQUIRED` with `lockedEdgesBlocking`; full invariant validation
- [ ] `backend/tests/test_solver.py`: bijection, no self-loops, no forbidden edges, history merge ignores departed, 2-cycle rule, impossible graphs, deterministic seeds
- [ ] `backend/tests/test_ryser.py`: Ryser vs brute-force permutation count for n ≤ 7 (incl. derangements `!n`)
- [ ] `backend/tests/test_decomposition.py`: DM forced/dead vs brute force n ≤ 7; Hall bottleneck vs brute force
- [ ] `backend/tests/test_repair.py`: splice, minimal BFS flip (non-path edges identical), locked refusal, 2-cycle guard, invariants
- [ ] `backend/tests/test_fuzz.py`: 100+ randomized trials (n 3..9)
- [ ] Gate: `python -m pytest backend/tests -q` green; grep confirms zero AWS/boto3 imports in `engine/`; timing check Ryser n=14 < ~1 s
- [ ] Commit + push

## Phase 2 (M2) — Backend Handlers + Tests (16:55–18:05)

Files: `backend/src/handlers/*.py`, `backend/src/seed/demo_seed.py`

- [ ] `handlers/errors.py`: error codes + HTTP status mapping
- [ ] `handlers/logging.py`: whitelisted structured logger (`eventType`, `route`, `status`, `drawVersion`, `activeCount`, `boughtCount`, `edgesFlipped`, `unaffectedCount`, `droppedCount`, `latencyMs`, `errorCode`, scope id only)
- [ ] `handlers/store.py`: key builders by scope (`EX#`/`DEMO#`, `SERIES#`/`DEMO_SERIES#`), `assert_demo_key`, DynamoDB reads/queries, draw/repair/gift-bought/archive transactions per DESIGN §2.3, injectable client
- [ ] `handlers/auth.py`: real caller sub from verified JWT claims only; demo persona validation
- [ ] `handlers/router.py`: path parsing/dispatch for `/v1/*` and `/demo/*`; JSON responses; error mapping; latency logging; limit errors
- [ ] `handlers/exchanges.py`: create, join, get ExchangeView, leave/remove (pre-draw), my rooms via GSI1
- [ ] `handlers/rules.py`: host-only rules update (pre-draw) + fresh analysis
- [ ] `handlers/wishlist.py`: own wishlist update; privacy enforcement
- [ ] `handlers/match.py`: my-match (own ASSIGN only + receiver wishlist), gift-bought toggle transaction
- [ ] `handlers/draw.py`: draw transaction (conditional drawVersion/status/memberCount, N ASSIGN puts, AUDIT put)
- [ ] `handlers/dropout.py`: dropout repair transaction (locked-edge condition, member status, ASSIGN delete/updates, AUDIT)
- [ ] `handlers/archive.py`: archive transaction + blind `pastYears` aggregation (`Select=COUNT`)
- [ ] `handlers/audit.py`: blind audit feed (`limit`)
- [ ] `handlers/demo.py` + `seed/demo_seed.py`: create session, 6 members across 6 cities (Host = Aarav · Delhi), 4 exclusions, 2024+2025 histories, wishlist samples, TTL on every demo item
- [ ] `backend/tests/test_handlers.py`: route contract statuses (400/403/404/409/422), conditional conflicts → 409, host/blind response keys
- [ ] `backend/tests/test_privacy.py`: no `receiverSub`/pair keys in host/audit responses; logger whitelist enforced
- [ ] `backend/tests/test_demo_isolation.py`: non-`DEMO#` keys and `EX#`/`SERIES#` identifiers → 403
- [ ] Gate: full pytest green; commit + push

## Phase 3 (M3) — CDK + First AWS Deploy (18:05–19:00)

Files: `infra/*`, `scripts/smoke.ps1` (initial)

- [ ] Scaffold `infra/` (CDK v2 TypeScript, `aws-cdk-lib`, `aws-cdk`); add `backend/src` asset with `handlers.router.handler`
- [ ] Stack: DynamoDB `secret-santa-main` (PK/SK, GSI1 keys-only, TTL `ttl`, RETAIN)
- [ ] Stack: Cognito user pool (email sign-up) + public app client (`ALLOW_USER_PASSWORD_AUTH`, `ALLOW_REFRESH_TOKEN_AUTH`, 60m access/id, 7d refresh)
- [ ] Stack: HTTP API with `ANY /v1/{proxy+}` + JWT authorizer (issuer + audience), `ANY /demo/{proxy+}` (no auth), CORS (localhost:5173 + Amplify origin token, `x-demo-persona`), stage throttling 20 rps / 40 burst
- [ ] Stack: Lambda `secret-santa-api` python3.13 arm64 256MB 15s, no reserved/provisioned concurrency, env vars, log group 7d retention
- [ ] Stack: Amplify app `secret-santa-sorted` + `main` branch (manual deploy) + SPA 200 rewrite regex
- [ ] Outputs: ApiUrl, UserPoolId, UserPoolClientId, AmplifyAppId, AmplifyDefaultDomain, TableName → save to `infra/outputs.json`
- [ ] `cdk bootstrap aws://<ACCOUNT_ID>/ap-south-1`
- [ ] `cdk synth` clean
- [ ] `cdk deploy SecretSantaStack --require-approval never` succeeds
- [ ] Smoke: `POST /demo/sessions` → 201; `GET /v1/me` no token → 401; CloudWatch logs only whitelisted fields
- [ ] Gate: commit + push

## Phase 4 (M4) — Frontend (19:00–21:00)

Files: `frontend/**`

- [ ] Scaffold Vite React TS + Tailwind v4 + react-router; theme tokens (slate/charcoal, pine green, amber/gold; typography); responsive dark-winter layout
- [ ] `lib/api.ts`: fetch wrappers, error normalization, auth/demo header injection
- [ ] `lib/authClient.ts`: direct Cognito IDP calls (SignUp, ConfirmSignUp, InitiateAuth USER_PASSWORD_AUTH / REFRESH_TOKEN_AUTH), sessionStorage tokens, refresh-before-expiry
- [ ] `AuthContext` + `/auth` (sign in / sign up / confirm)
- [ ] `DemoContext` + `/demo/:sessionId` layout: persistent sandbox banner, persona switcher
- [ ] `LandingPage`: pitch, zero-leak promises, `Try Demo Sandbox` (POST session → workspace), `Sign In / Create Account`
- [ ] `MyRoomsPage`: GSI-backed room list, Create exchange modal (name, budgetInr, shipByDate, banTwoCycles, optional seriesId), join by ID
- [ ] `WorkspacePage` + `ExchangeHeader` + `NavTabs` (setup, wishlist, match, host)
- [ ] `SetupView`: RosterCard, ExclusionEditor (+ mutual add), YearToggleList with pair counts, BanTwoCyclesToggle, FeasibilityBadge, MathPanel (count + mode chips, bottleneck, rule damage, candidate rules, forced/dead counts + tooltips)
- [ ] `WishlistView`: PrivacyNote, wishlist items editor, shipping note/address, save
- [ ] `MatchView`: MatchCard (receiver, route arrow, budget, wishlist read-only, bought toggle, reassigned notice, inference tooltip), pre-draw EmptyState
- [ ] `HostView`: DrawPanel (confirm, impossibility/409 handling), DropoutPanel (member select, repair metrics, locked-edge alert), ArchivePanel, AuditFeed
- [ ] Loading/error/empty states; 403/409/422 handling; demo persona switch refetch
- [ ] `npm run build` green with deployed env vars
- [ ] Local manual walkthrough (demo full flow + real sign-in)
- [ ] Gate: commit + push

## Phase 5 (M5) — Live Deploy + E2E Smoke + Log Audit (21:00–21:35)

Files: `scripts/deploy-frontend.ps1`, `scripts/seed-cognito-users.ps1`, `scripts/smoke.ps1`

- [ ] `seed-cognito-users.ps1`: create + admin-confirm 2–3 test accounts, print temp passwords once (not persisted)
- [ ] `deploy-frontend.ps1`: build with CDK outputs, zip `dist`, Amplify create-deployment/upload/start-deployment/poll, verify
- [ ] Live URL checks: `/` 200; SPA asset 200; direct `/demo` 200 (rewrite works)
- [ ] `smoke.ps1` full: demo create → rules toggle (math changes) → draw → my-match → wishlist privacy negative → gift-bought → dropout repair (incl. locked-edge case) → archive → audit; real mode sign-in → create → join → draw; 401/403 negative cases; host response key scan
- [ ] CloudWatch zero-leak audit: no receiverSub/pairs/wishlists/addresses/emails in logs
- [ ] Verify one demo item has `ttl` via AWS CLI; verify DEMO# keys only for demo; EX# keys only via real mode
- [ ] Gate: all green; commit + push

## Phase 6 (M6) — README, Write-Up, Video (21:35–22:30)

- [ ] `README.md`: overview, live URL, architecture, local dev, deploy, tests, limits, screenshots/GIF if time
- [ ] `docs/WRITEUP.md`: problem, architecture, AWS services & where they fit, zero-leak design, honest caveats (reassignment inference, 2-cycle counting limits, structural fallback >14, demo TTL, host cannot leave, seriesId sharing), **every AI coding tool used**
- [ ] Demo video script: under 3 min; **visibly show AWS** (console/CLI: DynamoDB items, Lambda, CloudWatch, Cognito, API GW, Amplify) + full demo flow
- [ ] Record, upload public/unlisted, verify link in incognito
- [ ] Final README links (live URL + video); repo public; commit dates Dec 17–20
- [ ] Gate: commit + push

## Phase 7 — Freeze & Submit (22:30–23:30)

- [ ] **CODE FREEZE 22:30** (only demo-blocking fixes after)
- [ ] Re-run `scripts/smoke.ps1` from live URL
- [ ] Fresh incognito test of `/` and `/demo` full flow
- [ ] Secret scan of repo (`git grep` for keys/passwords/tokens); confirm `.env` absent from history
- [ ] Confirm AWS resources in `ap-south-1` all under `secret-santa-*`; no reserved/provisioned concurrency
- [ ] Submit: repo URL, live AWS URL, video URL, write-up; confirm receipt with 30 min buffer before midnight
