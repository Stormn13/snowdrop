# Demo Video Script — under 3 minutes (target 2:35–2:50, hard cap 3:00)

Goal: show the working live AWS app and **visibly show AWS in action**. Record in one take if possible; a screen recorder (OBS / Xbox Game Bar / Loom) is fine. Keep the browser zoom readable; pre-open the tabs you need.

**Pre-recording checklist**
1. Open the live app: https://main.d2n9m9y3pc6bsl.amplifyapp.com
2. Pre-open AWS Console tabs (region **ap-south-1 / Mumbai**):
   - DynamoDB → Tables → `secret-santa-main` → Explore items
   - Lambda → `secret-santa-api` → Configuration (runtime/arch/concurrency)
   - CloudWatch → Log groups → `/aws/lambda/secret-santa-api`
   - Cognito → User pools → `secret-santa-users`
   - API Gateway → `secret-santa-api` → Routes / CORS
3. **Filter AWS views to the demo session you are recording**: in DynamoDB use the partition filter `DEMO#<sessionId>` (or `DEMO_SERIES#<sessionId>`); in CloudWatch filter log events by `scopeId` = that session id. Do **not** show real-mode items, seeded test emails, or any addresses/notes on camera.
4. Optional terminal window with `aws` ready for a quick CLI proof.
5. Close notifications; make sure no temporary passwords are visible on screen.

---

## 0:00–0:15 — Hook + live URL (15s)

- Show the browser address bar: **`https://main.d2n9m9y3pc6bsl.amplifyapp.com`**.
- Landing page headline: “Zero leaks. Even from the host.”
- Say: “Secret Santa is a trust problem — the organizer normally sees every pairing. This is a zero-leak exchange on AWS where nobody, not even the host, can see who drew whom.”

## 0:15–0:45 — Demo sandbox: rules + live math (30s)

- Click **Try demo sandbox** → show the **Sandbox demo — not for real Secret Santa runs** banner and persona switcher (6 friends across 6 Indian cities).
- Point at the math panel: **Valid draw possible**, `116 valid draws`, `Exact count`, forced/dead counts = 0.
- Tick **Exclude 2024 pairs** → count drops **116 → 29**, rule damage shows `−87 draws`, candidate rules re-rank.
- Untick it → back to 116.
- Toggle **No mutual swaps** on/off briefly → point out the count mode switches to **Exact count (2-cycle constrained)** for 6 members.
- Say: “The engine counts valid draws in the Lambda, reports blind bottlenecks when rules are impossible, and never reveals which pair is forced.”

## 0:45–1:25 — Draw, private match card, privacy (40s)

- Click the prominent **Lock & draw** button in the “Next step” banner — it executes immediately.
- Show **Draw locked**, drawVersion 1, and the first blind audit row: `Draw v1 · active 6 · bought 0 · edges flipped 0 · unaffected 6`.
- Click the **Meera · Mumbai** persona button → open **My match**:
  - Show the route arrow `Mumbai → Rohan`, budget cap, Rohan’s wishlist.
  - Say: “Meera only sees her own receiver. The host sees their own match card too — never a pairing table.”
- Click the **I bought my gift** toggle → header updates to 1 gift bought.

## 1:25–2:05 — Locked-edge refusal → repair → archive → audit (40s)

- Click the **Host · Aarav (Delhi)** persona button → open **Host controls** → select Rohan’s giver-side blocker (Meera’s receiver) → click **Mark dropped out → repair**.
- Because Meera already bought her gift and she is Rohan’s giver, show the red banner: **“Nothing was changed. A safe repair is blocked by assignments already marked ‘I bought my gift’ …”**
- Say: “The engine refuses to corrupt a bought gift — the conditional DynamoDB transaction protects locked edges.”
- Click **Meera · Mumbai** → **My match** → toggle **I bought my gift** off.
- Click **Host · Aarav (Delhi)** → **Host controls** → drop Rohan again.
- Show success: **“Repaired: 2 edges flipped, 3 member assignments untouched. Draw version 2.”** Roster drops to 5 members.
- Click **Archive run** (2026) → success `Archived 5 pairs into the 2026 blind history` and chip `2026 · 5 pairs`.
- Point at the **Blind audit**: `Archive run`, `Dropout repair` (edges flipped 2, unaffected 3, dropped 1), `Lock & draw` — no names or pairs anywhere.

## 2:05–2:40 — Visible AWS in action (35s)

- **DynamoDB** tab → `secret-santa-main` → filter to `DEMO#<sessionId>`: show `META`, `MEMBER#...`, `ASSIGN#...`, `AUDIT#...` rows and the **ttl** attribute; mention single-table design + conditional `TransactWriteItems`. Keep the filter on so only demo rows are visible.
- **Lambda** tab → `secret-santa-api` → Configuration: **Python 3.13 · arm64 · 256 MB · 15 s**, **Reserved concurrency: unreserved**.
- **CloudWatch** tab → `/aws/lambda/secret-santa-api` → filter by `scopeId` = session id; show structured JSON request logs with route/status/latency/scopeId only — no pairs or wishlists.
- **API Gateway** tab → `secret-santa-api` → show `/v1/{proxy+}` with Cognito JWT authorizer and `/demo/{proxy+}` open; CORS locked to the Amplify origin.
- **Cognito** tab → `secret-santa-users` → show the pool (no emails/passwords on screen).

## 2:40–2:50 — Wrap-up (10s)

- Say: “Zero organizer god-mode, exact pre-draw math, private match-only wishlists, blind multi-year history, and minimal-disruption dropout repair that protects bought gifts. Honest caveat: a 1-edge splice can still let an individual infer — we disclose that. Built with Command Code on AWS ap-south-1.”
- Show the live URL once more.

---

## If something fails live

- If the demo session expired (>2h), go back to Landing and click **Try demo sandbox** again.
- If a network hiccup occurs on the API, click **Refresh** in the workspace header; the state is in DynamoDB.
- Do not show terminal secrets; seeded test passwords should stay off-screen.
