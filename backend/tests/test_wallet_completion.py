import unittest
from datetime import UTC,datetime,timedelta
from unittest.mock import Mock,patch
from fastapi import HTTPException
from backend.tests import test_referrals as referral_fixtures
from backend.tests import test_referral_sample_payments as sample_fixtures
from backend.app.services.referral_service import ReferralService


class CompletionWalletTests(unittest.TestCase):
    def setUp(self):
        self.f=referral_fixtures.ReferralTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.order=self.f.setup_wallet()
        self.s=self.f.service
        self.rid=self.order['request_id']

    def submit(self):
        self.s.update_request(self.f.employee,self.rid,'referred','Referral submitted with proof.',proof_url='https://example.com/proof')

    def confirm(self):
        self.s.completion.decide(self.f.applicant,self.rid,'confirm','Referral received and verified.')

    def test_proof_and_applicant_confirmation_are_required(self):
        self.f.assert_http(400,self.s.update_request,self.f.employee,self.rid,'referred','Note without proof.')
        self.submit()
        self.assertEqual(self.s.wallet.summary(self.f.employee.id)['available'],0)
        self.f.assert_http(409,self.s.wallet.withdraw,self.f.employee)
        self.f.assert_http(404,self.s.completion.decide,self.f.employee,self.rid,'confirm','Trying self confirmation')
        self.confirm()
        self.assertEqual(self.s.wallet.summary(self.f.employee.id)['available'],2500)

    def test_dispute_holds_money_and_admin_resolution_is_auditable(self):
        self.submit()
        self.s.completion.decide(self.f.applicant,self.rid,'dispute','Evidence is for a different role.')
        self.assertEqual(self.s.wallet.summary(self.f.employee.id)['available'],0)
        self.f.assert_http(409,self.s.completion.decide,self.f.applicant,self.rid,'confirm','Applicant attempts dispute bypass')
        self.f.assert_http(409,self.s.update_request,self.f.employee,self.rid,'referred','Changed proof while disputed')
        self.s.completion.decide(self.f.admin,self.rid,'confirm','Reviewed matching referral evidence.',admin=True)
        self.assertEqual(self.s.wallet.summary(self.f.employee.id)['available'],2500)

    def test_rejected_evidence_can_be_resubmitted_and_confirmed(self):
        self.submit()
        self.s.completion.decide(self.f.admin,self.rid,'reject','Provide clearer evidence.',admin=True)
        self.submit()
        self.assertEqual(self.s.dashboard(self.f.applicant)['requests'][0]['completion_status'],'submitted')
        self.confirm()
        self.assertEqual(self.s.wallet.summary(self.f.employee.id)['available'],2500)

    def test_amount_change_and_retry_lease_prevent_duplicate_release(self):
        self.submit();self.confirm()
        with self.assertRaises(HTTPException) as caught:self.s.wallet.withdraw(self.f.employee,expected_amount=5000)
        self.assertEqual(caught.exception.status_code,409)
        result=self.s.wallet.withdraw(self.f.employee,expected_amount=2500,process=False)
        wid=result['withdrawal_id']
        with self.s._connect() as db:
            db.execute('UPDATE referral_wallet_withdrawals SET processing_token=?,processing_until=? WHERE id=?',('other-worker',(datetime.now(UTC)+timedelta(minutes=2)).isoformat(),wid))
        self.s.wallet.process_withdrawal(self.f.employee,wid)
        self.assertEqual(self.f.release_count,0)
        with self.s._connect() as db:db.execute('UPDATE referral_wallet_withdrawals SET processing_until=? WHERE id=?',((datetime.now(UTC)-timedelta(minutes=1)).isoformat(),wid))
        result=self.s.wallet.process_withdrawal(self.f.employee,wid)
        self.assertEqual(self.f.release_count,1)
        self.assertEqual(result['wallet']['released'],2500)
        self.assertEqual(result['wallet']['settled'],0)
        self.s.wallet.process_withdrawal(self.f.employee,wid)
        self.assertEqual(self.f.release_count,1)

    def test_reserved_earning_cannot_be_disputed_during_release(self):
        self.submit();self.confirm()
        self.s.wallet.withdraw(self.f.employee,process=False)
        self.f.assert_http(409,self.s.completion.decide,self.f.applicant,self.rid,'dispute','Dispute races withdrawal')

    def test_linked_account_verification_uses_current_v2_api(self):
        response=Mock()
        response.json.return_value={'id':'acc_actual'}
        with patch('backend.app.services.referral_service.httpx.request',return_value=response) as request:
            self.assertEqual(ReferralService._gateway(self.s,'GET','/accounts/acc_actual')['id'],'acc_actual')
        self.assertEqual(request.call_args.args[1],'https://api.razorpay.com/v2/accounts/acc_actual')


