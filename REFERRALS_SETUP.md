# Referrals: jobs, role switching, and earnings wallet

For the current proof, completion confirmation, wallet, and live provider setup,
see [WALLET_SETUP.md](WALLET_SETUP.md). Earnings now require applicant confirmation
or admin completion review before they become withdrawable.

The separate #referrals tab has two modes: Looking for a referral and Giving
referrals. A person can switch between both using one account. Job posts include
job name, company, job ID, location, experience eligibility, JD, and the original
job link. Existing top-level tools and the Payments catalogue are unchanged.

## Configuration

1. Create a dedicated administrator account using the server console command in
   [ADMIN_SETUP.md](ADMIN_SETUP.md), then sign in at `/admin`. The separate admin
   session is required for reviews. REFERRAL_ADMIN_EMAILS no longer grants rights.
   Admins cannot approve their own profiles.
2. Configure RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET, and RAZORPAY_WEBHOOK_SECRET.
   Enable Razorpay Route and onboard employee linked accounts with verified bank
   details through Razorpay. The application's wallet is an earnings ledger
   backed by held provider transfers, not a separate bank or stored-value account.
3. Admins review identity, contact ownership, and experience for applicants. To
   give referrals, employment and payout account ownership also need review.
   Enter the verified acc_... linked account when approving employee access.
   The server confirms that this account exists under the merchant.
4. Configure https://<backend>/api/v1/referrals/webhook with the configured
   webhook secret and events payment.captured, order.paid, and payment.refunded.
   Preserve the existing product payment webhook. Adjust the API prefix if needed.

## Approval and role switching

Every approved employee also has applicant access. An approved applicant can
submit employment verification through Giving mode without losing existing
applicant approval or contact access. Rejecting employment verification preserves
applicant approval. Identity/experience/contact details stay locked after approval.
Optional phone numbers are normalised and stay private alongside contact emails.
Job listings expose neither phone/email nor verification evidence.

## Payment and contact

The server prices each specific job connection from approved applicant experience:
Rs 25 for a fresher and Rs 50 for an experienced applicant. Both participants must
be approved. Own referrals and duplicate paid requests are rejected. Unpaid retries
reuse the original order. Razorpay signature, capture status, ownership, amount,
and currency are checked on the server before revealing contact information.
Only the request's two participants can retrieve the other party's email, optional
phone number, and professional profile. Authorised payments do not unlock contact.
The Check payment action recovers capture if the browser callback was missed.

## Earnings and automatic withdrawal

New orders set the full employee transfer on_hold=true with no automatic expiry.
A captured payment creates exactly one pending wallet earning. The employee must
submit a referral confirmation link and note. Applicant confirmation or admin
completion review is required before it becomes eligible for withdrawal.
The server also confirms a matching processed transfer remains
held before displaying an available balance. Use Refresh wallet
while the provider is still processing a transfer.

Withdraw available balance reserves the eligible earnings atomically, then releases
their ORIGINAL held transfers with the Route API. There is no admin withdrawal
approval and no newly created payout that could duplicate an existing transfer.
The recipient is the approved account stored with the earning; a browser cannot
change recipient or amount. Capture/refund and transfer details are rechecked
before each release. The user confirms withdrawal to their verified account.

A released transfer is shown as bank settlement pending. Release does not imply
instant bank credit: settlement follows the linked account's Razorpay schedule.
A provider timeout leaves funds reserved and the withdrawal processing. Check/retry
reconciles and releases the SAME transfers; it does not create replacement payouts.
If some transfers need attention, other available earnings stay in the wallet.
For batches, at most 100 earnings are reserved per withdrawal.

Gateway fees, taxes, merchant liquidity, account activation, and settlement are
controlled by the merchant's Razorpay configuration. Monitor Route errors and
reconcile releases/settlements in Razorpay. Account and evidence verification is
manual admin review, not automated email verification.

## Refunds and existing orders

Refund events close contact access and remove that earning from withdrawable funds.
Support should use Razorpay's refund and transfer-reversal process; withdrawals
also check for missed refunds before release. Earnings already settled may require
provider-side reversal/reconciliation. Referrals do not guarantee interviews/jobs.

Existing direct-transfer orders are retained with payout_mode=direct. They are not
credited again into the wallet, including unpaid legacy orders which already have
a provider order. New orders use payout_mode=wallet. Database migrations add fields
without deleting previous records. Old job listings without job IDs use the listing
number as a display fallback; new posts require a job ID.

## Storage and checks

Profile/listing/request data and referral_wallet_credits/withdrawals are persisted
in the existing AUTH_DB_PATH SQLite database. Use durable storage and backups.
No jobs, approvals, payments, earnings, or withdrawals are seeded in production.

Run from the project root:

    python -m unittest backend.tests.test_referrals backend.tests.test_payments
    npm run build

Automated gateway calls are mocked. Validate a real test-mode order, capture,
held transfer, completed referral, withdrawal, and bank settlement against your
merchant configuration before enabling live payouts.

Provider references:
- [Razorpay Route](https://razorpay.com/route/)
- [Official transfer API documentation](https://github.com/razorpay/razorpay-python/blob/master/documents/transfer.md)
