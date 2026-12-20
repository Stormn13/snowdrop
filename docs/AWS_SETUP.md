# AWS Access & Manual Setup Checklist

Status checked at Phase 0 (Dec 20, 2026, 15:05 IST):
- Local: Node v22.20.0 ✓, Python 3.14.0 ✓ (tests run locally; Lambda targets `python3.13` with 3.12-compatible syntax), git ✓, git user `Stormn13`.
- **Missing and required before first deploy: `aws` CLI v2 and `cdk` (AWS CDK v2).**
- Workspace is not a git repository yet (`d:\work\secrect santa`). Only `Agent.md` and `.commandcode/` exist.

> **Never paste access keys, passwords, or secrets into chat.** Use browser-based auth (`aws login`) or a locally configured profile so the agent only invokes CLI commands your machine is already authenticated for.

---

## 1. Local Tools to Install / Verify

| Tool | Required | Current | Install (Windows) | Verify |
| :--- | :--- | :--- | :--- | :--- |
| AWS CLI v2 | **Missing** | — | `winget install --id Amazon.AWSCLI -e` (or AWS MSI installer) | `aws --version` (expect `aws-cli/2.x`) |
| AWS CDK v2 | **Missing** | — | `npm install -g aws-cdk` (or use `npx cdk` if global install is blocked) | `cdk --version` (expect `2.x`) |
| Node.js ≥ 20 | ✓ | v22.20.0 | — | `node --version` |
| Python ≥ 3.12 | ✓ | 3.14.0 | — | `python --version` |
| Git | ✓ | installed | — | `git --version` |
| Docker | Not needed | — | — | Backend has zero third-party deps; CDK deploys `backend/src` directly |
| pytest (dev) | Required for M1 | not yet | `python -m pip install --user pytest` (or venv) | `python -m pytest --version` |

After installing, restart the terminal so `aws` and `cdk` are on `PATH`.

---

## 2. AWS Authentication (Preferred: No Long-Lived Access Keys)

**Preferred:** `aws login` (AWS CLI v2 browser-based sign-in; caches short-term credentials locally), or `aws configure sso` if your account uses IAM Identity Center. Both avoid putting long-lived IAM access keys anywhere.

Acceptable fallback (only if `aws login`/SSO is unavailable): `aws configure` with a dedicated IAM user/profile whose keys stay on your machine; do not share them in chat or commit them.

Commands (run by you, or by the agent after you confirm the profile):
```powershell
aws login                     # or: aws configure sso
aws configure get region      # must be ap-south-1
aws sts get-caller-identity   # confirm Account + ARN
```
If using a named profile, tell the agent the profile name so every command uses `--profile <name>`; set `AWS_PROFILE` / `AWS_REGION=ap-south-1` in the shell or pass explicitly.

### Minimum AWS permissions needed

If using CDK with default bootstrap (recommended for the time window):

- **Bootstrap (`cdk bootstrap aws://<ACCOUNT_ID>/ap-south-1`)** creates the `CDKToolkit` stack:
  - CloudFormation stack + roles (the default bootstrap uses an execution policy of `AdministratorAccess` for deployment roles)
  - S3 bucket (assets), ECR repository (images), SSM parameter (`/cdk-bootstrap/...`)
  - IAM role/policies for deployment and file publishing
- **Deploy (`cdk deploy SecretSantaStack`)** needs permissions to create/update/delete only resources in the `secret-santa-*` stack/prefix:
  - `CloudFormation` (stack create/update/describe/events)
  - `IAM` (create/update Lambda execution role, inline policies, PassRole)
  - `Lambda` (function, permissions, log config)
  - `apigateway` (HTTP API v2, authorizer, integrations, routes, stage, CORS)
  - `DynamoDB` (table + GSI + TTL; no deletion in normal flow)
  - `Cognito IDP` (user pool, app client, domains if any; admin confirm test users)
  - `logs` (log group + retention; PutLogEvents from Lambda runtime role)
  - `amplify` (app, branch, custom rules, deployment + upload)
  - `S3`/`ECR`/`SSM` only as used by CDK bootstrap assets

If you prefer least privilege instead of default bootstrap `AdministratorAccess`, that requires a pre-created bootstrap role/permission set; say so at Phase 0 approval — it adds setup risk/time and is not recommended for the remaining window.

Services touched by the app (all `ap-south-1`): **Amplify Hosting, Cognito, API Gateway (HTTP API), Lambda (arm64), DynamoDB (on-demand + TTL), CloudWatch Logs**. No EC2, RDS, VPC, NAT, Route 53, SES, SNS, or SQS.

**Free Tier / cost notes:** DynamoDB on-demand + TTL within free tier for tiny data; Lambda + HTTP API + Cognito Essentials free tiers; Amplify small static hosting; CDK bootstrap S3/ECR minimal. No reserved or provisioned concurrency configured; no provisioned DynamoDB capacity. Table has `RETAIN` removal policy; deleting data is a manual/destructive action requiring explicit approval.

---

## 3. One-Time Browser / Console Steps (Only You Can Do These)

1. **Create a fresh PUBLIC GitHub repository** (suggested name: `secret-santa-sorted`), empty (no README/license needed).
   - All commits must be dated **Dec 17–20, 2026** — commits made today (Dec 20) satisfy this.
   - Share the repo URL at Phase 0 approval (or push yourself after the agent sets the remote).
   - You control GitHub authentication/push access; the agent will not handle GitHub tokens.
