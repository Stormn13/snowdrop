# Secret Santa, Sorted — High-Level & Low-Level Design

> Status: Phase 0 design (awaiting user approval). Deadline: midnight IST, Dec 20, 2026.
> Target region: `ap-south-1` (Mumbai). Stack prefix: `secret-santa-*`.

---

## 1. High-Level Design (HLD)

### 1.1 System Context

```mermaid
flowchart LR
  subgraph Browser["Browser (Judge / Real User)"]
    SPA["React SPA (Vite + TS + Tailwind)<br/>Landing · /demo sandbox · Real workspace"]
  end

  subgraph AWS["AWS — ap-south-1"]
    AMP["AWS Amplify Hosting<br/>SPA + 200 rewrite rule"]
    COG["Amazon Cognito User Pool<br/>Email sign-up/sign-in"]
    API["Amazon API Gateway (HTTP API)<br/>/v1/* JWT authorizer · /demo/* open + throttled"]
    LAM["AWS Lambda (single router, arm64, python3.13)<br/>engine + handlers + no AWS imports in engine"]
    DDB[("Amazon DynamoDB (on-demand)<br/>single table + GSI1 + TTL")]
    CW["CloudWatch Logs<br/>structured, whitelisted fields only"]
  end

  SPA -- HTTPS static --> AMP
  SPA -- "POST /v1/* Bearer IdToken" --> API
  SPA -- "POST /demo/* (sessionId only)" --> API
  SPA -- "InitiateAuth / SignUp (HTTPS)" --> COG
  COG -- "JWT issuer + audience" --> API
  API -- proxy --> LAM
  LAM -- "PK/SK scoped: EX#/DEMO#" --> DDB
  LAM -- JSON events --> CW
```

Two operating modes share one Lambda and one DynamoDB table, separated by **key prefix + authentication**:

| Aspect | Real Mode | Demo Sandbox |
| :--- | :--- | :--- |
| Routes | `/v1/*` | `/demo/*` |
| Auth | API Gateway HTTP API JWT authorizer (Cognito IdToken) | None; `X-Demo-Persona` validated against seeded roster |
| Caller identity | `requestContext.authorizer.jwt.claims.sub` only | Persona sub inside `DEMO#<sessionId>` roster only |
| DynamoDB scope | `EX#<id>`, `SERIES#<seriesId>`, `USER#<sub>` GSI | `DEMO#<sessionId>`, `DEMO_SERIES#<sessionId>` only |
| Expiry | Persistent | TTL = now + 2h on every demo item |
| Banner | none | `SANDBOX DEMO — Not for real Secret Santa runs` |

### 1.2 IaC Choice: AWS CDK v2 (TypeScript)

**Decision: AWS CDK v2 (TypeScript), single stack `SecretSantaStack` in `infra/`.**

Rationale and trade-offs:

| Option | Pros | Cons | Verdict |
| :--- | :--- | :--- | :--- |
| **AWS CDK (TS)** | Typed L2/L1 constructs for DynamoDB, Cognito, HTTP API + JWT authorizer, Lambda, Amplify (`CfnApp`/`CfnBranch`); one `cdk deploy`; tokens let Amplify URL flow into CORS; fast iteration | One-time `cdk bootstrap` (~2 min); `aws-cdk-lib` install is large | **Chosen** |
| AWS SAM | Good Python Lambda packaging | YAML template verbose for Cognito + HTTP API JWT authorizer + Amplify; SAM CLI + AWS CLI both required | Rejected |
| Raw CloudFormation/CLI scripts | No extra tooling beyond AWS CLI | Hand-written YAML for API Gateway v2 JWT authorizer, IAM, CORS, Amplify is error-prone under deadline | Rejected |

Local tooling state (checked at Phase 0): Node v22.20.0 ✓, Python 3.14.0 ✓ (tests run on 3.14; source kept 3.12/3.13-compatible for the Lambda runtime), git ✓, **`aws` CLI and `cdk` missing — user must install both** (see `docs/AWS_SETUP.md`). Docker is **not** required because the backend has zero third-party dependencies (boto3 ships in the Lambda runtime), so Lambda code is deployed with `Code.fromAsset("backend/src")` — no bundling step.

Bootstrap: `cdk bootstrap aws://<ACCOUNT_ID>/ap-south-1` (default `CDKToolkit` with `AdministratorAccess` execution role). Least privilege is possible via a pre-created role, but not worth the risk in the time window; called out explicitly for user approval.

### 1.3 Repo Layout (Monorepo)

```
Agent.md
docs/
  DESIGN.md          (this file)
  PLAN.md            (time-boxed plan)
  AWS_SETUP.md       (AWS access + manual checklist)
  WRITEUP.md         (written later: problem, architecture, AWS, caveats, AI tools)
backend/
  src/
    engine/          # PURE Python, ZERO AWS imports — 100% unit/fuzz testable
      model.py       # graph, matching, rule types
      solver.py      # Kuhn + 2-switches, banTwoCycles finder
      ryser.py       # permanent via Gray-code Ryser + constrained counting
      decomposition.py # Dulmage-Mendelsohn / Tarjan SCC (blind counts)
      feasibility.py # feasibility, Hall bottleneck, rule damage & candidates
      repair.py      # dropout 1-splice + alternating BFS repair
      invariants.py  # matching validator
    handlers/        # AWS-facing router (boto3, API GW event parsing)
      router.py      # path dispatch, error mapping, CORS-safe JSON
      store.py       # DynamoDB key builders, transactions, key-scope guard
      auth.py        # JWT claims extraction, demo persona validation
      exchanges.py   # create/join/get/leave
      rules.py       # rules update + analysis
      wishlist.py    # private wishlist read/write
      draw.py        # lock & draw transaction
      match.py       # my-match, gift-bought
      dropout.py     # dropout repair transaction
      archive.py     # series history archive + pastYears aggregation
      demo.py        # session creation + seeding
      audit.py       # blind audit feed
      logging.py     # whitelisted structured logger
      errors.py      # error codes/status mapping
    seed/demo_seed.py
  tests/             # pytest (engine + handler tests with fake store)
infra/
  bin/app.ts
  lib/secret-santa-stack.ts
  cdk.json  package.json  tsconfig.json
frontend/
  src/               # React + Vite + TS + Tailwind v4
  index.html  vite.config.ts  package.json  tsconfig.json
  amplify.yml        # provided for optional GitHub-connected hosting (not the primary path)
scripts/
  deploy-frontend.ps1   # build with VITE_* env, zip dist, Amplify create-deployment
  smoke.ps1             # HTTP smoke: landing, demo flow, auth flow, 403 checks
  seed-cognito-users.ps1 # creates + admin-confirms 2-3 test accounts, prints temp passwords once
TODO.md
```

### 1.4 Amplify Hosting Deployment Path

