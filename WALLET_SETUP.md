# Referral earnings wallet

The wallet is an earnings ledger backed by the original held Razorpay Route
transfers. Each captured referral payment creates one pending earning. The
employee submits a referral confirmation URL or screenshot link and a note.
The applicant confirms receipt or raises a dispute. Admins can review the
evidence and confirm or reject completion under **Referral completion**.

An earning is available only after completion is confirmed and the backend
verifies a matching processed transfer is still held. It checks the captured
payment, amount, currency, recipient, source, and refunds before releasing that
original transfer. It never creates a replacement transfer on retry.

## Wallet experience

- The wallet shows available earnings, earnings awaiting confirmation, bank transfers
  in progress, and money paid to the bank. Processing and released balances remain
  separate in the backend ledger and are combined in the main wallet summary.
- Earnings and Withdrawals tabs show dates, job references, earning amounts,
  completion decisions, and provider references.
- Withdrawal confirmation shows the server-calculated amount and destination.
  Employee payout setup records the account's last four digits automatically.
  Legacy accounts can still use admin-recorded last four digits. Otherwise, the
  destination identifies the verified linked account.
- Available earnings are reserved atomically before processing. Requests queue
  background work; a renewable worker lease prevents overlapping retries from
  releasing the same transfer twice. Interrupted work can be checked/retried
  after the lease expires. Batches contain at most 100 earnings.
- Open wallets refresh unresolved payment and settlement status every 20 seconds.
  Provider webhooks also trigger reconciliation. Bank settlement is confirmed
  only when Razorpay reports it settled.
- Admins can inspect transactions, completion disputes, refunds, and withdrawals,
  and reconcile an existing withdrawal. Decisions and reconciliation actions are
  recorded in the activity audit trail.

Existing completed referrals are preserved as confirmed under their previous
completion rules. New referrals require evidence and completion confirmation.
No live balances, earnings, or payouts are seeded.

## Razorpay configuration

Use test keys for provider sandbox validation; automated tests mock provider
operations. For production:

1. Activate Razorpay Payment Gateway and Route, including access to Route's
   composite linked-account onboarding API. Approve employment independently under
   **Admin > Verifications**. Employees then add bank details under
   **Referrals > Wallet > Add bank details**. After provider verification, approve
   the submitted bank account under the same admin verification card. Account IDs
   and bank suffixes are assigned automatically; admins do not type them.
2. Set matching live `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET` in the backend
   deployment environment. Credentials must remain server-side.
3. Configure a webhook at `https://<backend>/api/v1/referrals/webhook` with the
   exact `RAZORPAY_WEBHOOK_SECRET` from your backend environment. If that secret
   was previously missing, this implementation generated one in local
   `backend/.env`. Copy it into the Dashboard privately; do not commit it.
4. Subscribe to `payment.captured`, `order.paid`, `payment.refunded`,
   `transfer.processed`, `transfer.failed`, and `settlement.processed`. Keep the
   separate product payment webhook configured as well.
5. Disable `REFERRAL_SAMPLE_ACCOUNT_ENABLED` and
   `REFERRAL_SAMPLE_PAYMENTS_ENABLED` in production. Live keys and remote requests
   cannot use sample wallet routes even if a flag is accidentally enabled.
6. Restart the backend after changing environment settings. Set the production
   frontend API URL and allowed origins, use HTTPS, and keep `AUTH_DB_PATH` on
   durable storage shared by workers, with backups.
7. Validate a captured payment, approved completion, held transfer release,
   timeout retry, refund, and final bank settlement against your merchant account
   before accepting live referral payments.

8. Set `PAYOUT_DATA_ENCRYPTION_KEY` to a Fernet key in the backend environment.
   The local key was generated privately in `backend/.env`. Preserve this key
   across restarts and workers and keep it with protected backups. Changing it
   while an onboarding attempt is unresolved prevents recovery of that attempt.

## Employee payout setup

Employees who have submitted employment details can use **Wallet → Add bank
details**, including while their initial profile is awaiting review. The form
collects the account holder's full legal name, Indian mobile number, individual
PAN, bank account number and confirmation, IFSC, and explicit consent to payout
verification and Razorpay's terms. This flow supports individual Indian bank
accounts with INR settlements.

The backend creates the employee's Route linked account and settlement
destination through the v2 composite API. An immutable reference and idempotency
key, plus a database worker lease, protect against duplicate account creation.
The sensitive request is encrypted while a response is unresolved and removed
after successful account creation or rejection of the submitted details. Logs, audit records,
API responses, and validation errors exclude full bank numbers and PAN values.

The wallet shows the holder name, masked bank number, IFSC, verification status,
and admin decision. Bank verification is asynchronous; pending wallets check
status every 30 seconds and also have **Check bank status**. A timeout reuses
the exact saved request. A recognized rejection of customer details permits corrected
details; **needs attention** retains the original attempt for recovery.