class SampleWalletTests(unittest.TestCase):
    def setUp(self):
        self.f=sample_fixtures.SamplePaymentTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.result=self.f.complete()
        self.rid=self.result['request_id']
        self.s=self.f.service

    def complete_referral(self):
        self.s.update_request(self.f.employee,self.rid,'referred','Sample evidence submitted.',proof_url='https://example.com/proof',local_request=True)
        self.s.completion.decide(self.f.applicant,self.rid,'confirm','Sample referral confirmed.',local_request=True)

    def test_pending_confirmation_and_sample_settlement_are_separate(self):
        self.assertEqual(self.s.wallet.sample.summary(self.f.employee.id)['pending'],2500)
        self.complete_referral()
        self.assertEqual(self.s.wallet.sample.summary(self.f.employee.id)['available'],2500)
        result=self.s.wallet.sample.withdraw(self.f.employee,2500)
        wid=result['wallet']['withdrawals'][0]['id']
        self.assertEqual(result['wallet']['processing'],2500)
        result=self.s.wallet.sample.advance(self.f.employee,wid,'release')
        self.assertEqual(result['wallet']['released'],2500)
        self.assertEqual(result['wallet']['settled'],0)
        result=self.s.wallet.sample.advance(self.f.employee,wid,'settle')
        self.assertEqual(result['wallet']['settled'],2500)
        self.assertEqual(self.s.wallet.summary(self.f.employee.id)['total_earned'],0)
        self.assertEqual(self.f.admin_service.overview()['referral_revenue'],0)
        self.s._gateway.assert_not_called()

    def test_failure_returns_only_sample_money_and_retry_is_idempotent(self):
        self.complete_referral()
        wid=self.s.wallet.sample.withdraw(self.f.employee)['wallet']['withdrawals'][0]['id']
        result=self.s.wallet.sample.advance(self.f.employee,wid,'fail')
        self.assertEqual(result['wallet']['available'],2500)
        self.s.wallet.sample.advance(self.f.employee,wid,'retry')
        with self.assertRaises(HTTPException):self.s.wallet.sample.advance(self.f.employee,wid,'retry')
        self.assertEqual(self.s.wallet.sample.summary(self.f.employee.id)['processing'],2500)
        self.s._gateway.assert_not_called()

    def test_sample_api_requires_local_mode_and_owner(self):
        self.complete_referral()
        path='/api/v1/referrals/wallet/sample/withdraw'
        self.assertEqual(self.f.client.post(path,headers=self.f.employee_headers,json={'consent':False}).status_code,422)
        response=self.f.client.post(path,headers=self.f.employee_headers,json={'consent':True,'expected_amount':2500})
        self.assertEqual(response.status_code,200)
        wid=response.json()['wallet']['withdrawals'][0]['id']
        self.assertEqual(self.f.client.post(f'/api/v1/referrals/wallet/sample/withdrawals/{wid}',headers=self.f.headers,json={'action':'release'}).status_code,403)
        self.f.settings.referral_sample_payments_enabled=False
        self.assertEqual(self.f.client.get('/api/v1/referrals/wallet/sample',headers=self.f.employee_headers).status_code,403)

    def test_admin_can_review_disputed_completion_and_audit_it(self):
        self.s.update_request(self.f.employee,self.rid,'referred','Sample proof submitted.',proof_url='https://example.com/proof',local_request=True)
        self.f.client.post(f'/api/v1/referrals/requests/{self.rid}/completion',headers=self.f.headers,json={'decision':'dispute','note':'The proof needs review.'})
        response=self.f.client.get('/api/v1/admin/records/completions?status=disputed',headers=self.f.admin_headers)
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()['total'],1)
        self.assertEqual(self.f.client.post(f'/api/v1/admin/completions/{self.rid}',headers=self.f.headers,json={'decision':'confirm','note':'Not an admin decision'}).status_code,403)
        response=self.f.client.post(f'/api/v1/admin/completions/{self.rid}',headers=self.f.admin_headers,json={'decision':'confirm','note':'Checked the matching referral evidence.'})
        self.assertEqual(response.status_code,200)
        self.assertEqual(self.s.wallet.sample.summary(self.f.employee.id)['available'],2500)
        events=self.f.client.get('/api/v1/admin/records/activity',headers=self.f.admin_headers).json()['items']
        self.assertTrue(any(e['action']=='referral_confirmed' and e['user_id']==self.f.admin.id for e in events))