**Decision: CDK creates the Amplify app + `main` branch with no Git source; `scripts/deploy-frontend.ps1` performs a manual zip deployment via AWS CLI.**

Rationale:
- Avoids GitHub OAuth tokens in code/console-time setup and avoids Amplify build-image surprises; fully scriptable and verifiable (`create-deployment` → upload zip URL → `start-deployment` → poll job → curl URL).
- The Amplify app ID and branch are created by the same CDK stack, so the HTTP API CORS allow-list can include `https://main.<appId>.amplifyapp.com` via CDK tokens — no circular dependency or two-pass manual wiring.
- SPA rewrite rule configured on `CfnApp.CustomRules`:
  - `source`: `</^[^.]+$|\.(?!(css|gif|ico|jpg|jpeg|js|png|svg|txt|woff|woff2|ttf|map|json|webp)$)([^.]+$)/>`
  - `target`: `/index.html`, `status`: `200`
  - This rewrites extension-less paths (e.g., `/demo`, `/app/ex/...`) while serving static assets normally.
- `amplify.yml` is still committed (build `frontend/`, output `dist`) so the app can be switched to GitHub-connected hosting later with one console step if desired.

Frontend build env is injected by the script from CDK outputs:
`VITE_API_BASE_URL`, `VITE_AWS_REGION=ap-south-1`, `VITE_COGNITO_USER_POOL_ID`, `VITE_COGNITO_CLIENT_ID`, `VITE_AMPLIFY_ORIGIN`.

---

## 2. Low-Level Design (LLD)

### 2.1 Compute: Single Router Lambda

- Name: `secret-santa-api`; runtime `python3.13`; architecture `arm64`; memory 256 MB; timeout 15 s.
- **No reserved concurrency and no provisioned concurrency** (new-account regional limit is 10; reserved would be rejected). Stage throttling protects the 10-concurrency limit.
- No Lambda layers / no pip install / no third-party packages:
  - Engine: pure standard library.
  - Handler: `boto3` (in runtime) for DynamoDB; JWT verification is done by the API Gateway authorizer, handler only reads verified claims.
- Env vars: `TABLE_NAME`, `COGNITO_USER_POOL_ID`, `COGNITO_CLIENT_ID`, `DEMO_TTL_SECONDS=7200`, `LOG_LEVEL=INFO`.
- Code asset: `backend/src/` (handler entry `handlers.router.handler`).

### 2.2 Infrastructure (CDK Stack `SecretSantaStack`)

| Resource | Logical ID | Notes |
| :--- | :--- | :--- |
| DynamoDB table | `SecretSantaTable` | name `secret-santa-main`, PK `PK` (S), SK `SK` (S), PAY_PER_REQUEST, `timeToLiveAttribute: ttl`, `removalPolicy: RETAIN` |
| GSI | `GSI1` | `GSI1PK` / `GSI1SK`, projection `KEYS_ONLY` |
| Cognito User Pool | `SecretSantaUserPool` | self sign-up by email; password policy default (min 8, upper/lower/digit); email verification on for real users; deletion protection off |
| Cognito App Client | `SecretSantaWebClient` | public client (no secret), auth flows `ALLOW_USER_PASSWORD_AUTH`, `ALLOW_REFRESH_TOKEN_AUTH`, token validity: access/id 60 min, refresh 7 days |
| HTTP API | `SecretSantaHttpApi` | CORS allow-origins: `http://localhost:5173`, `https://main.<amplifyAppId>.amplifyapp.com`; allow-headers `authorization,content-type,x-demo-persona`; allow-methods `GET,POST,PUT,DELETE,OPTIONS`; stage `$default` throttling rate 20 rps / burst 40 |
| JWT Authorizer | `CognitoAuthorizer` | issuer `https://cognito-idp.ap-south-1.amazonaws.com/<userPoolId>`, audience `[webClientId]` |
| Route `ANY /v1/{proxy+}` | | integration to Lambda, authorizer `CognitoAuthorizer` |
| Route `ANY /demo/{proxy+}` | | integration to Lambda, no authorizer |
| Lambda | `SecretSantaApiFn` | see 2.1; log group `secret-santa-api`, retention 7 days |
| Amplify App | `SecretSantaAmplifyApp` | name `secret-santa-sorted`, custom rule SPA 200 as in 1.4 |
| Amplify Branch | `SecretSantaAmplifyBranch` | branch `main` (no source; manual deployment) |
| Outputs | | `ApiUrl`, `UserPoolId`, `UserPoolClientId`, `AmplifyAppId`, `AmplifyDefaultDomain`, `TableName` |

CORS note: `x-demo-persona` must be in allow-headers and exposed for demo persona switching.

CloudWatch log retention is 7 days; logs never include request bodies or sensitive fields (see 2.8).

### 2.3 DynamoDB Single-Table Schema

Table: `secret-santa-main` (`PK` S, `SK` S, TTL attribute `ttl`). Every sensitive item is separated by SK so handlers never load a page of assignments.

Key conventions:
- Real mode scope prefix: `<PK_SCOPE> = EX#<exchangeId>`; series scope `SERIES#<seriesId>`.
- Demo mode: `<PK_SCOPE> = DEMO#<sessionId>`; series scope `DEMO_SERIES#<sessionId>`.
- `exchangeId` (real): `uuid4().hex`; `seriesId`: either supplied existing `seriesId` at creation or defaults to the exchange's own id. `sessionId` (demo): `secrets.token_hex(12)` (24 lowercase hex chars).