2. **Confirm AWS account readiness:** account/credits for this hackathon are active; region is **`ap-south-1` (Mumbai)**; Free Tier/credits state is known.
3. **Confirm regional Lambda concurrency:** standard new-account regional concurrency is **10**. We do **not** configure reserved or provisioned concurrency (those would be rejected). Confirm you have not set reserved concurrency elsewhere that would block our function.
4. **Cognito test accounts:** approve running `scripts/seed-cognito-users.ps1` after the backend deploy. It creates **2–3 real test accounts** via the Cognito Admin API (`AdminCreateUser` + `AdminSetUserPassword`, auto-confirmed) and **prints temporary passwords to the console once**. They are never written to the repo or logs. (Regular real users sign up through the UI and verify via email code.)
5. **Amplify Hosting:** our chosen path is **manual zip deployment by script** (CDK creates the app/branch and the SPA `200` rewrite rule; `scripts/deploy-frontend.ps1` uploads builds via AWS CLI). This avoids GitHub OAuth/source-connection setup. You only need to approve this path; no console OAuth step is needed. If you prefer GitHub-connected Amplify instead, you would need to connect the repo in the Amplify console via OAuth and set `appRoot`/`amplify.yml` — say so at approval; it is not the primary plan.
6. **Video platform:** you will need a YouTube/other account to upload the **under-3-minute** public/unlisted demo video (M6).
7. **Hackathon submission:** you submit the final form (repo URL, live AWS URL, video URL, write-up) — the agent prepares all links/content.

---

## 4. Commands the Agent Will Run After Approval (Creates/Updates Only `secret-santa-*`)

```powershell
# 0. Confirm identity and region
aws sts get-caller-identity
aws configure get region

# 1. CDK bootstrap (one-time, creates CDKToolkit stack in ap-south-1)
cd infra
cdk bootstrap aws://<ACCOUNT_ID>/ap-south-1

# 2. Deploy backend + Amplify app/branch + SPA rule; outputs API URL, pool/client IDs, Amplify domain
cdk deploy SecretSantaStack --require-approval never

# 3. Create/confirm real Cognito test users (passwords printed once)
..\scripts\seed-cognito-users.ps1

# 4. Build frontend with outputs and deploy zip to Amplify
..\scripts\deploy-frontend.ps1

# 5. Verify live deployment and zero-leak behavior
..\scripts\smoke.ps1
```

Notes:
- All infrastructure resources are named with the `secret-santa-*` prefix (stack `SecretSantaStack`, table `secret-santa-main`, Lambda `secret-santa-api`, Amplify app `secret-santa-sorted`).
- `cdk deploy` may update the `CDKToolkit` stack only if CDK requires it; no other stacks/resources are touched.
- We will deploy the backend **early (M3, ~18:05–19:00 IST)** specifically to surface any IAM/CloudFormation ordering issues while there is still time.

---

## 5. Agent Safety Guardrails (Confirmed)

- **NEVER** commit `.env`, AWS credentials, Cognito passwords, tokens, or hardcoded secrets to Git. `.gitignore` is created before any code.
- **NEVER** modify or delete AWS resources outside the `secret-santa-*` stack/table/app prefix.
- **ASK** before any destructive cloud command: `cdk destroy`, deleting the DynamoDB table/items, clearing real exchange data, deleting Cognito users, or removing the Amplify app.
- Never fake test output or claim a deploy/URL works without an HTTP smoke check or CLI output verification.
- No reserved/provisioned Lambda concurrency; no VPC; no services beyond the list above.
- CloudWatch logs are written only through the whitelisted structured logger; no request bodies, subs, names, wishlists, shipping notes, or assignments are logged.

---

## 6. What I Need From You Before Phase 1

1. **Approval** of `docs/DESIGN.md` decisions:
   - IaC: **AWS CDK v2 (TypeScript)**, single stack `SecretSantaStack`, default bootstrap.
   - Lambda: single router, `python3.13`, `arm64`, 256 MB, 15 s timeout, no reserved/provisioned concurrency, no bundling/Docker.
   - Amplify: CDK-created app/branch + **manual zip deploy script** + SPA 200 rewrite rule.
   - Auth client: direct Cognito IDP API (`USER_PASSWORD_AUTH` + `REFRESH_TOKEN_AUTH`), no Amplify JS.
   - Data model: single DynamoDB table (`PK`/`SK`, GSI1 for "my rooms", TTL for demo).
   - Limits: max 40 members; exact counting n ≤ 14; exact 2-cycle counting n ≤ 10; 2-cycle solver bounded search with honest `SEARCH_LIMIT_REACHED`.
   - Rules: editable only pre-draw; host cannot drop/leave themselves; host participates blindly; wishlists editable pre/post-draw.
   - Schedule in `docs/PLAN.md` (code freeze 22:30 IST, submission 23:30 IST) and cut list.
2. **AWS readiness**: `aws login`/profile ready, region `ap-south-1`, account confirmed, default bootstrap permissions approved (or specify least-privilege preference), and permission to run create/update commands within `secret-santa-*`.
3. **GitHub repo URL** for the fresh public repo (or confirm you will create it and push once the agent initializes git/remote).
4. **Confirm Cognito test-account script** is approved and confirm the Amplify manual-deploy path (vs GitHub-connected).
5. **Any AWS profile name** to use if not the default.
