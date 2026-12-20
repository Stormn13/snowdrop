# Audit Report — Secret Santa, Sorted

**Date:** Dec 20, 2026 (IST) · **Mode:** read-only QA / security / UX / submission-readiness audit
**Live app:** https://main.d2n9m9y3pc6bsl.amplifyapp.com
**API:** https://gi4n1rft4j.execute-api.ap-south-1.amazonaws.com
**Repo:** https://github.com/Stormn13/secret-santa-sorted (PUBLIC)
**Commit audited:** `342392e` (main, clean working tree, pushed)
**Deadline:** Dec 20, 2026 midnight IST

> No code or AWS resources were modified during this pass. The only writes were throwaway
> `DEMO#` sandbox sessions created through the public demo API (the designed judge path;
> they auto-expire via 2-hour TTL).

---

## Verdict

| Area | Result |
| :--- | :--- |
| Live deployment & routing | **PASS** |
| Isolation & zero-leak security | **PASS** |
| Functional E2E flow & algorithms | **PASS** |
| Submission readiness | **PASS with one documentation gap** (AI-tools disclosure not in README; present in WRITEUP) |

No P0 blockers found. One P1 (README AI disclosure), plus small P1/P2 polish items below.

---

## 1. Live Deployment & Routing

| Check | Evidence | Result |
| :--- | :--- | :--- |
| `/` returns 200 `text/html` | `HEAD / -> 200 OK ct=text/html` | PASS |
| SPA deep links return 200 `text/html` | `HEAD /demo`, `/demo/abc/setup`, `/app`, `/app/ex/xyz/host`, `/auth` -> all `200 OK ct=text/html` | PASS |
| Static assets not hijacked by rewrite | `/assets/index-B3tnT-Eh.js -> 200 text/javascript`, `/assets/index-CymEGr2M.css -> 200 text/css` | PASS |
| Landing loads with zero console errors | Playwright `console_messages(level=error)` -> `Total messages: 0 (Errors: 0, Warnings: 0)` | PASS |
| Zero failed network requests | Playwright network list: `/ 200`, Google Fonts CSS `200`, JS `304`, CSS `304`, two woff2 `200`; workspace page 8 requests, 0 with 4xx/5xx | PASS |
| CORS preflight (Amplify origin) | `OPTIONS /demo/sessions` -> `204`, `access-control-allow-origin: https://main.d2n9m9y3pc6bsl.amplifyapp.com`, methods `DELETE,GET,OPTIONS,POST,PUT`, headers `authorization,content-type,x-demo-persona`, `max-age 3600` | PASS |
| CORS preflight (`/v1`) | `OPTIONS /v1/me` -> `204` with same locked origin/methods/headers | PASS |
| Foreign origin gets no ACAO | `POST /demo/sessions` with `Origin: https://evil.example.com` -> `201`, **no** `access-control-allow-origin` header (browser blocks) | PASS (note below) |
| Desktop 1440×900 layout | Playwright `scrollWidth=1425 == clientWidth=1425` (no horizontal overflow) | PASS |
| Mobile 390×844 layout | Playwright viewport `390` -> `clientWidth=375`, `scrollWidth=375`; landing + `/demo/.../setup` screenshots render cleanly, no overflow | PASS |
| `/favicon.ico` | `HEAD /favicon.ico -> 404` | **P2** — icon is an inline `data:` SVG in `index.html`; the 404 is a default browser probe, not a broken UI asset. Optional: add `public/favicon.ico` or `<link rel="icon">` already present. |
| Bare `/demo` (no session id) | Client route `/demo` has no match -> redirects to `/` (`location.pathname === "/"`) | **P2** — consider a route that starts a demo session or redirects to a "create sandbox" screen. |

---

## 2. Real Mode vs. Demo Sandbox Isolation & Zero-Leak Security

