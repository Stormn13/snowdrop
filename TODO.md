# TODO — Secret Santa, Sorted

Deadline: **midnight IST, Dec 20, 2026** · Live URL: https://main.d2n9m9y3pc6bsl.amplifyapp.com
Plan & time boxes: `docs/PLAN.md` · Design: `docs/DESIGN.md` · AWS setup: `docs/AWS_SETUP.md`

## Phase 0 — Design & Readiness (STOP GATE) — DONE

- [x] Read `Agent.md` fully
- [x] Write `docs/DESIGN.md`, `docs/PLAN.md`, `docs/AWS_SETUP.md`, `TODO.md`
- [x] User approved design choices, IaC pick, and AWS readiness
- [x] AWS CLI v2 located + added to user PATH; CDK v2 installed
- [x] AWS authenticated via `aws login` (account `637113187449`, region `ap-south-1`)
- [x] Fresh public GitHub repo created: https://github.com/Stormn13/secret-santa-sorted
- [x] `.gitignore` created; no secrets committed; `git init` + pushes done
- [x] pytest installed

## Phase 1 (M1) — Engine + Tests — DONE

- [x] `engine/model.py` — members, forbidden merge (manual + selected past years, departed ignored), admissibility matrix, invariant validator
- [x] `engine/solver.py` — randomized Kuhn + 2-switch; `banTwoCycles` MRV backtracking with node budget (`FOUND` / `INFEASIBLE` / `SEARCH_LIMIT`)
- [x] `engine/ryser.py` — Gray-code Ryser permanent; exact 2-cycle backtracking (n ≤ 8); honest upper-bound/structural labels
- [x] `engine/decomposition.py` — giver digraph + iterative Tarjan SCC; blind forced/dead counts
- [x] `engine/feasibility.py` — feasibility, Hall bottleneck (Z_L/Z_R), rule restoration, rule damage, candidate ranking, year option damage
- [x] `engine/repair.py` — 1-edge splice, shortest alternating BFS skipping locked givers, 2-cycle guard, manual-reset result; full invariant validation
- [x] Tests: solver, Ryser vs brute force, decomposition vs brute force, repair, feasibility, 140-trial fuzz + random matrix/history fuzz
- [x] Gate: `python -m pytest backend/tests -q` green (45 tests at M1; 59 total after M2); timing Ryser n=14 ≈ 22 ms; zero AWS imports in `engine/`

## Phase 2 (M2) — Backend Handlers + Tests — DONE

- [x] `handlers/errors.py`, `handlers/logging.py` (whitelisted structured logger), `handlers/auth.py`, `handlers/util.py`
- [x] `handlers/store.py` — scope/key builders, demo partition guard, DynamoDB transactions (draw/repair/gift-bought/rules/archive/member add-remove), Decimal normalization, lazy boto3
- [x] `handlers/workspace.py` — create/join/view/rules/wishlist/draw/my-match/gift-bought/dropout/archive/audit/my-rooms
- [x] `handlers/demo.py` + `seed/demo_seed.py` — 6 members across 6 cities, 4 exclusions, 2024+2025 histories, sample wishlists, TTL
- [x] `handlers/router.py` — `/v1/*` JWT + `/demo/*` demo dispatch, demo scope input guard, safe error mapping, JSON responses
- [x] Tests: `test_handlers.py`, `test_privacy.py`, `test_demo_isolation.py` with in-memory `FakeStore`
- [x] Gate: full pytest green (59 tests), commit + push

## Phase 3 (M3) — CDK + First AWS Deploy — DONE

- [x] CDK stack `SecretSantaStack` (`infra/`): DynamoDB `secret-santa-main` + GSI1 + TTL; Cognito pool + client; HTTP API + JWT authorizer + explicit-method routes + CORS + throttled `$default` stage; Lambda `secret-santa-api` python3.13 arm64 256MB 15s; Amplify app `secret-santa-sorted` + `main` branch + SPA 200 rule
- [x] `cdk bootstrap aws://637113187449/ap-south-1` (CDKToolkit)
- [x] `cdk deploy SecretSantaStack` succeeded; outputs saved to gitignored `infra/outputs.json`
- [x] Live fixes: DynamoDB Decimal → int/float JSON normalization; logging level INFO + response-before-log; explicit CORS methods (no `ANY`) so preflight works
- [x] Gate: `POST /demo/sessions` 201, `GET /v1/me` no token 401, CloudWatch structured logs, DynamoDB demo keys + TTL verified

## Phase 4 (M4) — Frontend — DONE

