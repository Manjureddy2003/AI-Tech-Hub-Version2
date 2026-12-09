"""Classify linked-account errors without returning provider text or input values.

Only use this for the Route account API. In particular, its generic access-denied
responses refer to merchant onboarding access, not to customer bank validation.
"""
import re


_BANK = 'settlement_accounts[0].bank_account.'
_CUSTOMER_FIELDS = {
    'legal_business_name', 'phone', 'email', 'legal_info.pan',
    *(_BANK + name for name in ('account_number', 'beneficiary_name', 'code')),
}
_INTEGRATION_FIELDS = {
    'profile', 'profile.category', 'profile.subcategory', 'profile.addresses',
    'profile.addresses.registered', 'business_type', 'contact_name',
    'type', 'tnc_accepted', 'reference_id', 'legal_info', 'settlement_accounts',
    'settlement_accounts[0].method', 'settlement_accounts[0].bank_account',
    *(_BANK + name for name in ('code_type', 'currency', 'is_default')),
    *('profile.addresses.registered.' + name for name in
      ('street1', 'street2', 'city', 'state', 'postal_code', 'country')),
}
_ALIASES = {
    'pan': 'legal_info.pan', 'account_holder_name': 'legal_business_name',
    'account_number': _BANK + 'account_number',
    'beneficiary_name': _BANK + 'beneficiary_name',
    'ifsc': _BANK + 'code', 'ifsc_code': _BANK + 'code',
    'category': 'profile.category', 'subcategory': 'profile.subcategory',
    'addresses': 'profile.addresses', 'address': 'profile.addresses',
    'registered_address': 'profile.addresses.registered',
}
for _name in ('account_number', 'beneficiary_name', 'code', 'code_type', 'currency', 'is_default'):
    _ALIASES['bank_account.' + _name] = _BANK + _name
_ALIASES[_BANK + 'ifsc'] = _BANK + 'code'
for _name in ('street1', 'street2', 'city', 'state', 'postal_code', 'country'):
    _ALIASES['addresses.registered.' + _name] = 'profile.addresses.registered.' + _name

_VALIDATION_REASON_FIELDS = {
    'invalid_pan': 'legal_info.pan', 'invalid_pan_format': 'legal_info.pan',
    'invalid_bank_account': _BANK + 'account_number',
    'invalid_account_number': _BANK + 'account_number',
    'invalid_ifsc': _BANK + 'code', 'invalid_ifsc_code': _BANK + 'code',
    'invalid_phone': 'phone', 'invalid_phone_format': 'phone',
    'invalid_email': 'email', 'beneficiary_name_mismatch': _BANK + 'beneficiary_name',
}
_REASONS = {
    'endpoint_unavailable': {'route_not_found', 'endpoint_not_found', 'api_not_found'},
    'route_access': {'route_not_enabled', 'route_disabled', 'route_access_denied',
                     'route_product_not_enabled', 'route_not_activated', 'access_denied'},
    'integration': {'feature_not_enabled', 'feature_not_supported', 'unsupported_feature',
                    'unsupported_business_type', 'invalid_business_type'},
    'conflict': {'duplicate_request', 'duplicate_account', 'account_already_exists',
                 'duplicate_reference_id', 'reference_id_already_exists', 'pan_already_exists',
                 'pan_already_linked', 'idempotency_key_conflict', 'idempotency_key_mismatch',
                 'bank_account_verification_failed'},
    'validation': set(_VALIDATION_REASON_FIELDS),
}
_DESCRIPTION_FIELDS = {
    **{key: key for key in _CUSTOMER_FIELDS | _INTEGRATION_FIELDS}, **_ALIASES,
    'account holder name': 'legal_business_name', 'legal business name': 'legal_business_name',
    'bank account number': _BANK + 'account_number', 'account number': _BANK + 'account_number',
    'beneficiary name': _BANK + 'beneficiary_name', 'ifsc code': _BANK + 'code',
    'individual pan': 'legal_info.pan', 'phone number': 'phone', 'mobile number': 'phone',
    'email address': 'email', 'contact name': 'contact_name', 'business type': 'business_type',
    'business category': 'profile.category', 'business subcategory': 'profile.subcategory',
    'registered address': 'profile.addresses.registered',
}


def _field(value):
    if not isinstance(value, str) or len(value) > 200:
        return ''
    value = value.strip().lower()
    value = re.sub(r'settlement_accounts(?:\[0\]|\[\]|\.0)?\.',
                   'settlement_accounts[0].', value)
    value = _ALIASES.get(value, value)
    return value if value in _CUSTOMER_FIELDS | _INTEGRATION_FIELDS else ''


