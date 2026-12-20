# Agent.md — Secret Santa, Sorted (WeMakeDevs × AWS Winter Hacks)

> **CRITICAL STOP GATE — READ FIRST**
> Do **NOT** start writing application code or deploying AWS resources immediately.
> Your first response MUST execute **Phase 0 (Design & Readiness)** only:
> 1. Review this entire spec carefully.
> 2. Produce **High-Level Design (HLD)** and **Low-Level Design (LLD)** decisions with explicit trade-offs (`docs/DESIGN.md`).
> 3. Produce a time-boxed **Implementation Plan** (`docs/PLAN.md`) and a concrete **Todo List** (`TODO.md`) calibrated to the remaining time before **midnight IST today (Dec 20, 2026)**.
> 4. Output a clear **AWS Access & Manual Setup Checklist** listing every credential, permission, CLI step, and console action you need from the user before running any deploy command.
> 5. **Pause and ask the user to approve** your design choices, IaC pick, and AWS readiness before proceeding to Phase 1.

---

## 1. Mission & Hackathon Constraints

- **Event:** WeMakeDevs × AWS Winter Hacks (Bharat Builds Tour — Event 03).
- **Hard Deadline:** **Sunday, December 20, 2026, at midnight IST** (approx. 9.5 hours remaining from 2:34 PM IST). Ship lean, deployed, working software — cut stretch features before risking the deadline.
- **Required Deliverables:**
  1. Fresh **public GitHub repository** (all commits dated within Dec 17–20, 2026).
  2. Live **deployed AWS URL** (working without requiring judges to create accounts, via `/demo`).
  3. **Under-3-minute YouTube demo video** (public/unlisted; must **visibly show AWS in action** — judges do not hold live calls).
  4. Short **project write-up** covering the problem, architecture, where AWS fits, honest caveats/limitations, and **every AI coding tool used**.
- **Design Aesthetic:** Clean, minimalist dark winter theme (slate/charcoal base, muted pine green, warm amber/gold accents, sharp typography). Avoid cluttered holiday clipart.
- **Environment:** Developer machine runs Windows (keep scripts cross-platform or provide PowerShell + Bash equivalents where relevant; assume Python 3.12+, Node >= 20).

---

## 2. Product Overview — What We Are Building

**Secret Santa, Sorted** is a multi-city, **zero-leak** Christmas gift exchange web app where **nobody — not even the organizer — can see who drew whom**.

### Core Promises
1. **Zero Organizer God-Mode:** The host creates the room, configures rules, and triggers the draw/repairs — but participates blindly like everyone else. There is no admin screen, API route, or log that exposes `(giver, receiver)` pairs.
2. **Pre-Draw Feasibility & Math Recommendations:** Adding off-limits rules or toggling past-year exclusions immediately reports whether a valid draw exists, counts how many valid draws remain (exact for small N), warns about *mathematically forced* pairings without revealing names, and ranks which rules eliminate the most pairs.
3. **Private, Match-Only Wishlists & Shipping:** Wishlists, city, and delivery addresses are invisible to the group — only the single friend who drew that person can read them.
4. **Multi-Year Saved Pair History (Blind):** Past runs (`2024`, `2025`, etc.) are stored per series so the host can toggle year checkboxes (`Exclude 2025 pairs`, `Exclude 2024 pairs`) without ever seeing the historical pairings.
5. **Minimal-Disruption Late Dropout Repair:** If someone drops out late, the engine repairs the graph by changing the fewest possible assignments while protecting anyone who already toggled **"I bought my gift"**, and logs only blind metrics (`edgesFlipped`, `unaffectedCount`, `drawVersion`).

### Dual Operating Modes
- **Real Mode (`/`, Cognito JWT Required):**
  - `callerSub` is **always** read from the verified API Gateway JWT authorizer claim — never from request body, query params, or path params.
  - Strict isolation: `403` on any `ASSIGN#` row that doesn't belong to `callerSub`, and `403` on wishlists/addresses unless `callerSub` is that member's assigned giver (or the member themselves).
- **Demo Sandbox (`/demo`, Auth-Free for Judges):**
  - Uses the **exact same Lambda matching engine and DynamoDB table**, isolated strictly inside `DEMO#<sessionId>` partition keys with a **DynamoDB TTL** (~2-hour auto-expiry).
  - Persistent banner: **`SANDBOX DEMO — Not for real Secret Santa runs`**.
  - Persona switcher (`Host`, `Aarav · Delhi`, `Meera · Mumbai`, etc.) so judges test everything in one browser tab without signing up.
  - Pre-seeded with **6 friends across Indian cities** (Delhi, Mumbai, Bengaluru, Pune, Jaipur, Hyderabad), **realistic exclusions**, and **2024 + 2025 blind past-run archives** so year checkboxes immediately change the math.
  - **Hard isolation rule in Lambda:** Demo endpoints may **only** read/write `DEMO#` keys (and demo-scoped history); any attempt to pass an `EX#` or `SERIES#` ID returns `403`.