| Entity | PK | SK | Attributes | Sensitive? |
| :--- | :--- | :--- | :--- | :--- |
| Exchange meta | `EX#<exchangeId>` / `DEMO#<sessionId>` | `META` | `entity: "META"`, `exchangeId` (or `sessionId`), `name`, `hostSub`, `seriesId`, `budgetInr`, `shipByDate` (ISO date), `currency: "INR"`, `status` (`OPEN`/`DRAWN`), `drawVersion` (int, starts 0), `banTwoCycles` (bool), `excludedYears` (list[int]), `memberCount` (int), `boughtCount` (int), `createdAt`, `archivedAt?`, `ttl?` | No |
| Member + private wishlist | `EX#<id>` / `DEMO#<sessionId>` | `MEMBER#<sub>` | `entity: "MEMBER"`, `sub`, `displayName`, `city`, `isHost`, `status` (`ACTIVE`/`DROPPED`), `joinedAt`, `wishlistItems: [{title, priceInr?, link?}]`, `shippingNote?`, `addressLine?`, `updatedAt`; real only: `GSI1PK = USER#<sub>`, `GSI1SK = EX#<exchangeId>`; demo: `ttl` | Wishlist/shipping fields sensitive; name/city public to members |
| Manual exclusion | `EX#<id>` / `DEMO#<sessionId>` | `EXCL#<fromSub>#<toSub>` | `entity: "EXCL"`, `fromSub`, `toSub`, `createdAt`, `ttl?` | No |
| Secret assignment | `EX#<id>` / `DEMO#<sessionId>` | `ASSIGN#<giverSub>` | `entity: "ASSIGN"`, `giverSub`, `receiverSub`, `drawVersion`, `giftBought` (bool), `reassigned` (bool), `updatedAt`, `ttl?` | **SENSITIVE** — never returned for anyone but the giver themselves |
| Blind audit event | `EX#<id>` / `DEMO#<sessionId>` | `AUDIT#<isoTs>#<eventId>` | `entity: "AUDIT"`, `eventType` (`DRAW`/`REPAIR`/`ARCHIVE`), `drawVersion`, `createdAt`, `activeCount`, `boughtCount`, `edgesFlipped`, `unaffectedCount`, `droppedCount`, `ttl?` | No (blind counts only) |
| Series history | `SERIES#<seriesId>` / `DEMO_SERIES#<sessionId>` | `HIST#<year>#<giverSub>` | `entity: "HIST"`, `year`, `giverSub`, `receiverSub`, `archivedFrom`, `archivedAt`, `ttl?` | **SENSITIVE internal** — only aggregated `{year, pairCount}` is ever returned; used server-side to build year exclusions |

Notes:
- Demo items carry `ttl = floor(now) + DEMO_TTL_SECONDS` (7200). Demo history items too. Real items have no `ttl` attribute.
- GSI1 is populated only for real-mode `MEMBER` items; demo items never set GSI keys. `GET /v1/me` queries GSI1 (`GSI1PK = USER#<sub>`) for exchange IDs, then `BatchGetItem` on `META` items.
- `memberCount` counts `ACTIVE` members; `boughtCount` counts `ASSIGN.giftBought == true` among active members.

#### Draw transaction (`TransactWriteItems`, all-or-nothing)

Items (N + 2 items; cap `MAX_MEMBERS = 40` so ≤ 42 < DynamoDB 100-item transaction limit):

1. **Update META** (`PK=scope, SK=META`)
   - `UpdateExpression`: `SET #status = :drawn, drawVersion = :newV, boughtCount = :zero, archivedAt = NULL`
   - `ConditionExpression`: `attribute_exists(PK) AND #status = :open AND memberCount = :n AND drawVersion = :expectedV`
   - where `:newV = expectedV + 1`.
2. **Put ASSIGN** for each giver `g` (N items)
   - `ConditionExpression`: `attribute_not_exists(PK)`
   - value: `{entity: "ASSIGN", giverSub: g, receiverSub: M(g), drawVersion: :newV, giftBought: false, reassigned: false, updatedAt: now, ttl?}`
3. **Put AUDIT** (`SK = AUDIT#<isoTs>#<eventId>`)
   - `ConditionExpression`: `attribute_not_exists(PK)`
   - value: `DRAW`, `drawVersion: :newV`, `activeCount: N`, `boughtCount: 0`, `edgesFlipped: 0`, `unaffectedCount: N`, `droppedCount: 0`.

On `TransactionCanceledException` with `ConditionalCheckFailed`: re-read META; if already `DRAWN` → `409 ALREADY_DRAWN`; else `409 STALE_STATE` (client refresh). Draw is rejected before any write if engine returns infeasible (`422 IMPOSSIBLE_DRAW` with blind bottleneck) or search-limit (see 2.5).

#### Dropout repair transaction (`TransactWriteItems`)

Inputs: `memberSub = D` (must be ACTIVE, `D != hostSub`), expected `drawVersion`, current matching read server-side, computed repair result `{edges: [(giver, newReceiver)...], droppedSub: D}`.

Items (≤ N + 3):
1. **Update MEMBER#D**: `SET #status = :dropped, updatedAt = :now` with `ConditionExpression: attribute_exists(PK) AND #status = :active`.
2. **Update META**: `SET memberCount = memberCount - :one, drawVersion = :newV, boughtCount = boughtCount - :dPurchased` with `ConditionExpression: drawVersion = :expectedV AND memberCount = :activeCount`. Here `:dPurchased = 1` if D's ASSIGN row had `giftBought == true` else 0; `:newV = expectedV + 1`.
3. **Delete ASSIGN#D**: `ConditionExpression: attribute_exists(PK)`.
4. **Update ASSIGN#g for each changed giver g** (including the dropped person's original giver; not D):
   - `UpdateExpression`: `SET receiverSub = :newReceiver, drawVersion = :newV, reassigned = :true, giftBought = :false, updatedAt = :now`
   - `ConditionExpression`: `attribute_exists(PK) AND (attribute_not_exists(giftBought) OR giftBought = :false)`
   - This makes locked (`giftBought == true`) edges impossible to mutate even under concurrent toggle races → transaction cancels.
5. **Put AUDIT** (`REPAIR`): `drawVersion: :newV`, `activeCount: N-1`, `boughtCount` computed blind (`oldBoughtCount - dPurchased`; changed givers were all unlocked so they contribute 0), `edgesFlipped: len(changed givers)`, `unaffectedCount: (N-1) - len(changed givers)`, `droppedCount: 1`. No subs/names/pairs.

On cancel: inspect `CancellationReasons`; any `ConditionalCheckFailed` → `409 STALE_STATE` (safe: nothing written) unless the engine returned `MANUAL_HOST_RESET_REQUIRED` before writing (`422`).

#### Gift-bought toggle (`TransactWriteItems`, 2 items)

Handler first `GetItem ASSIGN#callerSub` (to know current `giftBought` = `:old` and `drawVersion`). If missing → `404 NOT_DRAWN`. Then:
1. **Update ASSIGN#callerSub**: `SET giftBought = :new, updatedAt = :now` condition `attribute_exists(PK) AND giftBought = :old` (use `attribute_not_exists(giftBought)` variant when old is false/absent; in practice `giftBought` always written as bool at draw). Actually simplify: condition `attribute_exists(PK) AND giftBought = :old`; `:new = not :old`; `delta = +1 if :new else -1`.
2. **Update META**: `SET boughtCount = boughtCount + :delta` condition `drawVersion = :expectedV`.
On cancel → `409 STALE_STATE` (client retries). Response: `{giftBought: new, boughtCount: expectedCount + delta}` where expectedCount was read from META (or re-read on conflict).

#### Archive transaction (`TransactWriteItems`)