def _required_field(description):
    if not re.search(r'\b(required|mandatory|missing)\b', description):
        return ''
    for alias in sorted(_DESCRIPTION_FIELDS, key=len, reverse=True):
        if re.search(r'(?<![a-z0-9_])' + re.escape(alias) + r'(?![a-z0-9_])', description):
            return _DESCRIPTION_FIELDS[alias]
    return ''


def payout_error_details(body):
    """Return fixed classification identifiers for a Route account API error.

    Provider fields, reasons, descriptions and metadata can contain bank/PAN
    values. None are copied to the result, including when they resemble tokens.
    """
    result = {'kind': 'unknown', 'field': ''}
    error = body.get('error') if isinstance(body, dict) else None
    containers = [item for item in (error, body) if isinstance(item, dict)]
    descriptions = []
    reasons = set()
    fields = []
    for item in containers:
        for key in ('description', 'message'):
            value = item.get(key)
            if isinstance(value, str):
                descriptions.append(value[:4096].strip().lower())
        reason = item.get('reason')
        if isinstance(reason, str) and len(reason) <= 100:
            reasons.add(reason.lower().strip())
        normalized = _field(item.get('field'))
        if normalized:
            fields.append(normalized)
        metadata = item.get('metadata')
        missing = metadata.get('missing_fields') if isinstance(metadata, dict) else None
        if isinstance(missing, str):
            missing = [missing]
        if isinstance(missing, list):
            fields.extend(value for value in (_field(value) for value in missing[:32]) if value)
    for value in (error, body):
        if isinstance(value, str):
            descriptions.append(value[:4096].strip().lower())
    fields.extend(value for value in map(_required_field, descriptions) if value)
    # Prefer an integration requirement if several required fields were returned.
    result['field'] = next((value for value in fields if value in _INTEGRATION_FIELDS),
                           fields[0] if fields else '')

    def matches(kind, pattern):
        return bool(reasons & _REASONS[kind]) or any(re.search(pattern, value) for value in descriptions)

    if matches('endpoint_unavailable', r'\bthe requested url was not found(?: on the server)?\b|\bno route matched with those values\b'):
        result['kind'] = 'endpoint_unavailable'
    elif matches('route_access', r'^access denied[.!]?$|\baccess denied for this api\b|'
                 r'\broute(?: product| api| access)?\b.{0,100}\b(?:not enabled|disabled|access denied|not authori[sz]ed|not activated)\b|'
                 r'\b(?:access denied|not authori[sz]ed)\b.{0,100}\broute\b'):
        result['kind'] = 'route_access'
    # Penny testing runs after account creation; failure can leave an existing
    # linked account. Require reconciliation even when a bank field is supplied.
    elif matches('conflict', r'\bbank account verification failed\b|'
                 r'\b(?:pan|reference[_ ]id|linked account|account|idempotency[_ -]key)\b.{0,100}'
                 r'\b(?:already (?:exists|linked|associated|used)|duplicate|different request body|reused)\b|'
                 r'\bduplicate (?:request|account|reference|pan)\b'):
        result['kind'] = 'conflict'
    elif (result['field'] in _INTEGRATION_FIELDS or
          matches('integration', r'\b(?:feature|business[_ ]type|composite onboarding)\b.{0,100}'
                  r'\b(?:not enabled|not supported|unsupported|invalid)\b|'
                  r'\bunsupported (?:feature|business[_ ]type)\b')):
        result['kind'] = 'integration'
    elif result['field'] in _CUSTOMER_FIELDS:
        result['kind'] = 'validation'
    else:
        validation_phrases = (
            ('legal_info.pan', r'\b(?:invalid pan|pan (?:is |number is )?(?:invalid|not (?:10|ten) characters)|pan.{0,80}invalid format)\b'),
            (_BANK + 'code', r'\b(?:invalid ifsc(?: code)?|ifsc(?: code)? (?:is |format is )?invalid)\b'),
            (_BANK + 'account_number', r'\binvalid (?:bank )?account number\b'),
            (_BANK + 'beneficiary_name', r'\bbeneficiary name (?:does not match|mismatch)\b'),
            ('phone', r'\binvalid (?:phone|mobile)(?: number)?(?: format)?\b'),
            ('email', r'\binvalid email(?: address)?\b'),
        )
        for field, pattern in validation_phrases:
            if any(re.search(pattern, value) for value in descriptions):
                result.update(kind='validation', field=field)
                break
        else:
            field = next((field for reason, field in _VALIDATION_REASON_FIELDS.items()
                          if reason in reasons), '')
            if field:
                result.update(kind='validation', field=field)
    return result