### Recovering a blocked or failed bank setup

**Administrator action required** means the saved encrypted setup can be retried.
A credential rejection (401) asks the administrator to check the backend's parent
merchant key/secret pair and payment mode. An access rejection (403, or a 400
response with `Access Denied`) asks them to
confirm Route and composite linked-account onboarding access with their Razorpay
Integration Manager. An unavailable API (404), or a request for fields from a
different onboarding flow, also requires merchant integration review. After the
configuration is resolved and the backend restarted if its environment changed,
the employee or administrator can select **Retry saved setup**. This reuses the
same request body and idempotency key. Replacement credentials in the same mode
are permitted only after a confirmed configuration rejection, never after an
unresolved timeout.

**Payout setup was not accepted** means Razorpay identified a rejection of the
submitted customer details (400/422 with recognized validation evidence). The employee must use **Referrals > Wallet > Correct bank details** to
submit again. The app identifies the rejected field when Razorpay supplies a
recognized field identifier; raw provider descriptions are never displayed or
stored because they can contain bank/PAN values. If the details are correct, the
administrator should review the merchant's onboarding requirements with Razorpay.
Older failed attempts also need resubmission because their saved payloads were
already removed. There is no provider status to refresh for those attempts.

HTTP 400 alone does not establish that bank details are wrong. Unknown 400/422
responses retain the encrypted request under **needs attention** until the
administrator has reviewed the provider requirements. Missing-field identifiers
can be supplied in `metadata.missing_fields`, and bracket/dot variants of bank
field paths are normalized. Provider descriptions are classified into fixed
categories without storing or exposing the original text or sensitive values.

If the account API returns `400 BAD_REQUEST_ERROR`, `reason: NA`, and
`description: Access Denied` while the same live credentials succeed against the
Orders API, contact Razorpay Support or the Integration Manager to confirm and
enable Route linked-account creation for that parent merchant in Live Mode.
Checkout access alone does not demonstrate linked-account API access. Do not
change PAN, bank numbers, or business type to work around an access denial.
After Razorpay grants access, retry the saved setup; older failed attempts whose
payloads were removed require one resubmission.

An existing-account or request conflict (409) keeps the original setup for
administrator reconciliation with Razorpay. Do not start a replacement attempt
or approve an unverified bank account to bypass the conflict.

Under **Admin > Verifications**, each employee has separate employment and bank
approval sections. Employment approval requires identity/employment evidence and
never waits for bank verification. Submitting bank details preserves approved
employment. The bank section shows masked account details, provider status and a
separate review note. **Approve bank account** requires approved employment and a
fresh successful provider verification; the backend assigns the account ID
without manual entry. Pending bank reviews remain in the admin Pending filter
after employment approval. New checkout and withdrawals enforce bank readiness;
posting jobs only requires employment approval. Test accounts cannot be approved
under live keys. Admins can decline and later reapprove a bank account after
resolving their review concerns. This never changes the bank destination.

Existing linked destinations cannot be replaced through this form. Destination
changes require administrator review; a changed provider settlement account is
blocked even on subsequent refreshes. If Razorpay needs further verification,
the administrator must resolve it in the merchant Dashboard. Creation of a real
account is triggered only by an employee's submission, never by development checks.

Provider reference: [Composite linked-account onboarding](https://razorpay.com/docs/api/payments/route/create-linked-account-composite/).

Provider fees and settlement timing come from the merchant's Razorpay settings.
The current referral policy transfers the full connection fee and records zero
platform deduction. The UI does not promise instant bank credit.

Provider references:
- [Route APIs](https://razorpay.com/docs/api/payments/route/)
- [Linked account lookup (v2)](https://razorpay.com/docs/api/payments/route/fetch-with-id)
- [Settlement hold release](https://razorpay.com/docs/api/payments/route/modify-settlement-hold/)

## Separate sample wallet

On localhost with test keys and both sample flags enabled, sample checkout creates
a pending entry in separate `referral_sample_wallet_*` tables. Submit evidence and
confirm it as the applicant to make that sample earning available. Select
**Sample wallet**, simulate a withdrawal, then simulate failure/retry, release,
and bank settlement. These operations never call Razorpay, contribute to real
revenue, or create real wallet credits or bank payouts.

## Checks

From the project root:

```powershell
python -m unittest backend.tests.test_payout_onboarding backend.tests.test_wallet_completion backend.tests.test_referral_sample_payments backend.tests.test_admin backend.tests.test_referrals backend.tests.test_payments
npm run build
```

The automated provider operations are mocked. The browser scenario in
`.visual-check/check_sample_referral_checkout.py` exercises the complete sample
workflow against an isolated database, using the production preview on port 5181.
`.visual-check/check_payout_onboarding.py` exercises the new employee form,
masked admin review, verification gate, and automatic linking with mocked
provider operations on desktop and mobile.