Host only, status `DRAWN`, body `{year}` (int 2000..2100), rejects `MANUAL_HOST_RESET_REQUIRED` states not relevant. Handler reads all ASSIGN items server-side (`Query PK=scope, begins_with(SK,"ASSIGN#")`), then:
1. **Put HIST#<year>#<giverSub>** for each active assignee into `SERIES#<seriesId>` (or `DEMO_SERIES#<sessionId>`): `Put` (overwrite allowed for idempotent re-archive; includes `ttl` in demo).
2. **Update META**: `SET archivedAt = :now` condition `#status = :drawn AND drawVersion = :expectedV`.
Callback returns `{year, pairCount: N, archivedAt}` — never pairs. History is aggregated only as `pastYears: [{year, pairCount}]` via a `Query` with `Select=COUNT` per year (or count SK matches).

#### Rules update (pre-draw only)

`PUT /v1/exchanges/{id}/rules` (host, `status == OPEN`): persists `banTwoCycles`, `excludedYears` on META and adds/removes `EXCL` items, then computes and returns analysis. Year toggles validated against years present in the series. Rules are locked once `status == DRAWN` (`409 RULES_LOCKED`). Member add/remove pre-draw updates `memberCount` conditionally; post-draw leave/removal is only via dropout repair.

### 2.4 API Route Contract

Base URL from CDK output. All JSON. Error shape:
```json
{ "error": { "code": "ERROR_CODE", "message": "human-safe message", "details": {} } }
```
HTTP status mapping: `400 VALIDATION_ERROR`, `401 UNAUTHENTICATED` (API GW authorizer), `403 FORBIDDEN` / `DEMO_SCOPE_VIOLATION`, `404 NOT_FOUND` / `NO_ASSIGNMENT`, `409 ALREADY_DRAWN` / `NOT_DRAWN` / `RULES_LOCKED` / `STALE_STATE` / `ALREADY_MEMBER`, `422 IMPOSSIBLE_DRAW` / `MANUAL_HOST_RESET_REQUIRED` / `SEARCH_LIMIT_REACHED` / `INVALID_RULE_STATE`, `413`/`400 LIMIT_EXCEEDED` (N > 40).

#### Real Mode (`/v1/*`, requires `Authorization: Bearer <Cognito IdToken>`)

Caller sub is ALWAYS `event.requestContext.authorizer.jwt.claims.sub`. Email claim for default display name. No route accepts caller identity from body/query/path.

| Method & Path | Auth | Request | Success Response |
| :--- | :--- | :--- | :--- |
| `GET /v1/me` | JWT | — | `200 {sub, email, rooms: [{exchangeId, name, status, memberCount, isHost}]}` |
| `POST /v1/exchanges` | JWT | `{name, budgetInr, shipByDate, banTwoCycles?, seriesId?}` | `201 {exchange: ExchangeView}` |
| `POST /v1/exchanges/{id}/join` | JWT | `{displayName?, city?}` | `200 {exchange: ExchangeView}`; `409 ALREADY_MEMBER`; `409 NOT_JOINABLE` if `DRAWN` |
| `DELETE /v1/exchanges/{id}/members/{sub}` | JWT | — | `200 {ok: true}`; self pre-draw leave, or host removing a member pre-draw; host cannot remove self (`403 HOST_CANNOT_LEAVE`); post-draw → `409` |
| `GET /v1/exchanges/{id}` | JWT (member only, else 403) | — | `200 ExchangeView` (includes `analysis` only for host while `OPEN`) |
| `PUT /v1/exchanges/{id}/wishlist` | JWT (member) | `{city?, wishlistItems: [{title, priceInr?, link?}], shippingNote?, addressLine?}` | `200 {myWishlist: {...}}` |
| `PUT /v1/exchanges/{id}/rules` | JWT (host) | `{addExclusions?: [{fromSub,toSub}], removeExclusions?: [{fromSub,toSub}], banTwoCycles?, excludedYears?}` | `200 {exchange: ExchangeView}` (with fresh analysis); `409 RULES_LOCKED` if drawn |
| `POST /v1/exchanges/{id}/draw` | JWT (host) | `{}` | `200 {audit: BlindAuditEvent, drawVersion}`; `422 IMPOSSIBLE_DRAW` w/ blind bottleneck; `409 ALREADY_DRAWN`/`STALE_STATE`; `422 SEARCH_LIMIT_REACHED` |
| `GET /v1/exchanges/{id}/my-match` | JWT (member) | — | `200 {exchangeName, budgetInr, shipByDate, match: {receiverDisplayName, receiverCity, wishlistItems, shippingNote, addressLine, giftBought, reassigned, drawVersion}}`; `404 NO_ASSIGNMENT` pre-draw |
| `PUT /v1/exchanges/{id}/gift-bought` | JWT (member) | `{bought: bool}` | `200 {giftBought, boughtCount}`; `404 NOT_DRAWN`; `409 STALE_STATE` |
| `POST /v1/exchanges/{id}/dropout` | JWT (host) | `{memberSub}` | `200 {result: "REPAIRED", edgesFlipped, unaffectedCount, droppedCount, drawVersion, audit}`; `422 MANUAL_HOST_RESET_REQUIRED {lockedEdgesBlocking: bool, reason}`; `409 STALE_STATE`; `403 HOST_CANNOT_BE_DROPPED` |
| `POST /v1/exchanges/{id}/archive` | JWT (host) | `{year}` | `200 {year, pairCount, archivedAt}`; `409 NOT_DRAWN` |
| `GET /v1/exchanges/{id}/audit` | JWT (member) | `?limit=50` | `200 {events: BlindAuditEvent[]}` (newest first; blind fields only) |

`ExchangeView` (no pair data anywhere):
```json
{
  "mode": "real",
  "exchangeId": "...",
  "name": "Office Secret Santa",
  "budgetInr": 1500,
  "shipByDate": "2026-12-24",
  "currency": "INR",
  "status": "OPEN",
  "drawVersion": 0,
  "banTwoCycles": false,
  "excludedYears": [2024],
  "seriesId": "...",
  "memberCount": 6,
  "boughtCount": 0,
  "isHost": true,
  "mySub": "...",
  "members": [{"sub": "...", "displayName": "...", "city": "...", "isHost": true, "status": "ACTIVE"}],
  "exclusions": [{"fromSub": "...", "toSub": "..."}],
  "pastYears": [{"year": 2024, "pairCount": 6}, {"year": 2025, "pairCount": 6}],
  "myWishlist": {"city": "...", "wishlistItems": [], "shippingNote": "", "addressLine": ""},
  "analysis": {
    "feasible": true,
    "countMode": "EXACT_RYSER",
    "validDrawCount": 180,
    "upperBound": false,
    "bottleneck": null,
    "forcedPairCount": 0,
    "deadEdgeCount": 2,
    "decompositionMode": "EXACT",
    "ruleDamage": [{"kind": "EXCLUSION", "label": "Aarav -> Meera", "fromSub": "...", "toSub": "...", "lostDraws": 24}],
    "candidateRules": [{"fromSub": "...", "toSub": "...", "lostDraws": 18}],
    "rankingMode": "EXACT",
    "yearOptionDamage": [{"year": 2024, "lostDraws": 0}]
  }
}
```
`analysis` is `null` for non-hosts and for `DRAWN` exchanges (recomputed live only while `OPEN`). `ruleDamage` covers each active manual exclusion and each checked `excludedYears` entry; labels use display names only for UI clarity (no pairing is revealed because the rule itself is already public).

