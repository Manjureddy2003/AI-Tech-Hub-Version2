# Production deployment

- Frontend: https://aitechhub.in
- Admin portal: https://aitechhub.in/admin
- Backend: https://ai-tech-hub-api-production.up.railway.app
- Backend health: https://ai-tech-hub-api-production.up.railway.app/api/v1/health

The existing Railway project is `ai-tech-hub-backend`, service `ai-tech-hub-api`,
environment `production`. The existing Vercel project is `ai-tech-hub`.

Railway keeps the account/payment database at `/data/auth.db` on its existing
volume. The Docker startup command takes a consistent SQLite snapshot in
`/data/backups` before schema migrations. It then provisions the initial owner
admin only when no administrator exists. It preserves existing administrators
and never promotes or overwrites an existing customer account. The initial
owner credentials match the admin account already configured locally.

`ADMIN_BOOTSTRAP_EMAIL`, `ADMIN_BOOTSTRAP_NAME`, and
`ADMIN_BOOTSTRAP_PASSWORD_HASH` are private Railway deployment settings used by
that initial setup. The password hash is transferred privately; plaintext admin
passwords are not embedded in code or deployment bundles.

The redeployment preserves the existing production JWT signing key, database
path, frontend URL, and allowed production origins. The new live Razorpay keys,
webhook signing secret, and payout encryption key are configured server-side.
Sample account and payment flags are disabled. Preserve
`PAYOUT_DATA_ENCRYPTION_KEY` across deployments and protected backups.

For Razorpay event delivery, configure merchant Dashboard webhooks with the
same secret stored as Railway's `RAZORPAY_WEBHOOK_SECRET`:

- Referral/wallet webhook:
  `https://ai-tech-hub-api-production.up.railway.app/api/v1/referrals/webhook`
- Product payment webhook:
  `https://ai-tech-hub-api-production.up.railway.app/api/v1/payments/webhook`

Use the event subscriptions described in [WALLET_SETUP.md](WALLET_SETUP.md).
Route/composite onboarding access must be enabled for the merchant before an
employee can create a real payout account. No real account or payment is created
by deployment verification.

Deployments upload audited source bundles that exclude local environments,
databases, caches, and browser test artifacts. Vercel's production
`VITE_API_BASE_URL` targets the Railway backend. The Vercel frontend is built
with production settings, then promoted to the existing domain after the
backend's health and API checks pass.

Current Railway CLI reports config-as-code files such as `railway.json` remain
supported until 2026-12-01. Migrate the project to Railway Infrastructure as Code
before that cutoff using `railway config migrate`, preserving the service,
volume, domains, and variables. See
[Railway's migration guide](https://docs.railway.com/infrastructure-as-code#migrating-from-config-as-code).
