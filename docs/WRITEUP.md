# Secret Santa, Sorted — Project Write-Up

**Live app:** https://main.d2n9m9y3pc6bsl.amplifyapp.com
**Demo video (under 3 min):** _[paste YouTube URL here once recorded]_
**Repo:** https://github.com/Stormn13/secret-santa-sorted
**Region:** AWS `ap-south-1` (Mumbai)

## The problem

Secret Santa is a trust problem disguised as a party game. Organizers usually see the whole pairing table, wishlists leak into group chats, rules like “don’t pair these two” make draws silently impossible, and a late dropout either blows up the exchange or forces the organizer to peek at assignments to repair it.

**Secret Santa, Sorted** makes the matching itself the source of truth: a deterministic, provably validated engine that enforces the rules, reports impossible draws before anyone commits, protects private wishlists, and lets a host repair a late dropout without ever learning the pairings — including their own (until they open their own match card).

## What we built

- A **React + TypeScript + Tailwind** SPA hosted on **AWS Amplify Hosting**, with two modes:
  - **Real Mode** (`/v1/*`): Cognito email sign-up/sign-in, JWT-authorised API, persistent exchanges, multi-year series history, “My Rooms”.
  - **Demo Sandbox** (`/demo/*`): no sign-up, seeded with 6 friends across Delhi, Mumbai, Bengaluru, Pune, Jaipur and Hyderabad, mutual exclusions, 2024 + 2025 blind archives, sample wishlists, a persona switcher, and a persistent `SANDBOX DEMO — Not for real Secret Santa runs` banner. Runs the **exact same Lambda engine and DynamoDB table** as Real Mode, isolated in `DEMO#<sessionId>` keys and marked for auto-expiry via 2-hour DynamoDB TTL (DynamoDB deletes expired items asynchronously).
- A **pure Python matching engine** (`backend/src/engine/`, zero AWS imports):
  - Randomized Kuhn perfect matching + 2-switch refinement.
  - `banTwoCycles` via bounded randomized MRV backtracking; proven infeasible vs honest `SEARCH_LIMIT`.
  - Exact draw counting via **Ryser’s formula in Gray-code order** (`n ≤ 14`); exact 2-cycle-constrained backtracking (`n ≤ 8`); clearly labelled upper-bound and structural fallbacks above the cutoffs.
  - **Dulmage–Mendelsohn** decomposition using iterative Tarjan SCC, exposed only as blind `forcedPairCount` / `deadEdgeCount`.
  - **Hall bottleneck** violation counts extracted from alternating reachability when no perfect matching exists.
  - **Minimal-disruption dropout repair**: 1-edge splice → shortest alternating BFS that skips locked (gift-bought) givers → `MANUAL_HOST_RESET_REQUIRED` without writing anything when locks block.
- A **single router Lambda** (`python3.13`, `arm64`, 256 MB, 15 s, no third-party deps, no reserved/provisioned concurrency) with explicit JSON contracts, conditional transactions, and a whitelisted structured logger.
- **DynamoDB single-table design** (`secret-santa-main`): `PK`/`SK` for exchange meta, members+wishlists, exclusions, assignments, blind audit events, and series history; GSI1 for “my rooms”; TTL for demo items; `TransactWriteItems` with conditional expressions for draw, repair, gift-bought toggles and archives.

## Where AWS fits

| AWS service | Role in the product |
| :--- | :--- |
| **AWS Amplify Hosting** | Serves the Vite/React SPA at `https://main.d2n9m9y3pc6bsl.amplifyapp.com` with an SPA `200` rewrite so `/demo/...` and `/app/...` deep links refresh cleanly. Deployed by script (`scripts/deploy-frontend.ps1`) with a custom forward-slash zip fix for Windows. |
| **Amazon Cognito User Pool** | Real-mode identity: email sign-up/sign-in, JWT `IdToken` returned to the SPA via Cognito IDP JSON API (`USER_PASSWORD_AUTH` + refresh). Public app client; admin-confirmed test users seeded by script. |
| **Amazon API Gateway (HTTP API)** | Two front doors on one API: `/v1/{proxy+}` protected by a Cognito JWT authorizer (issuer + audience) and `/demo/{proxy+}` open but throttled (stage: 20 rps / 40 burst). CORS locked to `http://localhost:5173` and the Amplify origin; allows `x-demo-persona`. |
| **AWS Lambda** | One Python 3.13 arm64 router handles all routes; the pure matching engine and handlers live in the same zero-dependency asset (boto3 is provided by the runtime). No reserved/provisioned concurrency (new accounts default to a 10-concurrency limit). |
| **Amazon DynamoDB** | On-demand single table with `PK/SK`, GSI1 (`KEYS_ONLY`) for user→rooms, TTL attribute for demo auto-expiry, conditional `TransactWriteItems` for atomic draw/repair/toggle/archive (including a `giftBought = false` guard inside repair transactions so a bought gift can never be rewritten). |
| **Amazon CloudWatch Logs** | Structured JSON request records with a hardcoded field whitelist (`eventType`, `route`, `method`, `status`, `latencyMs`, `mode`, `scopeId`, `errorCode`, `errorType`, blind counters). 7-day retention. A zero-leak audit is part of the smoke suite. |