#### Demo Mode (`/demo/*`, no JWT)

Identity = header `X-Demo-Persona: <demoSub>` (required on all routes except session creation). Every handler resolves scope `DEMO#<sessionId>`; the key-scope guard rejects (403) any client-supplied exchange/series ID whose prefix is not the exact session's `DEMO#<sessionId>` / `DEMO_SERIES#<sessionId>`. Demo paths never accept an `EX#`/`SERIES#` identifier; the router strips/looks up only the path `sessionId` (validated `^[0-9a-f]{24}$`) and internal ops are parameterized with the demo scope.

| Method & Path | Purpose |
| :--- | :--- |
| `POST /demo/sessions` | Seed a sandbox session (6 members, exclusions, 2024+2025 histories, sample wishlists) → `201 {sessionId, expiresAt, personas, exchange: ExchangeView (host)}` |
| `GET /demo/sessions/{sid}` | `ExchangeView` for current persona (analysis for host when OPEN); `403` invalid persona |
| `PUT /demo/sessions/{sid}/wishlist` | Same as real wishlist for current persona |
| `PUT /demo/sessions/{sid}/rules` | Host persona only; same as real rules |
| `POST /demo/sessions/{sid}/draw` | Host persona only; same draw semantics |
| `GET /demo/sessions/{sid}/my-match` | Current persona's match + receiver wishlist |
| `PUT /demo/sessions/{sid}/gift-bought` | Current persona toggles bought |
| `POST /demo/sessions/{sid}/dropout` | Host persona marks a member dropped; repair |
| `POST /demo/sessions/{sid}/archive` | Host persona archives into `DEMO_SERIES#<sid>` |
| `GET /demo/sessions/{sid}/audit` | Blind audit feed |
| `POST /demo/sessions/{sid}/reset` | Host persona: convenience re-seed? **No** — cut for scope; judges create a new session (`POST /demo/sessions`) instead |

`personas`: seeded roster (6 members across Delhi, Mumbai, Bengaluru, Pune, Jaipur, Hyderabad; `Host` persona is the host member Aarav · Delhi, plus Meera · Mumbai, Kabir · Bengaluru, Ananya · Pune, Rohan · Jaipur, Isha · Hyderabad). Demo uses subs `demo:host`, `demo:meera`, etc. Demo UI shows "Host (Aarav · Delhi)".

Seeded demo data (in `seed/demo_seed.py`, deterministic):
- Exclusions: mutual pairs Aarav↔Meera and Kabir↔Ananya (4 directed EXCL rows).
- History: 2024 and 2025 each a 6-member derangement (12 HIST rows) in `DEMO_SERIES#<sid>`.
- Wishlists: 2–3 sample items each for a couple of members so `my-match` shows content.
- All demo rows get identical `ttl`.

### 2.5 Algorithm Design (Pure Python Engine — `backend/src/engine/`)

All randomness goes through an explicit `random.Random(seed)` parameter (default `random.Random()`) so tests are deterministic. No AWS imports anywhere in `engine/`.

**Definitions.** Members `V`, `n = |V|`. Forbidden set `F` = direction pairs `(u,v)`: self-loops always forbidden; manual exclusions; for each `year in excludedYears`, every HIST row `(g, r)` where both `g,r ∈ V` and `g != r` (departed members ignored). Admissibility matrix `A[u][v] = 1` iff `u != v` and `(u,v) not in F`. Matching `M: giver -> receiver` must be a bijection on `V` using allowed edges; if `banTwoCycles`, additionally no pair with `M(u)=v` and `M(v)=u`.

**Invariants validator (`invariants.validate(V, F, M, ban_two_cycles)`):** bijection on `V`, no self-loops, no edge in `F`, no 2-cycles when flag on. Used by solver, repair, and tests; any endpoint-producing path runs it before writing.

1. **Valid draw solver (`solver.py`)**
   - `ban_two_cycles == False`:
     - Randomized Kuhn augmenting-path DFS: O(n·|E|); giver order shuffled, each giver's neighbor list shuffled; returns perfect matching or `None` (Kuhn maximum matching < n proves infeasibility).
     - 2-switch refinement: repeat `16 * n` attempts; pick two matched givers `u1,u2` and swap receivers if both cross edges are allowed; reduces ordering bias, preserves validity.
   - `ban_two_cycles == True`:
     - Step 1: run Kuhn on `A`. If maximum matching < n → proven `INFEASIBLE`.
     - Step 2: randomized backtracking with MRV (pick unassigned giver with fewest currently feasible receivers, random tie-break), forward-checking; assigning `u -> v` is rejected immediately if `M[v] == u` (would create a 2-cycle). Node budget `200_000` (configurable).
       - Found → validate 2-cycle-free → `FOUND`.
       - For `n <= 10` and budget not exhausted → exhaustive within budget; return `INFEASIBLE` if exhausted with no solution.
       - Exhausted/budget hit for `n > 10` → return `SEARCH_LIMIT` (API: `422 SEARCH_LIMIT_REACHED`; UI advises turning off "No mutual swaps" or adding members/exclusions). Never report `INFEASIBLE` unless proven.
     - No 2-switch post-pass is needed (would need validation); any accepted matching is validated.

2. **Feasibility & Hall bottleneck (`feasibility.py`)**
   - Feasibility: `n <= 8 && banTwoCycles` → constrained exact backtracking count (0 ⇒ impossible); for `n > 8` with `banTwoCycles`: Ryser permanent == 0 ⇒ IMPOSSIBLE; else run the bounded 2-cycle-free finder — `VALID` if found, `IMPOSSIBLE` if search space exhausted, `UNDETERMINED` if node budget hit (feasible = `null`). Without `banTwoCycles`, maximum matching size == n is exact.
   - **Hall bottleneck when max matching < n**: let `U` = unmatched givers, run alternating BFS from `U` (unmatched edges L→R, matched edges R→L); `X = Z_L` (reachable givers), `N(X) = Z_R` (reachable receivers). Since `|Z_L| = |Z_R| + |U|`, `|N(X)| < |X|`; return blind counts `{violatingGivers: |X|, availableRecipients: |Z_R|, message: "3 givers share only 2 allowed recipients"}` — never names.
   - **Single-rule restoration check**: when `IMPOSSIBLE`, test each active rule individually removed / each checked year individually unchecked: run solver feasibility+count (Ryser if n ≤ 14) to find the toggle restoring validity with the highest remaining draw count; return `restorableBy: [{kind, label, validDrawCount}]`.