- [x] Vite React TS + Tailwind v4 + react-router; dark winter theme (slate/charcoal, pine green, amber/gold)
- [x] `lib/api.ts`, `lib/authClient.ts` (direct Cognito IDP calls), `AuthContext`, `lib/types.ts`, `lib/workspaceApi.ts`
- [x] Landing page with Try Demo / Sign In CTAs and 5 promises
- [x] Auth page (sign in / sign up / confirm / resend)
- [x] My Rooms (GSI1 rooms, create modal, join by ID/link) + `/app/join/:exchangeId`
- [x] Workspace shell with demo banner, persona switcher (host first), header badges, tabs
- [x] SetupView: roster, exclusion editor (mutual option), year toggles with live impact, banTwoCycles, feasibility badge, math panel (counts, bottleneck/restorations, rule damage, candidate rules with quick-add, forced/dead)
- [x] WishlistView (private wishlist + city/shipping), MatchView (route arrow, receiver wishlist, bought toggle, reassigned notice, inference tooltip), HostView (lock & draw, dropout repair incl. locked-edge error, archive, blind audit feed)
- [x] Polish: pluralization, grammar, persona ordering, candidate quick-add; build green
- [x] Browser verification (Playwright): full demo flow incl. year toggle, draw, match card, bought toggle, locked-edge 422 refusal, successful repair, archive; real Cognito sign-in + My Rooms + workspace

## Phase 5 (M5) — Live Deploy + E2E Smoke + Cloud Audit — DONE

- [x] `scripts/seed-cognito-users.ps1` created 3 admin-confirmed test users (temp passwords printed once, not committed)
- [x] `scripts/deploy-frontend.ps1` — builds with CDK outputs, forward-slash zip (PS 5.1 fix), Amplify create/upload/start/poll; live at https://main.d2n9m9y3pc6bsl.amplifyapp.com
- [x] Live URL checks: `/`, `/demo/...` deep links return app shell; JS/CSS assets 200
- [x] `scripts/smoke.py` + `scripts/smoke.ps1` — 150 checks green across demo + real mode; DynamoDB scan: all demo items TTL, real items none, only expected key prefixes; CloudWatch audit: 98 records, whitelisted keys, zero sensitive markers
- [x] Backend + frontend redeployed after final code polish

## Phase 6 (M6) — README, Write-Up, Video — PARTIAL

- [x] `README.md`: overview, live URL, architecture, layout, setup, API summary, privacy notes, limitations
- [x] `docs/WRITEUP.md`: problem, architecture, AWS fit, zero-leak design, verification, honest caveats, AI coding tools used
- [x] `docs/VIDEO_SCRIPT.md`: under-3-minute script with visible AWS segments
- [x] `frontend/amplify.yml` for optional GitHub-connected hosting
- [ ] Record demo video (< 3 min, visibly show AWS) and upload public/unlisted
- [ ] Add video URL to `README.md` and `docs/WRITEUP.md` (or submission form)

## Design pass — DONE

- [x] "Unslop" visual pass committed (`1d2698a`): neutral ramps, single pine accent, quiet hairlines, no decorative shadows
- [x] Rebuilt `LandingPage` (hero with match-card preview, AWS stack, privacy guarantees, steps, CTA)
- [x] Reflowed workspace: room header + meta row, segmented persona control, next-step banner, compact match/host cards
- [x] Verified in browser (Playwright, dev server + live URL): year toggle 116→29, Lock & draw, persona switch, match card, bought toggle, light mode, dropout repair (2 flipped / 3 untouched / v2), archive (5 pairs blind); zero console errors
- [x] `npm run build` green, `pytest` 59 passed, deployed to Amplify (job 7 SUCCEED), pushed to `main`

## Phase 7 — Final Verification & Submission — PARTIAL

- [x] Re-run live smoke (`scripts/smoke.ps1`) after design pass — 94 demo checks, 0 failures; DynamoDB TTL/key audit PASS; CloudWatch zero-leak audit PASS
- [x] Fresh browser check of live URL + Try Demo Sandbox (landing renders new hero, demo seeds to `/demo/.../setup`, zero console errors)
- [x] Confirm repo public: https://github.com/Stormn13/secret-santa-sorted (visibility PUBLIC)
- [ ] Record + upload video; add link to README/write-up
- [ ] Submit repo URL, live AWS URL, video URL, write-up (well before midnight IST)
- [ ] Optional (ask before any destructive action): clear smoke-test `Smoke Exchange` rooms under `santa.host@example.com`

## Notes / Follow-ups

- Live URLs: app `https://main.d2n9m9y3pc6bsl.amplifyapp.com`, API `https://gi4n1rft4j.execute-api.ap-south-1.amazonaws.com`.
- Seeded test users: `santa.host@example.com`, `santa.friend1@example.com`, `santa.friend2@example.com` (passwords printed once during seeding; not in repo — rerun `scripts/seed-cognito-users.ps1` to reset).
- Legacy CloudWatch streams from earlier debug deploys remain until 7-day retention expires; current-run logs pass the zero-leak audit.