| Check | Evidence | Result |
| :--- | :--- | :--- |
| Unauth `/v1/*` -> 401 | `GET /v1/me` no token -> `401 {"message":"Unauthorized"}`; `POST /v1/me` -> `401`; `GET /v1/exchanges/EX%23abc` -> `401`; invalid JWT `Bearer not.a.jwt` -> `401` | PASS |
| JWT authorizer only on `/v1/*` | API Gateway routes: `GET/POST/PUT/DELETE /v1/{proxy+}` = `JWT`; `GET/POST/PUT/DELETE /demo/{proxy+}` = `NONE`. Authorizer `cognito-jwt` issuer `https://cognito-idp.ap-south-1.amazonaws.com/ap-south-1_R4PqEExJf` | PASS |
| Host view exposes no `receiverSub` / pairs | Host `GET /demo/sessions/{id}` keys: `mode,exchangeId,name,budgetInr,shipByDate,currency,status,drawVersion,banTwoCycles,excludedYears,seriesId,memberCount,boughtCount,isHost,mySub,members,exclusions,pastYears,myWishlist,analysis`. No `receiverSub`, no `ASSIGN#`, no pair map. Post-draw `analysis` is `null` | PASS |
| Host view exposes no other members' wishlists/addresses | Every member object: `{sub, displayName, city, isHost, status}` — 0 members carry `wishlistItems`/`shippingNote`/`addressLine`. Only the host's own `myWishlist` is returned (`{city:"Delhi",wishlistItems:[],shippingNote:"",addressLine:""}`) | PASS |
| `my-match` returns only caller's card | All 6 personas got `200` with `{exchangeName,budgetInr,shipByDate,match}`; `match` omits `receiverSub`; card is scoped by `X-Demo-Persona` (demo) / JWT sub (real) | PASS |
| Demo scope violation -> 403 | Path: `GET /demo/sessions/EX%23abc` -> `403 DEMO_SCOPE_VIOLATION`; `GET /demo/sessions/SERIES%23abc` -> `403`; body: `POST /demo/sessions {"exchangeId":"EX#abc"}` -> `403`; `{"seriesId":"SERIES#abc"}` -> `403` | PASS |
| DynamoDB TTL enabled on table | `describe-time-to-live secret-santa-main` -> `TimeToLiveStatus: ENABLED`, `AttributeName: ttl` | PASS |
| Every `DEMO#` item has a future TTL; real items none | Full table scan: `scanned=802`, `demo=723`, `real=79`, `demo_missing_ttl=0`, `real_with_ttl=0`, `demo_ttl_in_future=723`; prefixes only `DEMO, DEMO_SERIES, EX, SERIES`. (Smoke re-run scan: `scanned=1069, demoItems=515, demoHistory=475, realItems=79` — PASS.) | PASS |
| CloudWatch logs zero-leak | 779 recent Lambda log messages across 8 streams: only whitelisted JSON `eventType/route/method/status/latencyMs/mode/scopeId`. Case-insensitive scan for `receiverSub|wishlist|shippingNote|addressLine|demo:meera|demo:kabir|@example.com|giftBought.*true` returned 3 hits — all were the literal route name `PUT .../wishlist` in log metadata, **not** wishlist contents. Smoke log audit: 30 records / 9 streams -> PASS. | PASS |
| No secrets / `.env` / keys in repo or bundle | `git grep AKIA` -> 0; `aws_secret_access_key|PRIVATE KEY` -> 0; no `.env*` files; tracked sensitive-name scan only matched `infra/lib/secret-santa-stack.ts`; `git log --all -S AKIA` and `-S aws_secret_access_key` -> 0 commits. `frontend/dist` contains only `index.html`, `assets/index-B3tnT-Eh.js`, `assets/index-CymEGr2M.css`. `.gitignore` covers `.env*`, `*.pem`, `*.key`, `infra/outputs.json`, `dist/`, `.commandcode/`. | PASS |
| Public API Gateway config | Throttling `Rate=20 rps`, `Burst=40`; CORS origins `["http://localhost:5173","https://main.d2n9m9y3pc6bsl.amplifyapp.com"]`; Lambda `python3.13 arm64 256MB 15s`, `ReservedConcurrentExecutions=null` | PASS |
| Cognito users | 4 users, all `CONFIRMED` (3 seeded test accounts + 1 extra). No passwords in repo. | PASS |

**Note on foreign-origin `POST /demo/sessions`:** the API returned `201` to a non-browser client with `Origin: https://evil.example.com`, but with **no** `access-control-allow-origin` header, so a real browser cannot read the response. This is standard CORS (the server still executes the request). Low risk for a demo-only endpoint; if desired, reject unknown `Origin` in the demo handler. **P2**.