### 5 Tight Views
1. **Landing & Sign-In:** One-screen pitch + `Try Demo Sandbox` (goes to `/demo`) vs. `Sign In / Create Account` (Cognito).
2. **Room Setup / Lobby (Pre-Draw):** Exchange name, INR budget cap, ship-by date, member roster with city badges, **blind past-year checkboxes** (showing year + pair count only), exclusion pair editor, optional **"No mutual swaps (no 2-cycles)"** toggle, live **`VALID DRAW POSSIBLE` / `IMPOSSIBLE`** badge, and **Rule Impact & Math Recommendations** panel.
3. **My Private Wishlist & Shipping:** Gift items (title, rough INR price, optional link) + city + shipping note. Badged: *"Only your Secret Santa sees this."*
4. **My Match Card (Post-Draw):** Reveal only who you drew, city-to-city route (e.g., `Delhi -> Jaipur`), budget reminder, their private wishlist & shipping note, **"I bought my gift"** lock toggle, and a subtle banner if reassigned after a dropout.
5. **Host Control & Blind Audit:** `Lock & Draw`, `Mark Member Dropped Out -> Repair`, `Archive Run to Series History`, and a live **Blind Audit Feed** (`drawVersion`, timestamp, active count, bought count, `edgesFlipped`, `unaffectedCount` — **zero name pairs ever**).

### Explicit Non-Goals (Do Not Build)
- No payment/UPI checkout.
- No live courier/shipping tracking integrations.
- No forced LLM/AI gift chatbot (keep the core deterministic, provable, and honest).
- No admin "peek" button or public pairings export.

---

## 3. Core Algorithms ("The Hard Part")

Place all matching, feasibility, counting, decomposition, and repair logic inside a **pure Python package with ZERO AWS imports** (`backend/src/engine/` or equivalent) so it is 100% unit-testable and fuzz-testable locally.

1. **Valid Draw Solver:**
   - Bipartite graph `G = (L, R, E)` with edge `(u, v) in E` iff `u != v` and `(u, v)` not in forbidden set `F`.
   - Use **randomized Kuhn's augmenting-path DFS** (`O(N * |E|)`) with shuffled giver order and shuffled neighbor lists.
   - To reduce DFS ordering bias, run randomized **2-switch swaps**: pick two edges `(u1, v1)`, `(u2, v2)`; if `(u1, v2)` and `(u2, v1)` are allowed, swap them.
   - Support optional `banTwoCycles` (forbidding mutual swaps `A <-> B`) — explicitly specify in LLD how you enforce it (swap repair / rejection / cycle-aware check) and what happens if no valid cycle-free draw exists.

2. **Pre-Draw Feasibility & Bottleneck Diagnostics:**
   - Return `VALID` iff maximum matching size equals `N`.
   - If `IMPOSSIBLE`, compute and return a **blind Hall bottleneck explanation** (e.g., smallest subset violation count: *"3 givers share only 2 allowed recipients"*), plus identify which single active rule/year toggle restores validity with the highest remaining draw count.

3. **Exact Draw Counting & Rule Impact Ranking:**
   - Build the `N x N` binary admissibility matrix `A`.
   - For **`N <= 14`**, compute the exact count of valid assignments (matrix permanent) using **Ryser's formula in Gray-code order** (`O(N * 2^N)` — fast inside Lambda).
   - For **`N > 14`**, fail fast to **structural bottleneck/degree metrics** instead of timing out; flag `countMode: "EXACT_RYSER" | "STRUCTURAL_FALLBACK"`.
   - Note the `banTwoCycles` honesty rule: Ryser counts all valid bijections (including 2-cycles). If `banTwoCycles` is enabled, either run exact constrained backtracking for tiny `N <= 10` or explicitly label the count as *"upper bound (before 2-cycle filter)"*.
   - Expose two ranked recommendation lists on the Host Rules page:
     - **Active rules ranked by damage:** `valid_draws(without r) - valid_draws(current)` for each active manual rule and each checked past-year toggle.
     - **Candidate un-added rules ranked by impact:** top un-added pairs (direct edge removal + cascading loss in valid draws).

4. **Forced Pairs & Dead Edges (Dulmage-Mendelsohn Decomposition):**
   - Given one valid matching, build the auxiliary directed graph and run **Tarjan's SCC** (`O(N + |E|)`).
   - Edges crossing between distinct SCCs can **never** appear in any valid draw (*implicitly eliminated*).
   - Edges that are the sole edge of their SCC are **mathematically forced** in *every* valid draw.
   - **Privacy rule:** Return **blind counts only** (e.g., `forcedPairCount`, `implicitlyDeadEdges`) — never reveal which pair is forced.

