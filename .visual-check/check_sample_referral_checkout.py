"""End-to-end sample checkout QA using an isolated temporary database."""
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
from pathlib import Path

import uvicorn
import websocket
from fastapi.middleware.cors import CORSMiddleware

qa = Path(__file__).resolve().parent
sys.path.insert(0, str(qa.parent))
from backend.tests.test_referral_sample_payments import SamplePaymentTests
from backend.app.api.routes.auth import router as auth_router
from backend.app.api.routes.payments import router as payment_router
from backend.app.services.payment_service import get_payment_service
from backend.app.models.referrals import ReferralReviewInput


def free_port():
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        return listener.getsockname()[1]


fixture = SamplePaymentTests()
fixture.setUp()
app = fixture.app
app.include_router(auth_router, prefix='/api/v1')
app.include_router(payment_router, prefix='/api/v1')
app.dependency_overrides[get_payment_service] = lambda: fixture.payments
app.add_middleware(CORSMiddleware, allow_origins=['*'], allow_methods=['*'], allow_headers=['*'])
api_port = free_port()
server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=api_port, log_level='error'))
thread = threading.Thread(target=server.run, daemon=True)
thread.start()
profile = Path(tempfile.mkdtemp(prefix='sample-payment-edge-profile-', dir=qa)).resolve()
assert profile.is_relative_to(qa) and profile.name.startswith('sample-payment-edge-profile-')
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
            pages = json.load(urllib.request.urlopen(f'http://127.0.0.1:{browser_port}/json', timeout=1))
            page = next((item for item in pages if item.get('type') == 'page'), None)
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

    def click(selector):
        evaluate(f'document.querySelector({json.dumps(selector)}).click()')

    def fill(selector,value):
        evaluate(f"""(()=>{{const el=document.querySelector({json.dumps(selector)});const proto=el.tagName==='TEXTAREA'?HTMLTextAreaElement.prototype:HTMLInputElement.prototype;Object.getOwnPropertyDescriptor(proto,'value').set.call(el,{json.dumps(value)});el.dispatchEvent(new Event('input',{{bubbles:true}}));}})()""")

    def click_text(selector,value):
        evaluate(f"[...document.querySelectorAll({json.dumps(selector)})].find(el=>el.textContent.trim()==={json.dumps(value)}).click()")

    def switch_user(token,user_id,mode):
        evaluate(f"localStorage.setItem('ai-career-hub-auth-token',{json.dumps(token)});localStorage.setItem('referral-mode-{user_id}',{json.dumps(mode)})")
        cdp('Page.reload')
        expected='2' if mode=='giving' else '1'
        until(f"document.querySelector('.ref-mode-switch button:nth-child({expected})')?.getAttribute('aria-pressed')==='true'")

    def screenshot(name, width=1440, height=1100):
        cdp('Emulation.setDeviceMetricsOverride', {'width': width, 'height': height, 'deviceScaleFactor': 1, 'mobile': False})
        time.sleep(.2)
        if name.startswith('wallet-'):
            evaluate("document.querySelector('.ref-wallet-grid').scrollIntoView({block:'start',behavior:'instant'});scrollBy({top:-110,behavior:'instant'})")
            time.sleep(.2)
        assert evaluate('document.documentElement.scrollWidth <= innerWidth'), f'Overflow at {width}px'
        result = cdp('Page.captureScreenshot', {'format': 'png', 'captureBeyondViewport': False})
        (qa / name).write_bytes(base64.b64decode(result['data']))

    cdp('Page.enable')
    cdp('Page.addScriptToEvaluateOnNewDocument', {'source': f"""
        if(!localStorage.getItem('ai-career-hub-auth-token')) localStorage.setItem('ai-career-hub-auth-token', {json.dumps(fixture.applicant_token)});
        localStorage.setItem('ai-tech-hub-theme','dark');
        const originalFetch=window.fetch.bind(window);
        window.__qaErrors=[];
        window.__qaApiPaths=[];
        window.fetch=(input,options)=>{{
            const url=new URL(typeof input==='string'?input:input.url,location.href);
            if(url.pathname.startsWith('/api/v1/')){{
                window.__qaApiPaths.push(url.pathname);
                return originalFetch('http://127.0.0.1:{api_port}'+url.pathname+url.search,options);
            }}
            return originalFetch(input,options);
        }};
        window.Razorpay=class {{ constructor(){{ throw new Error('Sample checkout must not open Razorpay'); }} }};
        addEventListener('error',e=>window.__qaErrors.push(e.message));
        addEventListener('unhandledrejection',e=>window.__qaErrors.push(String(e.reason)));
    """})
    cdp('Page.navigate', {'url': 'http://127.0.0.1:5181/#referrals'})
    until("Boolean(document.querySelector('.ref-job-choice'))")
    assert not evaluate("Boolean(document.querySelector('.ref-job-detail'))")
    assert not evaluate("Boolean(document.querySelector('.ref-job-placeholder'))")
    screenshot('referral-jobs-before-selection-1440.png')
    click('.ref-job-choice')
    until("Boolean(document.querySelector('.ref-job-detail'))")
    assert evaluate("document.querySelector('.ref-job-choice').getAttribute('aria-pressed')") == 'true'
    assert evaluate("document.querySelector('.ref-detail-actions').textContent.includes('Sample')")
    click('.ref-detail-actions .ref-button')
    until("Boolean(document.querySelector('.ref-checkout'))")
    assert evaluate("document.querySelector('.ref-checkout').textContent.includes('No money will be charged')")
    assert evaluate("document.querySelector('.ref-checkout > .ref-button').disabled")
    screenshot('referral-sample-checkout-1440.png')
    screenshot('referral-sample-checkout-390.png', 390, 844)
    click('.ref-checkout input[type=checkbox]')
    click('.ref-checkout > .ref-button')
    until("Boolean(document.querySelector('.ref-contact'))")
    assert evaluate("document.querySelector('.ref-contact').textContent.includes('employee@example.com')")
    assert evaluate("document.querySelector('#ref-panel-requests').textContent.includes('Sample payment')")
    assert evaluate("document.querySelector('#ref-panel-requests').textContent.includes('no money charged')")
    assert not evaluate("[...document.querySelectorAll('script')].some(script=>script.src.includes('checkout.razorpay.com'))")
    assert evaluate("window.__qaApiPaths.includes('/api/v1/referrals/sample-payments')")
    assert not evaluate("window.__qaApiPaths.includes('/api/v1/referrals/orders') || window.__qaApiPaths.includes('/api/v1/referrals/verify')")
    screenshot('referral-sample-contact-390.png', 390, 844)
    screenshot('referral-sample-contact-1440.png')
    fixture.service._gateway.assert_not_called()
    assert fixture.service.wallet.summary(fixture.employee.id)['total_earned'] == 0
    assert fixture.admin_service.overview()['referral_revenue'] == 0
    click('#ref-tab-wallet')
    until("Boolean(document.querySelector('.ref-wallet-balance'))")
    assert evaluate("document.querySelector('.ref-wallet-balance strong').textContent") == '₹0.00'
    assert evaluate("document.querySelector('.ref-wallet-balance button').disabled")
    switch_user(fixture.employee_token,fixture.employee.id,'giving')
    click('#ref-tab-incoming')
    until("Boolean(document.querySelector('.ref-status-form input'))")
    fill('.ref-status-form textarea','Referral submitted in the employer portal.')
    fill('.ref-status-form input','https://example.com/referral-proof')
    click_text('.ref-status-form button','Submit referral proof')
    until("document.querySelector('#ref-panel-incoming')?.textContent.includes('Completion: submitted')")
    switch_user(fixture.applicant_token,fixture.applicant.id,'looking')
    click('#ref-tab-requests')
    until("Boolean(document.querySelector('.ref-status-form textarea'))")
    fill('.ref-status-form textarea','Received the referral confirmation. Thank you.')
    click_text('.ref-status-form button','Confirm referral received')
    until("document.querySelector('#ref-panel-requests')?.textContent.includes('Completion: confirmed')")
    switch_user(fixture.employee_token,fixture.employee.id,'giving')
    click('#ref-tab-wallet')
    until("Boolean(document.querySelector('.ref-wallet-balance'))")
    click_text('.ref-tabs[aria-label="Wallet mode"] button','Sample wallet')
    until("document.querySelector('.ref-wallet-balance strong')?.textContent==='₹25.00'")
    screenshot('wallet-sample-available-1440.png')
    screenshot('wallet-sample-available-390.png',390,844)
    click('.ref-wallet-balance button')
    until("Boolean(document.querySelector('form.ref-checkout'))")
    click('form.ref-checkout input[type=checkbox]')
    evaluate("document.querySelector('form.ref-checkout').requestSubmit()")
    until("!document.querySelector('form.ref-checkout')")
    click('#wallet-withdrawals-tab')
    until("document.querySelector('#wallet-history')?.textContent.includes('Simulate failure')")
    click_text('#wallet-history button','Simulate failure')
    until("document.querySelector('#wallet-history')?.textContent.includes('Retry sample withdrawal')")
    click_text('#wallet-history button','Retry sample withdrawal')
    until("document.querySelector('#wallet-history')?.textContent.includes('Simulate release')")
    click_text('#wallet-history button','Simulate release')
    until("document.querySelector('#wallet-history')?.textContent.includes('Simulate bank settlement')")
    click_text('#wallet-history button','Simulate bank settlement')
    until("document.querySelector('#wallet-history')?.textContent.includes('Bank settled')")
    screenshot('wallet-sample-settled-390.png',390,844)
    assert fixture.service.wallet.summary(fixture.employee.id)['settled']==0
    fixture.service._gateway.assert_not_called()
    assert evaluate('window.__qaErrors') == [], evaluate('window.__qaErrors')
    # Exercise the live-mode transition with provider calls mocked throughout.
    with fixture.service._connect() as db:
        db.execute('DELETE FROM referral_sample_withdrawal_items')
        db.execute('DELETE FROM referral_sample_wallet_credits')
        db.execute('DELETE FROM referral_sample_wallet_withdrawals')
        db.execute("DELETE FROM referral_requests WHERE payout_mode='sample'")
    fixture.settings.razorpay_key_id='rzp_live_browser'
    fixture.settings.referral_sample_account_enabled=False
    fixture.settings.referral_sample_payments_enabled=False
    switch_user(fixture.applicant_token,fixture.applicant.id,'looking')
    until("Boolean(document.querySelector('.ref-job-choice'))")
    click('.ref-job-choice')
    until("document.querySelector('.ref-detail-actions button')?.textContent==='Payout verification pending'")
    assert evaluate("document.querySelector('.ref-detail-actions button').disabled")
    assert not evaluate("document.querySelector('.ref-job-detail').textContent.includes('Sample')")
    click('#ref-tab-requests')
    until("Boolean(document.querySelector('#ref-panel-requests'))")
    assert not evaluate("Boolean(document.querySelector('#ref-panel-requests .ref-card'))")
    fixture.service._gateway.assert_not_called()
    fixture.service._gateway.side_effect=[{'id':'acc_liveBrowserVerified'}, {'id':'order_liveBrowserCheckout','amount':2500,'currency':'INR'}]
    fixture.service.review(fixture.admin,fixture.employee.id,ReferralReviewInput(status='approved',
        note='Live payout account verified for isolated browser QA.',linked_account_id='acc_liveBrowserVerified'))
    click('#ref-tab-browse')
    until("Boolean(document.querySelector('.ref-job-choice'))")
    click('.ref-job-choice')
    click('.ref-toolbar button')
    until("document.querySelector('.ref-detail-actions button')?.textContent==='Refer me ↗' && !document.querySelector('.ref-detail-actions button').disabled")
    click('.ref-detail-actions button')
    until("Boolean(document.querySelector('.ref-checkout'))")
    assert evaluate("document.querySelector('.ref-checkout > .ref-button').textContent==='Pay ₹25 & unlock contact'")
    assert not evaluate("document.querySelector('.ref-checkout').textContent.includes('sample')")
    assert evaluate("document.querySelector('.ref-checkout > .ref-button').disabled")
    evaluate("window.Razorpay=class {constructor(options){window.__qaLiveCheckout=options;}on(){}open(){window.__qaLiveOpened=true;}}")
    click('.ref-checkout input[type=checkbox]')
    click('.ref-checkout > .ref-button')
    until('window.__qaLiveOpened===true')
    assert evaluate('window.__qaLiveCheckout.key')=='rzp_live_browser'
    assert evaluate('window.__qaLiveCheckout.order_id')=='order_liveBrowserCheckout'
    assert fixture.service._gateway.call_count==2
    with fixture.service._connect() as db:
        row=db.execute('SELECT * FROM referral_requests').fetchone()
        assert row['payout_mode']=='wallet' and row['status']=='awaiting_payment'
    assert evaluate('window.__qaErrors') == [], evaluate('window.__qaErrors')
    print('PASS: sample lifecycle, cleanup, live payout verification guard, consent, mocked live Razorpay checkout, desktop/mobile layouts, and no browser errors. No real payments created.')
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
    assert profile.is_relative_to(qa) and profile.name.startswith('sample-payment-edge-profile-')
    shutil.rmtree(profile, ignore_errors=True)