## Zero-leak design (what the host can and cannot see)

- `callerSub` in Real Mode is always read from the verified JWT claim (`requestContext.authorizer.jwt.claims.sub`); it is never taken from a body, query or path.
- There is no “peek” route: the host is an ordinary member with a host flag. Host-only endpoints return `ExchangeView` (roster, rules, blind analysis, audit), never `ASSIGN#` rows.
- `GET /v1/exchanges/{id}/my-match` reads only `ASSIGN#<callerSub>` and then the single receiver’s wishlist. Everyone else gets `404` pre-draw or `403` if not an active member.
- Wishlist/shipping fields live on the member item but response builders project only public fields for the roster; private fields are returned only for self or the caller’s assigned receiver.
- Draw, repair, gift-bought and archive use conditional DynamoDB transactions; conflicts map to `409 STALE_STATE` and never partially write.
- Blind audit items store only counts (`activeCount`, `boughtCount`, `edgesFlipped`, `unaffectedCount`, `droppedCount`, `drawVersion`, timestamp) — no subs, names, or pair tuples. Stored audit items are asserted key- and value-blind in tests.
- Demo routes resolve scope strictly from a validated 24-hex `sessionId`, reject any `EX#`/`SERIES#` identifier or `exchangeId`/`seriesId` body/query field with `403 DEMO_SCOPE_VIOLATION`, and a store-level guard rejects forged non-demo partitions. Every demo item carries a TTL.
- CloudWatch logging uses a whitelist; the smoke suite scans recent log records to confirm no non-whitelisted keys and no sensitive markers (wishlist text, note, address, demo subs, `receiverSub`).

## Verification we ran

- **61 pytest tests** (engine + handlers + privacy + demo isolation), including:
  - Ryser permanent vs brute-force permutation counts for `n ≤ 7` (including derangements `!n`).
  - Dulmage–Mendelsohn forced/dead edge counts vs brute-force enumeration of all matchings for `n ≤ 7`.
  - Hall bottleneck counts vs brute force.
  - Repair tests: fast splice, blocked-splice minimal alternating flip preserving all non-path edges, locked-giver refusal, 2-cycle guard, `G_D == R_D` case.
  - 140-trial fuzz suite plus random matrix and history fuzzing; zero AWS imports in `engine/`.
  - Privacy invariant tests: host/member/audit response key scans; stored audit item scan; structured logger whitelist.
  - Demo isolation tests: all sandbox items under `DEMO#`/`DEMO_SERIES#` with TTL; real key attempts 403; cross-session and real-series isolation.
- **Timing checks:** Ryser `n=14` ~22 ms in-process; full `n=10` analysis ~0.1 s; `n=14` analysis ~0.1 s (structural candidate ranking).
- **Live smoke suite (`scripts/smoke.py` + `scripts/smoke.ps1`):**
  - 150 API assertions across the full demo flow (year toggle math, banTwoCycles exact count, draw, 2-cycle/locked behavior, wishlist privacy per persona, gift-bought, dropout repair, archive, audit, scope guards) and the full real Cognito flow (3 seeded users, create/join, draw, my-match, gift-bought, dropout, archive, GSI1 my-rooms).
  - DynamoDB scan audit: every demo item has TTL, real items have none, only `DEMO#`/`DEMO_SERIES#`/`EX#`/`SERIES#` key prefixes exist.
  - CloudWatch audit: structured records from the smoke run use whitelisted keys only and contain no sensitive markers.
- **Browser verification (Playwright):** landing → Try Demo Sandbox → toggle 2024 exclusions (116 → 29 valid draws, −87 damage) → draw → persona switch → private match card → gift-bought toggle → locked-edge repair refusal (422 message, no mutation) → unlock → repair (2 edges flipped, 3 unaffected, draw v2) → archive (5 pairs into 2026 history, blind) → real-mode Cognito sign-in and My Rooms.

## UX iteration after a simulated usability review

An OpenUXSim pass on the first deployment scored 2.2/10 and surfaced three real usability faults:
1. **“Lock & Draw” looked broken** — the action was gated behind a native `window.confirm` dialog, which automated/simulated users (and impatient humans) experienced as a no-op.
2. **Persona switching used a native `<select>`** — clicking it looked unresponsive in simulated sessions.
3. **The main action was buried under long rules/math content**, and several personas disliked the forced dark theme.