5. **Minimal-Disruption Late Dropout Repair:**
   - Given dropped participant `D` with current edges `G_D -> D -> R_D`:
     1. **Fast path (1-edge splice):** If `G_D != R_D`, `(G_D, R_D)` not in `F`, `G_D` is not locked (`giftBought == false`), and `banTwoCycles` holds -> assign `G_D -> R_D` and drop `D`.
     2. **General path (shortest alternating BFS):** In `V \ {D}`, find the shortest alternating augmenting path from unmatched giver `G_D` (`L`) to unmatched receiver `R_D` (`R`), **skipping locked edges** (`giftBought == true`). Flip only edges along that path.
     3. **Locked-edge failure mode:** If no unlocked path exists, **do not corrupt bought gifts**; return `MANUAL_HOST_RESET_REQUIRED` with `lockedEdgesBlocking: true`.
   - **Honest info-theoretic disclosure (include in docs/UI tooltip):** In a 1-edge splice, `G_D` knows `D` dropped out and receives `R_D`, so `G_D` can infer `D` originally had `R_D`. Never claim "mathematically zero inference."

6. **Required Invariants & `pytest` Suite:**
   - Bijection (every active member gives once & receives once), zero self-loops, zero forbidden edges, multi-year history merge ignores departed members, 2-cycle rule respected when toggled.
   - Direct 1-edge splice, blocked splice triggering minimal BFS flip (all non-path edges preserved identically), locked `giftBought` refusal.
   - Ryser exactness cross-checked against brute-force permutation count for `N <= 7` (including derangements `!N`!).
   - Dulmage-Mendelsohn exactness cross-checked against brute force (forced edges truly appear in 100% of draws).
   - 100+ randomized fuzz trials.
   - Privacy invariant test: Host endpoints and structured CloudWatch logger helper **never** contain `receiverSub` / pair tuples.
   - Demo isolation test: Demo handler rejects any non-`DEMO#` key with `403`.

---

## 4. Target AWS Architecture (Region: `ap-south-1`, Mumbai)

| Layer | AWS Service | Key Requirements |
| :--- | :--- | :--- |
| **Frontend** | **AWS Amplify Hosting** | React + Vite + TypeScript + Tailwind SPA. Include SPA `200` rewrite regex so `/demo` refreshes work without hijacking `.js`/`.css`/`.svg` assets. |
| **Identity** | **Amazon Cognito User Pool** | Essentials (default, 10,000 free MAUs/mo) or Lite (10,000 free MAUs/mo). Email sign-in/sign-up; JWT issued to frontend. |
| **API Front Door** | **Amazon API Gateway (HTTP API)** | JWT authorizer on `/v1/*` routes; strict throttling; CORS locked to localhost + Amplify origin; unauthenticated rate-limited `/demo/*` routes strictly scoped to `DEMO#`. |
| **Compute** | **AWS Lambda (`arm64`, AL2023)** | GA Python runtime (`python3.12` or `python3.13` — decide in LLD). **Do NOT configure reserved or provisioned concurrency** (new AWS accounts default to regional concurrency limit `10` and reject it). |
| **Database** | **Amazon DynamoDB (On-Demand)** | Single-table design (`PK`, `SK`), `ttl` attribute enabled for `DEMO#` auto-expiry, **`TransactWriteItems`** for atomic draw/repair commits, **conditional writes** on `drawVersion` to prevent race conditions from concurrent dropouts. |
| **Observability** | **Amazon CloudWatch Logs** | Structured JSON logs (`eventType`, `drawVersion`, `edgesFlipped`, `latencyMs`). **NEVER log `(giver, receiver)` pairs, wishlists, or shipping notes.** |

### Baseline DynamoDB Single-Table Keys (Refine in LLD)
- Exchange meta: `PK = EX#<exchangeId>` (or `DEMO#<sessionId>`), `SK = META`
- Member & private wishlist: `PK = EX#<id>`, `SK = MEMBER#<userSub>`
- Exclusion rule: `PK = EX#<id>`, `SK = EXCL#<fromSub>#<toSub>`
- Secret assignment: `PK = EX#<id>`, `SK = ASSIGN#<giverSub>` (strictly separated from `MEMBER#`)
- Blind audit event: `PK = EX#<id>`, `SK = AUDIT#<isoTs>#<eventId>`
- Multi-year blind history: `PK = SERIES#<seriesId>` (or `DEMO_SERIES#<sessionId>`), `SK = HIST#<year>#<giverSub>`
- Optional GSI: User's joined exchanges (`userSub` -> `exchangeId`) so Real Mode shows "My Rooms" cleanly.

---

## 5. Required Phase 0 Output (Complete Before Coding!)

