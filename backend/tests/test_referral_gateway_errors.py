import unittest

from backend.app.services.referral_gateway_errors import payout_error_details


class ReferralGatewayErrorTests(unittest.TestCase):
    def test_live_access_denied_response_is_merchant_access(self):
        body = {'error': {'code': 'BAD_REQUEST_ERROR', 'reason': 'NA',
                          'field': None, 'description': 'Access Denied'}}
        self.assertEqual(payout_error_details(body), {'kind': 'route_access', 'field': ''})
        for message in ('access denied for this api', 'The Route product is not enabled on the parent merchant account.',
                        'Route API access denied', 'You are not authorized to use Route.'):
            with self.subTest(message=message):
                self.assertEqual(payout_error_details({'error': {'description': message}})['kind'], 'route_access')

    def test_unavailable_endpoints_are_distinguished_from_access(self):
        for body in (
            {'error': {'code': 'BAD_REQUEST_ERROR', 'reason': 'NA', 'field': None,
                       'description': 'The requested URL was not found on the server.'}},
            {'message': 'no Route matched with those values'},
            'no Route matched with those values',
        ):
            with self.subTest(body=body):
                self.assertEqual(payout_error_details(body), {'kind': 'endpoint_unavailable', 'field': ''})

    def test_bank_field_variants_are_normalized(self):
        for field in ('settlement_accounts[0].bank_account.account_number',
                      'settlement_accounts.0.bank_account.account_number',
                      'settlement_accounts[].bank_account.account_number',
                      'settlement_accounts.bank_account.account_number',
                      'bank_account.account_number', 'account_number'):
            with self.subTest(field=field):
                self.assertEqual(payout_error_details({'error': {'field': field}}), {
                    'kind': 'validation', 'field': 'settlement_accounts[0].bank_account.account_number'})
        self.assertEqual(payout_error_details({'error': {'field': 'pan'}}),
                         {'kind': 'validation', 'field': 'legal_info.pan'})

    def test_missing_legacy_fields_are_integration_requirements(self):
        for field in ('profile', 'profile.category', 'category', 'profile.addresses.registered.country',
                      'business_type', 'contact_name'):
            with self.subTest(field=field):
                self.assertEqual(payout_error_details({'error': {'metadata': {'missing_fields': [field]}}})['kind'],
                                 'integration')
        self.assertEqual(payout_error_details({'error': {'field': 'phone',
                         'metadata': {'missing_fields': ['profile.category']}}}),
                         {'kind': 'integration', 'field': 'profile.category'})
        for description, field in (
            ('The profile field is required.', 'profile'),
            ('The contact name field is required.', 'contact_name'),
            ('The business type field is required.', 'business_type'),
            ('The registered address field is required.', 'profile.addresses.registered'),
            ('The phone number field is required.', 'phone'),
        ):
            with self.subTest(description=description):
                self.assertEqual(payout_error_details({'error': {'description': description}})['field'], field)

    def test_bare_unsupported_feature_does_not_claim_route_is_disabled(self):
        self.assertEqual(payout_error_details({'error': {'reason': 'feature_not_enabled'}}),
                         {'kind': 'integration', 'field': ''})
        self.assertEqual(payout_error_details({'error': {'reason': 'feature_not_enabled',
                          'description': 'The Route product is not enabled.'}})['kind'], 'route_access')

    def test_known_validation_and_conflict_descriptions(self):
        for description, field in (
            ('Invalid PAN format.', 'legal_info.pan'),
            ('Invalid IFSC code.', 'settlement_accounts[0].bank_account.code'),
            ('The beneficiary name does not match the name registered with the bank account.',
             'settlement_accounts[0].bank_account.beneficiary_name'),
        ):
            with self.subTest(description=description):
                self.assertEqual(payout_error_details({'error': {'description': description}}),
                                 {'kind': 'validation', 'field': field})
        for description in ('The PAN is already linked to another Linked Account under this merchant.',
                            'The reference_id is already associated with another Linked Account.',
                            'The same Idempotency-Key was reused with a different request body.'):
            with self.subTest(description=description):
                self.assertEqual(payout_error_details({'error': {'description': description}})['kind'], 'conflict')

    def test_failed_penny_verification_requires_reconciliation_before_replacement(self):
        for error in (
            {'reason': 'bank_account_verification_failed'},
            {'reason': 'bank_account_verification_failed',
             'field': 'settlement_accounts[0].bank_account.account_number'},
            {'description': 'Bank account verification failed.'},
            {'description': 'Bank account verification failed.',
             'field': 'settlement_accounts.0.bank_account.account_number'},
        ):
            with self.subTest(error=error):
                self.assertEqual(payout_error_details({'error': error})['kind'], 'conflict')

    def test_known_validation_reasons_infer_canonical_fields(self):
        for reason, field in (
            ('invalid_pan', 'legal_info.pan'),
            ('invalid_pan_format', 'legal_info.pan'),
            ('invalid_bank_account', 'settlement_accounts[0].bank_account.account_number'),
            ('invalid_account_number', 'settlement_accounts[0].bank_account.account_number'),
            ('invalid_ifsc', 'settlement_accounts[0].bank_account.code'),
            ('invalid_ifsc_code', 'settlement_accounts[0].bank_account.code'),
            ('invalid_phone', 'phone'), ('invalid_phone_format', 'phone'),
            ('invalid_email', 'email'),
            ('beneficiary_name_mismatch', 'settlement_accounts[0].bank_account.beneficiary_name'),
        ):
            with self.subTest(reason=reason):
                self.assertEqual(payout_error_details({'error': {'reason': reason, 'field': None}}),
                                 {'kind': 'validation', 'field': field})

    def test_unknown_and_malformed_responses_remain_unknown(self):
        for body in (None, [], 400, 'bad gateway', {}, {'error': None},
                     {'error': {'code': 'BAD_REQUEST_ERROR', 'reason': 'NA', 'field': None}},
                     {'error': {'field': ['profile'], 'metadata': {'missing_fields': {'profile': 'required'}}}},
                     {'error': {'field': 'unknown_field', 'description': 'An unknown field is required.'}}):
            with self.subTest(body=body):
                self.assertEqual(payout_error_details(body), {'kind': 'unknown', 'field': ''})

    def test_provider_values_cannot_escape_in_classification(self):
        pan, bank = 'ABCPD1234E', '1234567890123456'
        for text in (pan, bank, f'Invalid PAN {pan}; bank account {bank}',
                     f'The profile field is required: {pan} {bank}', f'Access Denied {pan} {bank}'):
            with self.subTest(text=text):
                body = {'error': {'field': text, 'reason': text, 'description': text, 'message': text,
                                  'metadata': {'missing_fields': [text, pan, bank], 'pan': pan,
                                               'account_number': bank}}, 'message': text}
                result = payout_error_details(body)
                self.assertEqual(set(result), {'kind', 'field'})
                self.assertNotIn(pan, str(result))
                self.assertNotIn(bank, str(result))
                self.assertIn(result['kind'], {'endpoint_unavailable', 'route_access', 'integration',
                                               'validation', 'conflict', 'unknown'})


if __name__ == '__main__':
    unittest.main()
