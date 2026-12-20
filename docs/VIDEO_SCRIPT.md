# Demo Video Script — under 3 minutes (target ~2:40)

Goal: show the working live AWS app and **visibly show AWS in action**. Record in one take if possible; a screen recorder (OBS / Xbox Game Bar / Loom) is fine. Keep the browser zoom readable; pre-open the tabs you need.

**Pre-recording checklist**
1. Open the live app: https://main.d2n9m9y3pc6bsl.amplifyapp.com
2. Pre-open AWS Console tabs (region **ap-south-1 / Mumbai**):
   - DynamoDB → Tables → `secret-santa-main` → Explore items
   - Lambda → `secret-santa-api` → Configuration (runtime/arch/concurrency)
   - CloudWatch → Log groups → `/aws/lambda/secret-santa-api`
   - Cognito → User pools → `secret-santa-users`
   - API Gateway → `secret-santa-api` → Routes / CORS
3. Optional terminal window with `aws` ready for a quick CLI proof.
4. Close notifications; make sure no temporary passwords are visible on screen.

---

## 0:00–0:20 — Hook + live URL (20s)

- Show the browser address bar: **`https://main.d2n9m9y3pc6bsl.amplifyapp.com`**.
- Landing page headline: “Secret Santa, Sorted. Zero leaks. Even from the host.”
- Say: “Secret Santa is a trust problem — the organizer normally sees every pairing. This is a zero-leak exchange on AWS where nobody, not even the host, can see who drew whom.”

## 0:20–0:50 — Demo sandbox: rules + live math (30s)

- Click **Try Demo Sandbox** → show the **SANDBOX DEMO — Not for real Secret Santa runs** banner and persona switcher (6 friends across 6 Indian cities).
- Point at the math panel: **VALID DRAW POSSIBLE**, `116 valid draws`, `Exact count (Ryser)`, forced/dead counts = 0.
- Tick **Exclude 2024 pairs** → count drops **116 → 29**, rule damage shows `−87 draws`, candidate rules re-rank (e.g., Aarav → Ananya `−13`).
- Untick it → back to 116.
- Toggle **No mutual swaps** on/off briefly → point out the count mode switches to **Exact count (2-cycle constrained)** for 6 members.
- Say: “The engine counts valid bijections in the Lambda, reports blind Hall bottlenecks when rules are impossible, and never reveals which pair is forced.”

## 0:50–1:35 — Draw, private match card, privacy (45s)

- Click the prominent **Lock & Draw** button in the “Next step” banner (or in Host Control & Audit) — it executes immediately.
- Show **DRAW LOCKED**, drawVersion 1, and the first blind audit row: `Draw v1 · active 6 · bought 0 · edges flipped 0 · unaffected 6`.
- Click the **Meera · Mumbai** persona button (persona buttons sit under the room header) → open **My Match**:
  - Show the route arrow `Mumbai → Rohan`, budget cap, Rohan’s wishlist (`Rajasthani block-print notebook`).
  - Say: “Meera only sees her own receiver. The host sees their own match card too — never a pairing table.”
- Click the **I bought my gift** toggle → header updates to 1 gift bought.
- Switch to **Host — Aarav · Delhi** → **Setup & Math** briefly to show rules locked; or point at host view showing no pair data.

## 1:35–2:15 — Locked-edge refusal → repair → archive → audit (40s)

- Click the **Host · Aarav (Delhi)** persona button → open **Host Control & Audit** → select **Rohan · Jaipur** → click **Mark Dropped Out → Repair** (executes immediately).
- Because Meera already bought her gift and she is Rohan’s giver, show the red banner: **“Manual host reset required — A safe repair is blocked by locked (gift-bought) assignments. Nothing was changed.”**
- Say: “The engine refuses to corrupt a bought gift — the conditional DynamoDB transaction protects locked edges.”
- Click **Meera · Mumbai** → **My Match** → toggle **I bought my gift** off.
- Click **Host · Aarav (Delhi)** → **Host Control & Audit** → drop Rohan again.
- Show success: **“Repaired: 2 edges flipped, 3 member assignments untouched. Draw version 2.”** Roster drops to 5 members, Rohan disappears from the persona switcher.
- Click **Archive Run** (2026) → success `Archived 5 pairs into the 2026 blind history` and chip `2026 · 5 pairs`.
- Point at the **Blind Audit Feed**: `Archive Run`, `Dropout Repair` (edges flipped 2, unaffected 3, dropped 1), `Lock & Draw` — no names or pairs anywhere.

## 2:15–2:45 — Visible AWS in action (30s)

- **DynamoDB** tab → `secret-santa-main` → show items from the demo partition: `DEMO#<sessionId>` rows (`META`, `MEMBER#...`, `ASSIGN#...`, `AUDIT#...`), `DEMO_SERIES#...` history rows, and the **ttl** attribute on demo items. Mention single-table design + conditional `TransactWriteItems`.
- **Lambda** tab → `secret-santa-api` → Configuration: **Python 3.13 · arm64 · 256 MB · 15 s**, **Reserved concurrency: unreserved** (10-account limit).
- **CloudWatch** tab → `/aws/lambda/secret-santa-api` → show structured JSON request logs with route/status/latency/scopeId only — no pairs or wishlists.
- **API Gateway** tab → `secret-santa-api` → show `/v1/{proxy+}` with Cognito JWT authorizer and `/demo/{proxy+}` open; CORS locked to the Amplify origin.
- **Cognito** tab → `secret-santa-users` → show the pool and seeded test users.
- (Optional 5 seconds) Browser back to landing → **Sign In** with the seeded test account (passwords are not shown on screen) → My Rooms loads via GSI1 → mention real mode uses the same engine with Cognito JWTs.

## 2:45–2:55 — Wrap-up (10s)

- Say: “Zero organizer god-mode, exact pre-draw math, private match-only wishlists, blind multi-year history, and minimal-disruption dropout repair that protects bought gifts. Honest caveat: a 1-edge splice can still let an individual infer — we disclose that. Built with Command Code on AWS ap-south-1.”
- Show the live URL once more.

---

## If something fails live

- If the demo session expired (>2h), go back to Landing and click **Try Demo Sandbox** again.
- If a network hiccup occurs on the API, click **Refresh** in the workspace header; the state is in DynamoDB.
- Do not show terminal secrets; seeded test passwords should stay off-screen.