---

## 3. End-to-End Functional Flow & Algorithm Verification

### Automated suites
- `python -m pytest backend/tests -q` -> **59 passed**, 1 warning, 2.12s.
- `frontend`: `npm run build` (`tsc --noEmit && vite build`) -> **green**, 43 modules, `dist/index.html 1.20 kB`, CSS `25.12 kB`, JS `233.70 kB`.
- `scripts/smoke.ps1` against live API -> **94 checks, 0 failures** (`ALL SMOKE CHECKS PASSED`), DynamoDB audit PASS, CloudWatch audit PASS.
- Engine purity: no `boto3`/`botocore`/`import aws` in `backend/src/engine/*.py`.

### Live `/demo` flow (verified via API + Playwright)

| Step | Evidence | Result |
| :--- | :--- | :--- |
| a) Seeded room loads | `POST /demo/sessions` -> `201`, 6 personas across Delhi/Pune/Hyderabad/Bengaluru/Mumbai/Jaipur, `pastYears: [{2025,6},{2024,6}]`, `validDrawCount: 116`, `countMode: EXACT_RYSER` | PASS |
| b) Make draw impossible | Added `demo:ananya -> {host,meera,isha,kabir,rohan}` -> `feasible:false`, `validDrawCount:0`, `bottleneck: {violatingGivers:1, availableRecipients:0, message:"1 givers share only 0 allowed recipients"}`, `restorableBy` returns 5 ranked single-rule removals (`Remove Ananya -> Aarav -> 34 valid draws`, etc.). UI shows `No valid draw exists` + `Blind Hall bottleneck` + 5 `Remove rule` buttons; next-step banner switches to `current rules make a draw impossible — adjust them in Setup & math`. Screenshot verified, 0 console errors. | PASS (UI grammar nit below) |
| c) Relax rule + forced count + draw | Removing one exclusion -> `feasible:true`, `validDrawCount:34`, `forcedPairCount:1` (blind count only, no names). Clean session: `excludedYears:[2025]` -> 29 draws; `[2024,2025]` -> 4 draws, feasible. `POST /draw` -> `200 drawVersion:1`. | PASS |
| d) Persona match card + bought lock | `GET /my-match` for all 6 personas -> `200`, each sees only own card; `demo:meera -> Kabir`; `PUT /gift-bought {"bought":true}` -> `200 {giftBought:true, boughtCount:1}` | PASS |
| e) Dropout repair + version bump + locked buyer | Unrelated dropout (`demo:ananya`) after Meera bought: `200 REPAIRED`, `edgesFlipped:2`, `unaffectedCount:3`, `droppedCount:1`, `drawVersion:2`; Meera still sees `Isha`, `giftBought:true`, `reassigned:false`. Locked-edge refusal: dropping Meera's actual receiver -> `422 MANUAL_HOST_RESET_REQUIRED` (`lockedEdgesBlocking:true`), no mutation (`drawVersion` still 1, memberCount 6, Meera's card unchanged). Audit feed keys: `activeCount,boughtCount,createdAt,drawVersion,droppedCount,edgesFlipped,eventType,unaffectedCount` — no subs/pairs. | PASS |
| Archive | Earlier live run: `Archived 5 pairs into the 2026 blind history`; response blind (year + pairCount). | PASS |

### Jargon / plain-English review
Technical terms in **primary UI copy** (not just docs/tooltips):
- `frontend/src/components/ui.tsx:128` — `"Exact count (Ryser)"` (shown as the count-mode chip on Setup & math and Host).
- `frontend/src/pages/LandingPage.tsx:14` — `"…reports impossible rules with a blind Hall bottleneck…"`.
- `frontend/src/views/SetupView.tsx:470` — `"Blind Hall bottleneck: N givers share only M allowed recipients."`
- `frontend/src/views/SetupView.tsx:539-540` — `"…Ryser counts all valid bijections before the 2-cycle filter…"`.
- `frontend/src/views/HostView.tsx:199,205` — `"bounded 2-cycle search"`, `"Commits a valid bijection…"`.
- `"No mutual swaps (no 2-cycles)"` is explained by its helper line (`Forbids A↔B`), so acceptable.