3. **Exact draw counting & rule impact (`ryser.py`, `feasibility.py`)**
   - Matrix permanent of `A` (counts all valid bijections), Ryser's formula in Gray-code order O(n·2^n) with incremental column sums and Python ints:
     `per(A) = (-1)^n * Σ_{S⊆[n]} (-1)^|S| * Π_i (Σ_{j∈S} A[i][j])`.
   - Cutoff `n <= 14`: `countMode = "EXACT_RYSER"`.
   - `n > 14`: `countMode = "STRUCTURAL_FALLBACK"`, `validDrawCount = null`; expose structural metrics only: min out-degree, max out-degree, degree histogram, a quick Hall/propagation impossibility check (e.g., forced singleton propagation), solver-feasibility. No exponential counting.
   - `banTwoCycles` honesty: `n <= 8` → exact 2-cycle-constrained count via backtracking with a node budget (`countMode = "EXACT_BACKTRACK_2CYCLE"`, unless the budget is exceeded); `n > 8` (and ≤ 14, or budget exceeded) → Ryser count labeled `countMode = "UPPER_BOUND_RYSER_2CYCLE"`, `upperBound = true` ("upper bound — before 2-cycle filter"); `n > 14` → structural fallback as above. Rationale: exact constrained backtracking at n ≥ 9 can blow up toward 9!/10! nodes inside Lambda; the cutoff keeps latency bounded while labeling every non-exact count honestly.
   - **Rule damage ranking** (`ruleDamage`): for each active manual exclusion and each checked year toggle, `lostDraws = valid_draws(without rule) - valid_draws(current)`; exact when counting is exact (n ≤ 14; with `banTwoCycles` uses Ryser upper-bound deltas labeled `ruleDamageMode: "UPPER_BOUND"`). Above n = 14 `lostDraws` is `null` and mode is `"STRUCTURAL"` with structural entries. Each Ryser evaluation is ~n·2^n ops (n=14 measured ~22 ms).
   - **Candidate un-added rules ranking** (`candidateRules`): directed pairs `(u,v)` not currently forbidden (UI can add a mutual pair as two rules). For `n <= 10` without `banTwoCycles`: exact `lostDraws` (one Ryser per candidate, ≤ 90 candidates for n=10) sorted desc for top 10 (`rankingMode: "EXACT"`). With `banTwoCycles` and `n <= 14`: Ryser upper-bound deltas (`rankingMode: "UPPER_BOUND"`). For `n > 10` without ban, or `n > 14`: structural proxy scored by `(n - out_degree) + (n - in_degree)` with `lostDraws: null` (`rankingMode: "STRUCTURAL"`), top 10.

4. **Forced pairs & dead edges — Dulmage-Mendelsohn (`decomposition.py`)**
   - Requires one perfect matching `M` (if infeasible, return `{forcedPairCount: 0, deadEdgeCount: 0, decompositionMode: "NOT_APPLICABLE"}`).
   - Build directed graph `H` on givers: for every allowed edge `(u, v)`, let `w = M^{-1}(v)`; if `w != u` add arc `u -> w`. (Self arcs are the matching edges and add nothing.)
   - Run **Tarjan SCC** (iterative, O(n + |E|)).
   - **Forced pairs**: matched edge `(u, M(u))` belongs to every perfect matching iff `u` is in a singleton SCC (`|SCC| == 1`). `forcedPairCount` = number of such givers.
   - **Implicitly dead edges**: allowed non-matching edge `(u, M(w))` (`u != w`) can appear in some perfect matching iff `scc[u] == scc[w]` (an alternating cycle exists through it); otherwise dead. `deadEdgeCount` = count of allowed non-matching edges with `scc[u] != scc[w]`.
   - **Privacy**: return counts only, never pairs or member identifiers.
   - When `banTwoCycles` is on, DM is computed over `A` (bijection constraint only) and labeled `decompositionMode: "UNCONSTRAINED_2CYCLES"`: forced/dead counts are valid lower bounds for the constrained problem (every 2-cycle-free draw is a valid bijection); this is surfaced in the UI tooltip.
   - Tests cross-check `forcedPairCount` and `deadEdgeCount` against brute-force enumeration of all perfect matchings for `n <= 7`.

5. **Minimal-disruption late dropout repair (`repair.py`)**
   - Inputs: active `V` (n), dropped `D`, admissible `A` (already excludes self/forbidden; `D` removed from giver/receiver sets), current matching `M`, locked givers `L = {u : M(u) exists and giftBought[u] == true}`, `banTwoCycles`.
   - `G_D = M^{-1}(D)`, `R_D = M(D)`. Remove `D` and its edges; remaining active set `V' = V \ {D}` (n-1). `G_D` is the unmatched giver, `R_D` the unmatched receiver.
   - **Fast path (1-edge splice)**: if `G_D != R_D`, `G_D not in L`, `A[G_D][R_D]` allowed, and (if `banTwoCycles`) adding `G_D -> R_D` creates no 2-cycle (i.e., current `M(R_D) != G_D`) → new assignment `G_D -> R_D`; all other edges unchanged. `edgesFlipped = 1`, `unaffectedCount = (n-1) - 1`, `reassigned[G_D] = true`, `giftBought[G_D] = false` (it was already false). Return.
   - **General path (shortest alternating BFS)**: in `V'`, build augmenting paths from unmatched giver `G_D` to unmatched receiver `R_D`:
     - From giver `u`: traverse allowed edges `(u, v)` (including to `R_D`); if `v` is currently matched to giver `u'` (`M(u') = v`), can continue `v -> u'` **only if `u' not in L`** (locked givers and their receivers are frozen) — note `G_D` is unmatched so never locked; `D` excluded.
     - BFS (edge counts as unit step) gives a shortest path; flip: unmatched edges on path become matched, matched edges become unmatched. Only givers on the path change assignments; locked givers are never on it.
     - **2-cycle guard when `banTwoCycles`**: validate the candidate matching with `invariants.validate`. If it creates a 2-cycle, temporarily forbid the new edge(s) that close the 2-cycle in `A` and re-run BFS; up to `2n` retries. If still failing → `MANUAL_HOST_RESET_REQUIRED` with `reason: "TWO_CYCLE_BLOCKED"`.
     - **No path found**: also run the same BFS ignoring locks (diagnostic only). If an unlocked path exists → `lockedEdgesBlocking: true`; else `lockedEdgesBlocking: false` (`reason: "NO_ALTERNATING_PATH"`). Either way return `MANUAL_HOST_RESET_REQUIRED` (HTTP 422) and **write nothing**; bought gifts are never corrupted.
   - **Outputs**: `{status: "REPAIRED", changedGivers: [...], edgesFlipped: len(changedGivers), unaffectedCount: (n-1) - len(changedGivers), reassignedGivers: changedGivers}` or `{status: "MANUAL_HOST_RESET_REQUIRED", lockedEdgesBlocking, reason}`.
   - Changed givers get `reassigned = true` and `giftBought = false` (all changed givers were unlocked, enforced again in the DynamoDB condition).
   - **Honest disclosure** (docs + UI tooltip on Match Card): a 1-edge splice lets `G_D` observe that `D` dropped out and that they now have `R_D`, so `G_D` can infer `D` originally had `R_D`. The UI/docs state "minimal disruption, not zero inference"; the zero-leak promise covers the organizer/group, not an individual's inference from a visible dropout event.