We fixed all three and redeployed:
- **No native dialogs anywhere**: Lock & Draw, Mark Dropped Out → Repair, and Remove/Leave execute immediately on click (with loading/success/error states).
- **One-click persona buttons** replace the dropdown; every demo persona is visible under the room header with the active one highlighted.
- **A “Next step” banner** at the top of the room shows the primary **Lock & Draw** button (or “Fix rules in Setup” when infeasible) without scrolling; after drawing, a banner offers **Open My Match** / **Host Control**.
- **Collapsible math details** (rule impact and suggested rules) keep the setup page compact while the feasibility badge and valid-draw count stay visible.
- **Optional light mode toggle** in the top bar (dark winter theme remains the default), softer body contrast, and larger base text.
- Re-verified with Playwright (Try Demo → immediate Lock & Draw → one-click persona switch → My Match → theme toggle, zero console errors).

## Final design pass

A second visual pass moved the UI to a restrained, Apple-inspired system: neutral ramps with a single pine accent, quiet hairlines and no decorative shadows. The landing page was rebuilt around a live match-card preview, the AWS stack, the five privacy guarantees and a three-step flow; the workspace got a reflowed room header with inline meta, a segmented persona control, and a compact next-step banner. Verified in Playwright against both the dev server and the live Amplify URL (year toggle 116 → 29, Lock & draw, persona switch, private match card, gift-bought toggle, light mode, dropout repair flipping 2 edges with 3 untouched, blind archive of 5 pairs) with zero console errors; the live smoke suite re-ran green (94 demo checks, 0 failures) with the DynamoDB TTL/key and CloudWatch zero-leak audits passing.

## Honest caveats & limitations

- **Minimal disruption is not zero social inference.** If a member drops out, a 1-edge splice lets the giver assigned to them observe that they now have the dropped member’s receiver, and thus infer who the dropped member originally had. We state this in the UI and docs rather than claiming mathematically zero inference. The host and the group never see pairs, and audit data remains blind.
- **Counting cutoffs.** Exact draw counts via Ryser are limited to `n ≤ 14`; above that the API returns `countMode: "STRUCTURAL_FALLBACK"` with `validDrawCount: null` and structural ranking only. With “No mutual swaps” enabled, Ryser counts all bijections before the 2-cycle filter and is labelled as an **upper bound** for `n > 8`; exact constrained backtracking is used only up to 8 members (with a node budget; budget exhaustion falls back to the labelled upper bound). Candidate rule ranking is exact up to 10 members without the 2-cycle ban, upper-bound deltas up to 14 with the ban, and structural proxy above that.
- **Feasibility under `banTwoCycles` can be undetermined.** For `n > 8` with the 2-cycle ban, feasibility uses a bounded search; exhausting the node budget returns `UNDETERMINED` / `SEARCH_LIMIT_REACHED` rather than a false impossible/possible claim. Draws fail safely with `422 SEARCH_LIMIT_REACHED`.
- **Max 40 members** per exchange (keeps transactions within DynamoDB’s 100-item `TransactWriteItems` limit).
- **Host cannot leave or be dropped** (`403 HOST_CANNOT_LEAVE` / `HOST_CANNOT_BE_DROPPED`) so every exchange keeps a host; the host still participates blindly and has their own assignment row.
- **Multi-year series linking is by `seriesId`** (optional at exchange creation; defaults to the exchange’s own id). Anyone who knows a `seriesId` can link a new exchange to it; series history rows are never returned as pairs, only year + pair count, and are used server-side to build year exclusions.
- **Auth choices.** The SPA talks directly to the Cognito IDP JSON API with `USER_PASSWORD_AUTH` (TLS) + refresh tokens stored in `sessionStorage` to avoid Amplify JS bundle/polyfill weight. This trades SRP’s client-side password proof for a simple zero-dependency client; acceptable for the hackathon and easy to swap. Real sign-up uses Cognito email verification; the seeded test accounts were admin-confirmed by script (temporary passwords printed once and not committed).
- **Demo sandbox is ephemeral** — every demo item is marked for auto-expiry via 2-hour DynamoDB TTL (DynamoDB deletes expired items asynchronously), and a new session resets it; the host persona is `Host — Aarav · Delhi`. It is clearly marked `SANDBOX DEMO — Not for real Secret Santa runs`.
- **Operational scope.** Single region (`ap-south-1`), single stack, CloudWatch 7-day retention, stage throttling 20 rps / 40 burst, no VPC, no reserved/provisioned concurrency, no payments/UPI, no shipping integrations, no LLM chatbot. Smoke tests left several `Smoke Exchange` rooms under the seeded `santa.host@example.com` account; they are harmless test artifacts.
- **Windows deploy nuance.** PowerShell 5.1 `Compress-Archive` writes backslash zip entries (which Amplify treats as flat filenames), so `deploy-frontend.ps1` builds the zip with explicit forward-slash entries via .NET.

## AI coding tools used

- **Command Code** — agentic coding assistant used for the full build: Phase 0 design documents, pure Python matching engine, backend Lambda handlers and tests, AWS CDK infrastructure, the React/Vite/Tailwind frontend, deployment/smoke scripts, live AWS deployment actions, browser verification, README and this write-up.
- **Gemini** — used for planning, design review, and the QA/audit prompt.

No other AI coding tools were used. The human operator installed/authenticated AWS CLI via `aws login`, approved the design and provided the AWS account and GitHub account.
