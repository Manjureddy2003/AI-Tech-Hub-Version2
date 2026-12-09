# Admin workspace

Open `/admin` on the frontend, for example `http://localhost:5173/admin`.
The `/#admin` URL is also supported on static hosts without route rewrites.
An Administrator sign in link is available in the main website's Settings.

## Create the administrator login

From the project root, run:

```powershell
python -m backend.scripts.create_admin --email owner@yourcompany.com --name "Platform Admin"
```

Enter and confirm a password of 12–128 characters when prompted. Input is hidden.
Use a dedicated administrator email. This command saves a password hash in the
backend's configured `AUTH_DB_PATH` database. Run it against the same database as
the backend, using its environment configuration. No default admin or shared
password is installed, and no credentials belong in frontend environment variables.

If the email already belongs to a user, this command converts that account to an
administrator and invalidates its previous sessions. If it already belongs to an
administrator, the command resets the password and invalidates previous sessions.
There is no public admin signup, Google login, or email password reset; run this
command again from the server console to reset the admin password.

Restart the backend after updating the code. Database columns and tables are
added automatically while preserving existing users, profiles, orders, and wallet
records. `REFERRAL_ADMIN_EMAILS` is retained in configuration for compatibility
but no longer grants any privileges. Provision each administrator explicitly.

## Available controls

- Overview: user counts, pending profiles, blocked accounts, active listings,
  captured product payments, and paid referral connections.
- Users: search, account history, referral profile, recent listings and requests,
  product orders, wallet balances, withdrawals, and recorded activity.
- Verifications: inspect submitted evidence and approve or reject with a note.
  Employee approval requires the existing verified Razorpay Route account check.
- Account blocking: immediately deny authenticated account access, revoke current
  sessions, hide the employee's listings, and deny new connections or contact
  retrieval involving the blocked account. Unblocking permits a fresh login.
- Listings: inspect job descriptions and pause or reactivate listings.
- Referral requests, product payments, and withdrawals: view recorded status and
  amounts. Provider payment/settlement processing uses the existing services.
- Activity and audit: sign-ins, authenticated API operations, review decisions,
  listing changes, and block/unblock reasons. Operation metadata is recorded;
  passwords, authentication tokens, request bodies, and chat text are excluded.

Activity logging begins with this feature. Existing business records remain
visible, but historical actions are not reconstructed. Lists are searchable and
paginated; user history shows up to 50 recent records per section.

Admin sessions expire after at most 60 minutes and are stored separately in browser
session storage. Normal user tokens cannot access any admin route, and admin
tokens cannot access regular user APIs. Signing out invalidates all sessions for
that administrator. Failed admin login attempts are limited to five per email
within 15 minutes. Administrator accounts cannot be blocked in the user dashboard.

Use the application's configured HTTPS frontend/backend and durable database
storage in production. The existing `JWT_SECRET_KEY` signs both session types.

## Validation

For local employee approval testing, set `REFERRAL_SAMPLE_ACCOUNT_ENABLED=true`
in `backend/.env` and restart the backend. With Razorpay test keys and a localhost
connection, the verification form offers `acc_Example123456` through **Use sample
account**. Review decisions using this account are marked as samples in the audit
trail. It does not exist in Razorpay, and real Razorpay order creation is always
blocked for this account, including after sample mode is switched off.

Sample approvals retain a review form so an admin can replace the sample ID with
a verified real payout account later. All other account IDs still go through the
normal Razorpay verification. The example environment keeps sample mode disabled
by default. Remote requests and live Razorpay keys cannot approve this sample.

To also test referral checkout, set `REFERRAL_SAMPLE_PAYMENTS_ENABLED=true` and
restart the backend. Listings using this sample account show **Complete sample
payment & unlock contact** on localhost. The approved applicant must consent to
contact sharing. The backend records `payment_status=sample` and `payout_mode=sample`
without creating a Razorpay order, payment, real wallet credit, or real withdrawal. Sample
requests are excluded from revenue totals and can never fund bank payouts.
Only the two approved participants can retrieve sample contact details, while
local sample mode and test keys remain enabled. Standard paid referrals continue
to require provider capture verification. Existing provider orders cannot be
replaced by a sample checkout.

The separate sample earnings and withdrawal lifecycle is described in
[WALLET_SETUP.md](WALLET_SETUP.md). Admins review submitted proof and disputes in
**Referral completion**, and can check or retry an existing withdrawal from the
Withdrawals view.

```powershell
python -m unittest backend.tests.test_admin backend.tests.test_referrals backend.tests.test_payments
npm run build
```

Automated payment and Route calls use mocks. No real payment or payout is triggered
by the admin tests.