Produce these four artifacts and **stop for user confirmation**:

### A. `docs/DESIGN.md` — High-Level & Low-Level Design Choices
Cover concrete decisions + brief rationale (no vague essays):
1. **HLD:**
   - System context diagram (Mermaid) separating Real Mode (`/v1/*` + Cognito JWT) and Demo Sandbox (`/demo/*` + `DEMO#` TTL).
   - **IaC choice:** AWS CDK (TypeScript) vs. AWS SAM vs. scripted CloudFormation/CLI — pick the fastest, cleanest option for a 9.5-hour window and justify it.
   - **Repo layout** (monorepo: `backend/`, `frontend/`, `infra/`, `docs/`, `scripts/`).
   - **Amplify Hosting deployment path** (GitHub-connected monorepo with `appRoot: frontend` vs. zip/manual deploy) and `amplify.yml` + SPA rewrite rule.
2. **LLD:**
   - Lambda packaging strategy (single router Lambda vs. split functions; `python3.12` vs `python3.13` `arm64`; zero heavy dependencies or pure stdlib for the engine to keep cold starts low).
   - Complete **DynamoDB schema** (PK, SK, attributes, GSI if needed, TTL attribute, exact `TransactWriteItems` payload for Draw & Repair, exact conditional expressions).
   - Complete **API Route Contract** (method, path, auth type, request/response JSON shapes, exact `403`/`409`/`422` error codes).
   - Exact **Algorithm Design** (Kuhn DFS + 2-switches, `banTwoCycles` enforcement, Ryser Gray-code cutoff `N <= 14` + fallback, DM Tarjan SCC, BFS dropout repair with locked-edge check, Hall bottleneck extraction).
   - **Zero-Leak Threat Model:** How host requests, CloudWatch logs, API errors, and demo-mode routes are prevented from leaking assignments.
   - **Frontend State & Component Tree** (React + Vite + Tailwind + Cognito auth library choice).

### B. `docs/PLAN.md` — Time-Boxed Implementation Plan
Break the remaining ~9.5 hours (2:34 PM -> midnight IST) into crisp milestones with buffer for:
- Engine + tests
- Backend + IaC + first real AWS deploy (deploy early to catch IAM/CloudFormation ordering bugs!)
- Frontend + `/demo` + Real Mode Cognito wiring + Amplify live deploy
- End-to-end smoke script + CloudWatch zero-leak log verification + seed demo data
- README + write-up (with AI tools disclosure) + under-3-min video recording + submission buffer (aim to finish code **at least 60–90 min before midnight IST**!)

### C. `TODO.md` — Checkable Task List
Granular, sequenced checkboxes `[ ]` grouped by phase, mapping straight to files, tests, and verification commands.

### D. AWS Access & Manual User Setup Checklist (State Explicitly!)
Tell the user clearly:
1. Which local tools must exist (`aws` CLI v2, `node >= 20`, `python >= 3.12`, `cdk` or `sam` depending on your IaC choice, `git`).
2. **Authentication method:** Prefer **`aws login`** (browser-based short-term console credentials cached locally — no long-lived IAM access keys!) or confirm what existing AWS CLI profile to use. Never ask for raw access keys or passwords in chat.
3. **Minimum AWS permissions needed** for your chosen IaC:
   - If CDK: note that default `cdk bootstrap aws://<ACCOUNT_ID>/ap-south-1` creates `CDKToolkit` with `AdministratorAccess` execution policy (or specify a tighter permission set / boundary if the user prefers least privilege).
   - Services touched: `CloudFormation`, `IAM` (execution roles), `Lambda`, `API Gateway v2`, `DynamoDB`, `Cognito`, `CloudWatch Logs`, `S3`/`ECR` (if bootstrapped), `Amplify`.
4. **One-time browser/console steps ONLY the user can perform:**
   - Creating the fresh public GitHub repo (commits dated Dec 17–20, 2026) and pushing.
   - Connecting Amplify Hosting to GitHub via OAuth (or approving manual deploy) and applying the SPA `200` rewrite rule if not managed in IaC.
   - Confirming AWS Free Tier / hackathon credits & `ap-south-1` region.
   - Checking regional Lambda concurrency limit (confirm not touching reserved/provisioned concurrency).
   - Creating/verifying 2–3 real Cognito test accounts (or approving a local script that prints temp passwords once without committing them).
5. **Agent Safety Guardrails:**
   - **NEVER** commit `.env`, AWS credentials, Cognito passwords, or hardcoded secrets to Git.
   - **NEVER** modify or delete AWS resources outside the `secret-santa-*` stack/table prefix.
   - **ASK** before running destructive cloud commands (`cdk destroy`, table deletion, clearing real data).
   - Never fake test output or claim a deploy/URL works without verifying via HTTP smoke check or CLI output.