6. **Invariants & test suite map (`backend/tests/`)**
   - `test_solver.py`: bijection, no self-loops, no forbidden edges, history merge ignores departed members, 2-cycle rule respected; impossible graphs; deterministic seeds.
   - `test_ryser.py`: Ryser permanent cross-checked against brute-force permutation count for `n <= 7` including derangements `!n`; n > 14 fallback shape; 2-cycle count mode labels.
   - `test_decomposition.py`: DM forced/dead counts vs brute-force enumeration for `n <= 7`; Hall bottleneck counts vs brute force; privacy (only int counts).
   - `test_repair.py`: direct 1-edge splice; blocked splice triggers minimal BFS flip and every non-path edge is preserved identically; locked `giftBought` refusal returns `MANUAL_HOST_RESET_REQUIRED` without mutating; 2-cycle guard; all results pass full invariants validator.
   - `test_fuzz.py`: 100+ randomized trials (n 3..9, random exclusions, random banTwoCycles) checking solver validity, Ryser vs brute force (n ≤ 7), forced/dead vs brute force (n ≤ 6), repair validity/preservation.
   - `test_privacy.py`: handler responses for host endpoints and audit contain no `receiverSub`/pair keys; structured logger output contains only whitelisted keys across happy/error paths.
   - `test_demo_isolation.py`: demo handler rejects non-`DEMO#` keys and any `EX#`/`SERIES#` identifiers with `403`; no real-mode scope reachable from `/demo/*`.
   - `test_handlers.py`: route contract tests with a fake in-memory store (status codes, conditional conflicts, 403s, wishlist access rule: self or caller's assigned giver only).

### 2.6 Zero-Leak Threat Model

| Threat | Control |
| :--- | :--- |
| Host or member reads all assignments | No route lists/queries `ASSIGN#*` except `my-match` (`GetItem ASSIGN#callerSub`) and internal server-side reads inside draw/repair/archive handlers whose responses are explicit blind projections. Host is a normal member; there is no admin/peek route or UI. |
| Host endpoint payload leaks pairs | Response builders whitelist fields. `ExchangeView` includes members, rules, past-year counts, blind analysis, and audit — never assignments. `my-match` returns only the caller's single `receiverSub`-derived view (name/city/wishlist) and flags. |
| Wishlist/address leakage | MEMBER wishlist fields are returned only to (a) the member themselves via `GET /v1/exchanges/{id}` (`myWishlist`) or (b) the caller whose own `ASSIGN#callerSub.receiverSub == targetSub` in `my-match`. Host has no bypass. |
| CloudWatch log leakage | `handlers/logging.py` exposes `log_event(event_type, **fields)` with a hardcoded allow-list: `eventType`, `route`, `status`, `drawVersion`, `activeCount`, `boughtCount`, `edgesFlipped`, `unaffectedCount`, `droppedCount`, `latencyMs`, `errorCode`, `exchangeId`/`sessionId`. Request bodies, subs, names, `receiverSub`, wishlists, shipping notes, and exception payloads are never logged. No API Gateway access logging of bodies; Lambda errors mapped to safe codes before raising. |
| Error message leakage | `errors.py` maps engine failures to blind messages (`IMPOSSIBLE_DRAW` returns only violating/available counts). Validation errors name fields, not forbidden pair values. |
| Demo route crossing into real data | Route `/demo/*` resolves `scope = DEMO#<sessionId>` from validated path segment; `store.py` has `assert_demo_key(key, sessionId)` and key builders accept a `Scope` object (never raw client strings). Client-supplied `exchangeId`/`seriesId` bodies are rejected with `403 DEMO_SCOPE_VIOLATION` when present/non-demo. Demo queries use only `PK = DEMO#<sid>` / `DEMO_SERIES#<sid>`. Test `test_demo_isolation.py` verifies. |
| Demo data abuse / cost | Stage throttling 20 rps/40 burst; 2-hour TTL; session creation rate-limited by stage throttle; no reserved concurrency. |
| Token/caller spoofing | Real mode `callerSub` comes exclusively from the verified JWT claim (`authorizer.jwt.claims.sub`). Body/query `sub`/`callerSub` fields are ignored or rejected. Demo persona must be a seeded member of that session. |
| 2-cycle/history leaks from math panel | All decomposition and bottleneck outputs are blind counts (`forcedPairCount`, `deadEdgeCount`, `violatingGivers`, `availableRecipients`). Rule labels are rules the host authored (input, not output). |
| Reassignment inference | Disclosed honestly in UI/docs for the 1-edge splice; not claimed to be zero-inference. |
| Secrets in git | No `.env`, credentials, or passwords committed; `.gitignore` covers `.env*`, `*.zip`, `node_modules`, `dist`, `cdk.out`. Cognito test passwords printed once by script, not persisted. |

### 2.7 Frontend State & Component Tree

Stack: React 18 + Vite + TypeScript + Tailwind CSS v4 (`@tailwindcss/vite`), `react-router-dom`. No state library — React Context + hooks.

Aesthetic tokens: base slate/charcoal (`#0b1018` / `#111827` / `#1e293b`), muted pine green (`#2f6f5e` / `#3f8f78`), warm amber/gold (`#d6a545` / `#f2c94c`), off-white text, sharp typography (Space Grotesk display + Inter body via Google Fonts with system fallback), thin borders, no holiday clipart. Subtle dark-winter gradient/mesh background on Landing; dense, legible cards elsewhere.

Auth client (`frontend/src/lib/authClient.ts`): direct Cognito IDP JSON API calls via `fetch` to `https://cognito-idp.<region>.amazonaws.com/` with headers `Content-Type: application/x-amz-json-1.1`, `X-Amz-Target: AWSCognitoIdentityProviderService.<Action>`:
- `SignUp` (email/password), `ConfirmSignUp`, `InitiateAuth` (`USER_PASSWORD_AUTH`), `InitiateAuth` (`REFRESH_TOKEN_AUTH`).
- Uses `IdToken` as API `Authorization: Bearer`. Tokens stored in `sessionStorage` (cleared on tab close; trade-off vs memory-only refresh loss, acceptable for hackathon) with auto-refresh 5 min before expiry.
- Rationale: avoids Amplify JS bundle/Buffer polyfills and Hosted UI redirects; fully transparent; app client allows `ALLOW_USER_PASSWORD_AUTH` + `ALLOW_REFRESH_TOKEN_AUTH`.

Routing:
- `/` Landing & Sign-In dashboard entry (`Try Demo Sandbox` → `POST /demo/sessions` → `/demo/:sessionId/setup`; `Sign In / Create Account` → `/auth`).
- `/auth` Sign in / sign up / confirm code.
- `/app` My Rooms list (`GET /v1/me`) + Create exchange modal + Join by exchange ID link `/app/join/:exchangeId`.
- `/app/ex/:exchangeId/:view` where `view ∈ {setup, wishlist, match, host}` (real mode).
- `/demo/:sessionId/:view` same workspace wrapped in `DemoLayout` (persistent sandbox banner + persona switcher). Demo persona is sticky in context; switching re-fetches the view as that persona.

Contexts:
- `AuthContext`: `{status, sub, email, idToken, signIn, signUp, confirm, signOut, authedFetch}`; `authedFetch` attaches token and retries once on 401 after refresh.
- `DemoContext`: `{sessionId, expiresAt, personas, activePersona, setActivePersona, demoFetch}`; `demoFetch` attaches `X-Demo-Persona` and routes errors to toast.
- `ExchangeContext` (per workspace): exchange view, refresh, optimistic-free mutations.

Component tree:
```
App
├─ ThemeShell (header: brand, auth state / persona switcher; footer)
├─ LandingPage
│  ├─ Hero (headline, zero-leak promise, CTAs Try Demo / Sign In)
│  ├─ PromiseGrid (5 promises)
│  └─ HowItWorks (3 steps, dark winter illustration via CSS)
├─ AuthPage (SignInForm | SignUpForm | ConfirmForm)
├─ MyRoomsPage
│  ├─ CreateExchangeModal (name, budgetInr, shipByDate, banTwoCycles, optional seriesId)
│  └─ RoomCardList (RoomCard → Workspace)
└─ WorkspacePage (real | demo)
   ├─ DemoBanner (sandbox warning, expiry, PersonaSwitcher)
   ├─ ExchangeHeader (name, budget, ship-by, StatusPill, drawVersion)
   ├─ NavTabs (Setup · Wishlist · My Match · Host[if isHost])
   ├─ SetupView
   │  ├─ RosterCard (MemberRow: name, CityBadge, HostBadge, status, pre-draw remove)
   │  ├─ RulesPanel (host, pre-draw): ExclusionEditor (from/to selects, add/remove), MutualExclusionToggle, YearToggleList (year + pairCount checkbox), BanTwoCyclesToggle
   │  ├─ FeasibilityBadge (VALID DRAW POSSIBLE / IMPOSSIBLE / UNDETERMINED)
   │  └─ MathPanel: CountCard (validDrawCount + countMode chip + upper-bound note), BottleneckCard (if impossible: "N givers share only M recipients", restorations), RuleDamageList, CandidateRuleList (with rankingMode chip), ForcedDeadCard (forcedPairCount, deadEdgeCount, decompositionMode)
   ├─ WishlistView
   │  ├─ PrivacyNote ("Only your Secret Santa sees this.")
   │  └─ WishlistForm (city, ItemEditor rows: title/priceInr/link add/remove, shippingNote, addressLine, Save)
   ├─ MatchView
   │  ├─ EmptyState (pre-draw)
   │  └─ MatchCard: ReceiverIdentity (name, city), RouteArrow ("Delhi -> Jaipur"), BudgetReminder, WishlistReadOnly (items/links, shipping note/address), BoughtToggle ("I bought my gift"), ReassignedNotice (if reassigned), InferenceTooltip
   └─ HostView (host only; hidden/blocked otherwise)
      ├─ DrawPanel (Lock & Draw button, confirm dialog, impossibility explanation, draw result)
      ├─ DropoutPanel (active member select + "Mark Dropped Out → Repair", repair result metrics, locked-edges 422 alert)
      ├─ ArchivePanel (year input, archive action, past-year summary)
      └─ AuditFeed (rows: eventType, drawVersion, activeCount, boughtCount, edgesFlipped, unaffectedCount, timestamp; no names)
Shared UI: Card, Button, Badge, StatusPill, CityBadge, Toggle, Select, Field, Modal, Toast, Skeleton, EmptyState, CopyButton, Tooltip
```

Every workspace action shows explicit loading/error states; all mutations re-fetch `ExchangeView` (or apply server-returned projections) so UI never holds stale blind counts.

### 2.8 Constraints, Limits, and Explicit Assumptions

- **Max members = 40** per exchange (DynamoDB transaction item limit; also `MAX_MEMBERS` validation on join/seed). Draw transaction ≤ 42 items; repair ≤ 43; archive ≤ 41.
- **Exact counting cutoff n ≤ 14** (Ryser). Exact 2-cycle-constrained counting n ≤ 8 (upper-bound Ryser for 9–14, structural above 14). Candidate-rule ranking exact for n ≤ 10 without 2-cycle ban (Ryser upper-bound when `banTwoCycles` ≤ 14, structural above); rule-damage exact for n ≤ 14 without ban (Ryser upper-bound when `banTwoCycles`, structural above 14).
- **Series / multi-year history**: `seriesId` is optional at exchange creation (defaults to new id); passing an existing `seriesId` links the new exchange to previous years. `pastYears` lists all years with HIST rows for the series; toggling a year adds its pair edges (only between current active members) to `F`. Real-mode archives write to `SERIES#<seriesId>`; demo archives write to `DEMO_SERIES#<sessionId>`. Anyone holding a `seriesId` can link an exchange to it, but HIST rows are never exposed as pairs — only counts — and past-year pair edges are private host-side exclusions.
- **Rules are editable only while `OPEN`** (`409 RULES_LOCKED` after draw); roster mutations after draw happen only through dropout repair.
- **Host cannot drop themselves or leave** (`403 HOST_CANNOT_BE_DROPPED` / `HOST_CANNOT_LEAVE`) so an exchange always retains a host; host still participates blindly and has their own ASSIGN row.
- **Wishlist editing allowed pre- and post-draw** (receiver privacy unchanged; a giver may see updated notes).
- **Cognito test accounts**: created + admin-confirmed via `scripts/seed-cognito-users.ps1` (passwords printed once, never written to repo); regular users get email verification code at sign-up.
- **AI tools disclosure**: to be listed in `docs/WRITEUP.md` (e.g., Command Code / Claude Code + models used during build).
- **Deadline cut list** (if behind schedule): drop CandidateRuleList exact ranking UI → structural only; drop archive UI polish; reduce Landing visuals; never cut demo sandbox, zero-leak isolation, engine tests, or smoke verification.