**P1** — Replace the judge-facing jargon with plain English: `"Exact count (Ryser)"` -> `"Exact count"`; `"Hall bottleneck"` -> `"blind bottleneck"`; `"bijection"` -> `"valid draw"`; keep the algorithm names in docs/tooltips. This does not affect correctness — the count mode and labels remain accurate.

**P2** — Grammar: `backend/src/engine/feasibility.py:66` emits `"{violating} givers share only {available} allowed recipients"` even when `violating == 1` (rendered as `1 givers share only 0 allowed recipients`). Also the IMPOSSIBLE card repeats the same bottleneck sentence twice (`No valid draw exists` + message + `Blind Hall bottleneck: …`).

**Honest caveat check:** 1-edge splice inference caveat is present in `frontend/src/App.tsx:148` (footer), `frontend/src/views/MatchView.tsx:210-216` (expandable disclosure), `README.md:129`, `docs/WRITEUP.md:88`. **PASS.**

---

## 4. Winter Hacks Submission Readiness

| Check | Evidence | Result |
| :--- | :--- | :--- |
| Commit dates within Dec 17–20, 2026 | `git log` shows 10 commits, all `2026-12-20` (15:32–17:03 +0530) by `Stormn13` | PASS |
| Working tree / push state | `git status --short --branch` -> `## main...origin/main` (clean); remote `https://github.com/Stormn13/secret-santa-sorted.git` | PASS |
| Repo public | `GET https://github.com/Stormn13/secret-santa-sorted` -> `200`; visibility PUBLIC | PASS |
| README: problem, architecture, AWS services | Sections: What it does, Architecture (Mermaid + AWS service table), Repository layout, Local dev, API reference, Security & privacy, Honest limitations | PASS |
| README: honest limitations/cutoffs | Lists 1-edge splice inference, 2-cycle exact only ≤8, structural fallback >14, host can't leave, demo TTL | PASS |
| README: test commands | `pytest backend/tests -q`, `cdk synth/deploy`, `npm run dev`, `deploy-frontend.ps1`, `smoke.ps1` documented | PASS |
| README: **explicit AI coding tools disclosure** | **Missing.** README line 60 only lists `WRITEUP.md ... AI tools` in the layout tree. The actual disclosure exists in `docs/WRITEUP.md:99-102` (`Command Code` used; no other AI tools). | **P1** |
| Video script shows AWS visibly | `docs/VIDEO_SCRIPT.md` has a dedicated 30s segment: DynamoDB `secret-santa-main` items + `ttl`, Lambda `secret-santa-api` config, CloudWatch `/aws/lambda/secret-santa-api` structured logs, API Gateway `secret-santa-api` routes + JWT authorizer + CORS, Cognito `secret-santa-users`. Resource names verified to match the deployed stack. | PASS |
| Video not yet recorded/uploaded | `TODO.md` M6 items still unchecked; no video URL in README/WRITEUP | **P1 (action item, not a code defect)** |

---

## Findings by Severity

### P0 — Blocker
_None found._ The live app is deployed, routes work, isolation and zero-leak checks pass, the full demo flow works, tests and build are green, and the repo is public with commits in the date window.

### P1 — High Judge Impact

1. **README lacks explicit AI-tools disclosure**
   - File: `README.md` (no AI disclosure section; `docs/WRITEUP.md:99-102` has it).
   - Evidence: `Select-String README.md -Pattern "AI|Command Code"` returned no matching disclosure line; only the layout row `WRITEUP.md ... AI tools`.
   - Impact: judges reading only the README may mark the required AI-tool disclosure as missing.
   - Fix: add a 2–3 line “AI coding tools used” section to `README.md` naming **Command Code** (and “no other AI coding tools”), mirroring `docs/WRITEUP.md`.
2. **Algorithm jargon in primary UI copy**
   - Files: `frontend/src/components/ui.tsx:128`, `frontend/src/pages/LandingPage.tsx:14`, `frontend/src/views/SetupView.tsx:470,539`, `frontend/src/views/HostView.tsx:199,205`.
   - Evidence: live UI renders `Exact count (Ryser)` and `Blind Hall bottleneck` on the main setup card; landing copy says `blind Hall bottleneck`; `"bijection"` appears in Host copy.
   - Impact: judges see implementation names instead of plain English in the main flow.
   - Fix: change user-facing labels to `Exact count`, `blind bottleneck`, `valid draw`; keep `Ryser / Hall / bijection` in docs and secondary explanations.
