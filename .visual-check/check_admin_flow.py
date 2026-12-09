"""Local browser QA using an isolated temporary database and test credentials."""
import base64
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

import uvicorn
import websocket
from fastapi.middleware.cors import CORSMiddleware

qa = Path(__file__).resolve().parent
project = qa.parent
sys.path.insert(0, str(project))
from backend.tests.test_admin import AdminTests
from backend.app.models.referrals import ReferralListingInput, ReferralProfileInput, ReferralReviewInput
from unittest.mock import Mock


def free_port():
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        return listener.getsockname()[1]


fixture = AdminTests()
fixture.setUp()
fixture.settings.referral_sample_account_enabled = True
fixture.settings.razorpay_key_id = 'rzp_test_browser'
fixture.submit()
_, priya = fixture.auth.signup('Priya Sharma', 'priya@example.com', 'test-user-password')
fixture.referrals.save_profile(priya, ReferralProfileInput(role='applicant', experience='experienced',
    contact_email=priya.email, profile_url='https://example.com/priya', evidence_url='https://example.com/evidence',
    verification_note='Three years of software engineering experience. Profile and employment history attached.', consent=True))
_, employee = fixture.auth.signup('Rahul Mehta', 'rahul@example.com', 'test-user-password')
fixture.referrals.save_profile(employee, ReferralProfileInput(role='employee', experience='experienced',
    contact_email=employee.email, profile_url='https://example.com/rahul', company='Acme Technologies',
    company_email='rahul@acme.example', evidence_url='https://example.com/employment',
    verification_note='Employment confirmation and ownership of the linked payout account.', consent=True))
fixture.referrals._gateway = Mock(return_value={'id': 'acc_browserTest'})
fixture.referrals.review(fixture.admin, employee.id, ReferralReviewInput(status='approved',
    note='Identity, employment and payout account checked.', linked_account_id='acc_browserTest'))
listing = fixture.referrals.create_listing(employee, ReferralListingInput(job_id='ACME-ENG-104',
    title='Software Engineer', location='Bengaluru', eligibility='both', job_url='https://example.com/jobs/104',
    description='Build Python APIs and work with our product engineering team.'))
now = datetime.now(UTC).isoformat()
with fixture.auth._connect() as db:
    db.execute("""INSERT INTO referral_requests(listing_id,applicant_id,employee_id,amount,linked_account_id,created_at)
        VALUES (?,?,?,?,?,?)""", (listing['id'], fixture.user.id, employee.id, 2500, 'acc_browserTest', now))
    db.execute("""INSERT INTO payment_orders(razorpay_order_id,user_id,item_ids,amount,currency,status,receipt,created_at)
        VALUES ('order_browserTest',?,'["resume-builder"]',9900,'INR','captured','browser-test',?)""", (fixture.user.id, now))