3. **Demo video not yet recorded/uploaded**
   - File: `TODO.md` Phase 6 (`Record demo video`, `Add video URL`), `README.md` (no video link).
   - Impact: required submission deliverable still pending.
   - Fix: record the ~2:40 script in `docs/VIDEO_SCRIPT.md` (AWS console segment at 2:15–2:45), upload unlisted/public, add URL to README + WRITEUP.

### P2 — Polish

1. **Bottleneck grammar for singular counts**
   - File: `backend/src/engine/feasibility.py:66`.
   - Evidence: live response `{"message":"1 givers share only 0 allowed recipients"}`.
   - Fix: use `"1 giver shares only …"` when `violating == 1`.
2. **Duplicate bottleneck sentence in IMPOSSIBLE card**
   - File: `frontend/src/views/SetupView.tsx` (danger banner renders `bottleneck.message` and then `Blind Hall bottleneck: {violatingGivers} givers share only {availableRecipients} …`).
   - Evidence: Playwright innerText showed `1 givers share only 0 allowed recipients` twice.
   - Fix: render only the structured line, or only `bottleneck.message`.
3. **`/favicon.ico` 404**
   - Evidence: `HEAD /favicon.ico -> 404`. `index.html` uses an inline `data:` SVG favicon.
   - Fix: add `frontend/public/favicon.ico` (or ignore; UI renders its inline icon).
4. **Bare `/demo` redirects to `/`**
   - Evidence: Playwright `GET /demo` -> `location.pathname === "/"`.
   - Fix: add a `/demo` route that creates a sandbox session (same as the Try demo button) or a clear landing anchor.
5. **Foreign-origin requests execute on `/demo/*` (no ACAO returned)**
   - Evidence: `POST /demo/sessions` with `Origin: https://evil.example.com` -> `201`, no `access-control-allow-origin`.
   - Fix (optional): reject unknown `Origin` on `/demo/*` with `403` in the handler/router.

---

## Time estimate vs. midnight IST deadline

- P1 README AI disclosure: ~2 min (edit + commit).
- P1 UI jargon pass: ~10 min (4 files, rebuild, redeploy Amplify, quick browser check).
- P2 bottleneck grammar + duplicate line: ~8 min (1 backend string, 1 JSX tweak, pytest, Lambda redeploy, frontend redeploy).
- P2 favicon + `/demo` route: ~10 min.
- P1 video recording/upload: ~20–30 min (script already exists).

**Total for P0+P1 code/docs fixes: ~15–20 min** (plus ~15 min redeploy/verify). Video adds ~25–30 min. Comfortably fits before midnight IST if started now. I will not apply any fixes until you approve.

---

## Commands run (for reproducibility)

```powershell
# Routing / assets
Invoke-WebRequest -Method Head https://main.d2n9m9y3pc6bsl.amplifyapp.com/{/,demo,/demo/abc/setup,/app,/auth,/assets/...}

# Security
curl.exe -i -X OPTIONS https://gi4n1rft4j.execute-api.ap-south-1.amazonaws.com/demo/sessions -H "Origin: https://main.d2n9m9y3pc6bsl.amplifyapp.com" ...
curl.exe -i https://gi4n1rft4j.execute-api.ap-south-1.amazonaws.com/v1/me

# AWS state (read-only)
aws dynamodb describe-time-to-live --table-name secret-santa-main --region ap-south-1
aws dynamodb scan --table-name secret-santa-main --region ap-south-1
aws logs describe-log-streams / get-log-events --log-group-name /aws/lambda/secret-santa-api
aws lambda get-function-configuration --function-name secret-santa-api
aws apigatewayv2 get-routes / get-authorizers / get-stage / get-api --api-id gi4n1rft4j
aws cognito-idp list-users --user-pool-id ap-south-1_R4PqEExJf

# Tests / build
python -m pytest backend/tests -q
cd frontend; npm run build
scripts/smoke.ps1

# Repo hygiene
git log --pretty=format:"%h %ad %s" --date=iso -20
git grep -n -I "AKIA" / "aws_secret_access_key" / "PRIVATE KEY"
git status --short --branch
```