app = fixture.client.app
app.add_middleware(CORSMiddleware, allow_origins=['*'], allow_methods=['*'], allow_headers=['*'])
api_port = free_port()
server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=api_port, log_level='error'))
thread = threading.Thread(target=server.run, daemon=True)
thread.start()
profile = Path(tempfile.mkdtemp(prefix='admin-edge-profile-', dir=qa)).resolve()
assert profile.is_relative_to(qa) and profile.name.startswith('admin-edge-profile-')
browser_port = free_port()
browser = subprocess.Popen([
    r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
    '--headless=new', '--disable-gpu', '--disable-extensions', '--no-first-run', '--no-default-browser-check',
    f'--remote-debugging-port={browser_port}', '--remote-allow-origins=*', f'--user-data-dir={profile}', 'about:blank',
], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
ws = None
counter = 0
try:
    for _ in range(100):
        try:
            tabs = json.load(urllib.request.urlopen(f'http://127.0.0.1:{browser_port}/json', timeout=1))
            page = next((tab for tab in tabs if tab.get('type') == 'page'), None)
            if page and server.started:
                break
        except Exception:
            pass
        time.sleep(.2)
    else:
        raise RuntimeError('Local test server or headless Edge did not start.')
    ws = websocket.create_connection(page['webSocketDebuggerUrl'], timeout=30, suppress_origin=True)

    def cdp(method, params=None):
        global counter
        counter += 1
        ws.send(json.dumps({'id': counter, 'method': method, 'params': params or {}}))
        while True:
            result = json.loads(ws.recv())
            if result.get('id') == counter:
                if 'error' in result:
                    raise RuntimeError(result['error'])
                return result.get('result', {})

    def evaluate(expression):
        result = cdp('Runtime.evaluate', {'expression': expression, 'returnByValue': True, 'awaitPromise': True})
        if 'exceptionDetails' in result:
            raise RuntimeError(result['exceptionDetails'])
        return result['result'].get('value')

    def until(expression):
        for _ in range(100):
            if evaluate(expression):
                return
            time.sleep(.15)
        raise AssertionError(f"{expression}\nPage: {evaluate('document.body.innerText')[:1500]}\nErrors: {evaluate('window.__qaErrors')}")

    def fill(selector, value):
        evaluate(f"""(() => {{ const el=document.querySelector({json.dumps(selector)});
            const proto=el.tagName==='TEXTAREA'?HTMLTextAreaElement.prototype:HTMLInputElement.prototype;
            Object.getOwnPropertyDescriptor(proto,'value').set.call(el,{json.dumps(value)});
            el.dispatchEvent(new Event('input',{{bubbles:true}})); }})()""")

    def click_text(selector, text):
        evaluate(f"[...document.querySelectorAll({json.dumps(selector)})].find(el=>el.textContent.trim()==={json.dumps(text)}).click()")

    def screenshot(name, width=1440, height=1024):
        cdp('Emulation.setDeviceMetricsOverride', {'width': width, 'height': height, 'deviceScaleFactor': 1, 'mobile': False})
        evaluate('scrollTo(0,0)')
        time.sleep(.25)
        assert evaluate('document.documentElement.scrollWidth <= window.innerWidth'), f'Horizontal overflow at {width}px'
        result = cdp('Page.captureScreenshot', {'format': 'png', 'captureBeyondViewport': False})
        (qa / name).write_bytes(base64.b64decode(result['data']))

    cdp('Page.enable')
    cdp('Page.addScriptToEvaluateOnNewDocument', {'source': f"""
        const originalFetch=window.fetch.bind(window);
        window.fetch=(input,options)=>{{
            const url=new URL(typeof input==='string'?input:input.url,location.href);
            if(url.pathname.startsWith('/api/v1/')) return originalFetch('http://127.0.0.1:{api_port}'+url.pathname+url.search,options);
            return originalFetch(input,options);
        }};
        window.__qaErrors=[];
        addEventListener('error',e=>window.__qaErrors.push(e.message));
        addEventListener('unhandledrejection',e=>window.__qaErrors.push(String(e.reason)));
    """})
    cdp('Page.navigate', {'url': 'http://127.0.0.1:5181/admin'})
    until("Boolean(document.querySelector('.admin-login-card'))")
    screenshot('admin-login-1440.png')
    fill('input[type=email]', 'user@example.com')
    fill('input[type=password]', 'user-password')
    evaluate("document.querySelector('.admin-login-card form').requestSubmit()")
    until("document.querySelector('.admin-notice')?.textContent.includes('Invalid admin')")
    fill('input[type=email]', 'admin@example.com')
    fill('input[type=password]', 'admin-password-123')
    evaluate("document.querySelector('.admin-login-card form').requestSubmit()")
    until("document.querySelectorAll('.admin-stat').length===4 && !document.querySelector('.admin-loading')")
    click_text('.admin-sidebar nav button span', 'Overview')
    until("document.querySelectorAll('.admin-stat').length===4 && !document.querySelector('.admin-loading')")
    screenshot('admin-overview-1440.png')
    screenshot('admin-overview-390.png', 390, 844)
    evaluate("document.querySelector('.admin-menu-toggle').click()")
    until("Boolean(document.querySelector('.admin-sidebar.is-open'))")
    click_text('.admin-sidebar nav button span', 'Users')
    until("document.querySelectorAll('.admin-records tbody tr').length===3 && !document.querySelector('.admin-sidebar.is-open')")
    cdp('Emulation.setDeviceMetricsOverride', {'width': 1440, 'height': 1024, 'deviceScaleFactor': 1, 'mobile': False})
    click_text('.admin-sidebar nav button span', 'Verifications')
    until("document.querySelectorAll('.admin-review-card').length===3")
    assert evaluate("[...document.querySelectorAll('.admin-review-card')].every(card=>[...card.querySelectorAll('*')].every(el=>![...el.childNodes].some(n=>n.nodeType===3 && n.textContent.trim()==='0')))")
    screenshot('admin-verifications-1440.png')
    evaluate("[...document.querySelectorAll('.admin-review-card')].find(el=>el.querySelector('h3').textContent==='Test User').dataset.qa='approve'")
    fill('[data-qa=approve] textarea', 'Identity and contact ownership verified.')
    evaluate("document.querySelector('[data-qa=approve] form').requestSubmit()")
    until("document.querySelector('.admin-notice')?.textContent.includes('approved') && !document.querySelector('.admin-loading')")
    # Review a disputed referral in the isolated fixture through the admin UI.
    with fixture.auth._connect() as db:
        db.execute("""UPDATE referral_requests SET payment_status='captured',status='referred',
            proof_url='https://example.com/referral-proof',note='Referral entered in the employer portal.',
            completion_status='disputed',completion_note='Applicant requested an evidence review.'""")
    click_text('.admin-sidebar nav button span', 'Referral completion')
    until("document.querySelector('.admin-review-card')?.textContent.includes('disputed')")
    screenshot('admin-completion-review-1440.png')
    screenshot('admin-completion-review-390.png', 390, 844)
    cdp('Emulation.setDeviceMetricsOverride', {'width': 1440, 'height': 1024, 'deviceScaleFactor': 1, 'mobile': False})
    fill('.admin-review-card textarea', 'Employer confirmation checked; dispute resolved.')
    evaluate("document.querySelector('.admin-review-card form').requestSubmit()")
    until("document.querySelector('.admin-review-card')?.textContent.includes('confirmed') && !document.querySelector('.admin-loading')")
    with fixture.auth._connect() as db:
        assert db.execute('SELECT completion_status FROM referral_requests').fetchone()['completion_status']=='confirmed'
    click_text('.admin-sidebar nav button span', 'Verifications')
    until("document.querySelectorAll('.admin-review-card').length===3")
    evaluate("[...document.querySelectorAll('.admin-review-card')].find(el=>el.querySelector('h3').textContent==='Priya Sharma').dataset.qa='reject'")
    fill('[data-qa=reject] textarea', 'Please provide clearer employment evidence.')
    click_text('[data-qa=reject] button', 'Reject')
    until("document.querySelector('.admin-notice')?.textContent.includes('rejected') && !document.querySelector('.admin-loading')")
    click_text('.admin-sidebar nav button span', 'Users')
    until("document.querySelectorAll('.admin-records tbody tr').length===3")
    evaluate("[...document.querySelectorAll('.admin-records tbody tr')].find(el=>el.textContent.includes('user@example.com')).dataset.qa='user'")
    click_text('[data-qa=user] button', 'View history')
    until("Boolean(document.querySelector('.admin-user-detail'))")
    screenshot('admin-user-history-1440.png')
    evaluate("document.querySelector('[aria-label=\"Close dialog\"]').click()")
    click_text('[data-qa=user] button', 'Block')
    fill('.admin-dialog textarea', 'Repeated abuse reported and reviewed.')
    evaluate("document.querySelector('.admin-dialog form').requestSubmit()")
    until("!document.querySelector('.admin-dialog') && document.querySelector('.admin-notice')?.textContent.includes('User blocked') && !document.querySelector('.admin-loading')")
    assert fixture.client.get('/api/v1/auth/me', headers={'Authorization': f'Bearer {fixture.user_token}'}).status_code == 403
    assert fixture.client.post('/api/v1/auth/login', json={'email': 'user@example.com', 'password': 'user-password'}).status_code == 403
    screenshot('admin-users-1440.png')
    screenshot('admin-users-390.png', 390, 844)
    cdp('Emulation.setDeviceMetricsOverride', {'width': 1440, 'height': 1024, 'deviceScaleFactor': 1, 'mobile': False})
    evaluate("[...document.querySelectorAll('.admin-records tbody tr')].find(el=>el.textContent.includes('user@example.com')).dataset.qa='unblock'")
    click_text('[data-qa=unblock] button', 'Unblock')
    fill('.admin-dialog textarea', 'Appeal accepted after account review.')
    evaluate("document.querySelector('.admin-dialog form').requestSubmit()")
    until("!document.querySelector('.admin-dialog') && document.querySelector('.admin-notice')?.textContent.includes('User unblocked') && !document.querySelector('.admin-loading')")
    click_text('.admin-sidebar nav button span', 'Job listings')
    until("document.querySelector('.admin-records tbody')?.textContent.includes('Software Engineer')")
    click_text('.admin-records tbody button', 'Pause listing')
    until("document.querySelector('.admin-records tbody button')?.textContent==='Activate'")
    click_text('.admin-records tbody button', 'Activate')
    until("document.querySelector('.admin-records tbody button')?.textContent==='Pause listing'")
    for nav, expected in [('Referral requests', 'Software Engineer'), ('Payments', 'order_browserTest'), ('Withdrawals', 'All clear here'), ('Activity & audit', 'unblock user')]:
        click_text('.admin-sidebar nav button span', nav)
        until(f"!document.querySelector('.admin-loading') && document.querySelector('.admin-records')?.textContent.includes({json.dumps(expected)})")
    screenshot('admin-audit-1440.png')
    # Exercise the opt-in sample through the actual approval UI, then replace it.
    _, sample_employee = fixture.auth.signup('Sample Employee', 'sample@example.com', 'sample-user-password')
    fixture.referrals.save_profile(sample_employee, ReferralProfileInput(role='employee', experience='experienced',
        contact_email=sample_employee.email, profile_url='https://example.com/sample', company='Sample Company',
        company_email='employee@sample.example', evidence_url='https://example.com/sample-evidence',
        verification_note='Local sample employee evidence for approval UI testing.', consent=True))
    gateway_calls = fixture.referrals._gateway.call_count
    click_text('.admin-sidebar nav button span', 'Verifications')
    until("document.querySelectorAll('.admin-review-card').length===4")
    evaluate("[...document.querySelectorAll('.admin-review-card')].find(el=>el.querySelector('h3').textContent==='Sample Employee').dataset.qa='sample'")
    click_text('[data-qa=sample] button', 'Use sample account')
    assert evaluate("document.querySelector('[data-qa=sample] input').value") == 'acc_Example123456'
    fill('[data-qa=sample] textarea', 'Local sample employee approval test.')
    evaluate("document.querySelector('[data-qa=sample] form').requestSubmit()")
    until("document.querySelector('.admin-notice')?.textContent.includes('approved for local testing') && !document.querySelector('.admin-loading')")
    assert fixture.referrals._gateway.call_count == gateway_calls
    evaluate("[...document.querySelectorAll('.admin-review-card')].find(el=>el.querySelector('h3').textContent==='Sample Employee').dataset.qa='sample-approved'")
    assert evaluate("Boolean(document.querySelector('[data-qa=sample-approved] form'))")
    assert evaluate("document.querySelector('[data-qa=sample-approved]').textContent.includes('Real payments are disabled')")
    screenshot('admin-sample-approved-1440.png')
    screenshot('admin-sample-approved-390.png', 390, 844)
    cdp('Emulation.setDeviceMetricsOverride', {'width': 1440, 'height': 1024, 'deviceScaleFactor': 1, 'mobile': False})
    fill('[data-qa=sample-approved] input', 'acc_browserTest')
    fill('[data-qa=sample-approved] textarea', 'Real linked account ownership checked.')
    evaluate("document.querySelector('[data-qa=sample-approved] form').requestSubmit()")
    until("document.querySelector('.admin-notice')?.textContent.startsWith('Profile approved.') && !document.querySelector('.admin-loading')")
    assert fixture.referrals._gateway.call_count == gateway_calls + 1
    assert evaluate('window.__qaErrors') == [], evaluate('window.__qaErrors')
    click_text('.admin-topbar-account button', 'Sign out')
    until("Boolean(document.querySelector('.admin-login-card'))")
    assert evaluate("sessionStorage.getItem('ai-tech-hub-admin-session')") is None
    print('PASS: admin workflows, completion dispute review, desktop/mobile layout, sample-account approval without provider calls, real-account replacement with verification, logout, and no browser errors.')
finally:
    if ws:
        ws.close()
    browser.terminate()
    try:
        browser.wait(timeout=10)
    except subprocess.TimeoutExpired:
        browser.kill()
        browser.wait(timeout=10)
    server.should_exit = True
    thread.join(timeout=10)
    fixture.doCleanups()
    # Remove only the disposable profile created by this run, inside this QA directory.
    assert profile.is_relative_to(qa) and profile.name.startswith('admin-edge-profile-')
    shutil.rmtree(profile, ignore_errors=True)
