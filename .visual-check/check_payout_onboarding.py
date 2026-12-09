"""End-to-end sample checkout QA using an isolated temporary database."""
import base64
import json
import os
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
from fastapi import HTTPException

qa = Path(__file__).resolve().parent
frontend_url = os.environ.get('PAYOUT_QA_FRONTEND_URL', 'http://127.0.0.1:5181').rstrip('/')
sys.path.insert(0, str(qa.parent))
from backend.tests.test_payout_onboarding import PayoutOnboardingTests
from backend.app.api.routes.auth import router as auth_router
from backend.app.api.routes.payments import router as payment_router
from backend.app.services.payment_service import get_payment_service
from backend.app.models.referrals import ReferralReviewInput


def free_port():
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        return listener.getsockname()[1]


scenario = PayoutOnboardingTests()
scenario.setUp()
with scenario.service._connect() as db:
    db.execute("UPDATE referral_profiles SET status='pending',employee_status='pending',linked_account_id='' WHERE user_id=?", (scenario.employee.id,))
failure = HTTPException(502, 'Mocked bank detail rejection')
failure.provider_status = 400
failure.provider_field = 'legal_info.pan'
failure.provider_error_kind = 'validation'
scenario.service._gateway.side_effect = failure
scenario.submit()
with scenario.service._connect() as db:
    db.execute("UPDATE referral_payout_accounts SET note=? WHERE user_id=?",
               ('Razorpay did not accept payout setup. Check your details; an admin may need to enable Route for this merchant.', scenario.employee.id))
scenario.service._gateway.reset_mock()
scenario.service._gateway.side_effect = scenario.gateway
fixture = scenario.fixture
app = fixture.app
app.include_router(auth_router, prefix='/api/v1')
app.include_router(payment_router, prefix='/api/v1')
app.dependency_overrides[get_payment_service] = lambda: fixture.payments
app.add_middleware(CORSMiddleware, allow_origins=['*'], allow_methods=['*'], allow_headers=['*'])
api_port = free_port()
server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=api_port, log_level='error'))
thread = threading.Thread(target=server.run, daemon=True)
thread.start()
profile = Path(tempfile.mkdtemp(prefix='payout-onboarding-edge-profile-', dir=qa)).resolve()
assert profile.is_relative_to(qa) and profile.name.startswith('payout-onboarding-edge-profile-')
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
        if name.startswith('wallet-shortcut-'):
            evaluate("document.querySelector('.ref-wallet-shortcut').scrollIntoView({block:'center',behavior:'instant'})")
            time.sleep(.2)
        if name.startswith('payout-'):
            evaluate("document.querySelector('.ref-payout-setup').scrollIntoView({block:'start',behavior:'instant'});scrollBy({top:-110,behavior:'instant'})")
            time.sleep(.2)
        assert evaluate('document.documentElement.scrollWidth <= innerWidth'), f'Overflow at {width}px'
        result = cdp('Page.captureScreenshot', {'format': 'png', 'captureBeyondViewport': False})
        (qa / name).write_bytes(base64.b64decode(result['data']))

    cdp('Page.enable')
    cdp('Page.bringToFront')
    cdp('Emulation.setFocusEmulationEnabled', {'enabled':True})
    cdp('Page.addScriptToEvaluateOnNewDocument', {'source': f"""
        if(!localStorage.getItem('ai-career-hub-auth-token')) localStorage.setItem('ai-career-hub-auth-token', {json.dumps(fixture.employee_token)});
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

    cdp('Page.navigate', {'url': frontend_url + '/admin'})
    until("Boolean(document.querySelector('.admin-login-card'))")
    fill('input[type=email]', 'admin@example.com')
    fill('input[type=password]', 'sample-admin-password')
    evaluate("document.querySelector('.admin-login-card form').requestSubmit()")
    until("Boolean(document.querySelector('.admin-sidebar'))")
    click_text('.admin-sidebar nav button span', 'Verifications')
    until("document.querySelector('.admin-bank-section')?.textContent.includes('Correct bank details')")
    assert evaluate("document.querySelector('.admin-bank-section').textContent.includes('saved bank/PAN details were removed')")
    assert not evaluate("[...document.querySelectorAll('.admin-bank-section button')].some(b=>b.textContent==='Check bank status')")
    assert evaluate("document.querySelector('.admin-bank-review button').disabled")
    screenshot('admin-payout-failed-recovery-1440.png')
    screenshot('admin-payout-failed-recovery-390.png', 390, 844)
    cdp('Page.navigate', {'url': frontend_url + '/#referrals'})
    until("Boolean(document.querySelector('.ref-mode-switch'))")
    click('.ref-mode-switch button:nth-child(2)')
    until("document.querySelector('.ref-wallet-shortcut')?.textContent.includes('Set up wallet') && !document.querySelector('.ref-wallet-shortcut').disabled")
    screenshot('wallet-shortcut-1440.png')
    screenshot('wallet-shortcut-390.png',390,844)
    click('.ref-wallet-shortcut')
    until("Boolean(document.querySelector('.ref-payout-form')) && document.querySelector('#ref-tab-wallet').getAttribute('aria-selected')==='true'")
    click_text('.ref-payout-form button', 'Cancel')
    until("!document.querySelector('.ref-payout-form')")
    evaluate("document.querySelector('.ref-wallet-shortcut').focus()")
    assert evaluate("document.activeElement.matches('.ref-wallet-shortcut')")
    cdp('Input.dispatchKeyEvent', {'type':'keyDown','key':'Enter','code':'Enter','windowsVirtualKeyCode':13,'nativeVirtualKeyCode':13,'text':'\r','unmodifiedText':'\r'})
    cdp('Input.dispatchKeyEvent', {'type':'keyUp','key':'Enter','code':'Enter','windowsVirtualKeyCode':13})
    until("Boolean(document.querySelector('.ref-payout-form'))")
    for field,value in scenario.body.items():
        if field!='consent':
            fill(f'.ref-payout-form [name="{field}"]',value)
    fill('.ref-payout-form [name=account_number_confirmation]','999999999999')
    until("!document.querySelector('.ref-payout-form [name=account_number_confirmation]').checkValidity()")
    fill('.ref-payout-form [name=account_number_confirmation]',scenario.body['account_number'])
    until("document.querySelector('.ref-payout-form [name=account_number_confirmation]').checkValidity()")
    assert evaluate("document.querySelector('.ref-payout-form button').disabled")
    screenshot('payout-form-1440.png')
    screenshot('payout-form-390.png',390,844)
    fixture.service._gateway.assert_not_called()
    failure = HTTPException(502, 'Mocked linked-account API access rejection')
    failure.provider_status = 400
    failure.provider_error_kind = 'route_access'
    fixture.service._gateway.side_effect = failure
    click('.ref-payout-form input[type=checkbox]')
    evaluate("document.querySelector('.ref-payout-form').requestSubmit()")
    until("!document.querySelector('.ref-payout-form')")
    until("document.querySelector('.ref-payout-setup')?.textContent.includes('Payout setup needs administrator action')")
    assert evaluate("document.querySelector('.ref-payout-setup').textContent.includes('Integration Manager')")
    assert evaluate("[...document.querySelectorAll('.ref-payout-setup button')].some(b=>b.textContent==='Retry saved setup' && !b.disabled)")
    assert not evaluate("[...document.querySelectorAll('.ref-payout-setup button')].some(b=>b.textContent==='Correct bank details')")
    screenshot('payout-configuration-recovery-1440.png')
    screenshot('payout-configuration-recovery-390.png', 390, 844)
    original_request = fixture.service._gateway.call_args
    cdp('Page.navigate', {'url': frontend_url + '/admin'})
    until("Boolean(document.querySelector('.admin-sidebar'))")
    click_text('.admin-sidebar nav button span', 'Verifications')
    until("document.querySelector('.admin-bank-section')?.textContent.includes('Setup blocked by configuration')")
    assert evaluate("document.querySelector('.admin-bank-review button').disabled")
    screenshot('admin-payout-configuration-recovery-1440.png')
    fixture.service._gateway.side_effect = scenario.gateway
    click_text('.admin-bank-section button', 'Retry saved setup')
    until("!document.querySelector('.admin-loading') && document.querySelector('.admin-bank-section')?.textContent.includes('verification pending')")
    assert fixture.service._gateway.call_args == original_request
    cdp('Page.navigate', {'url': frontend_url + '/#referrals'})
    until("Boolean(document.querySelector('.ref-mode-switch'))")
    click('.ref-mode-switch button:nth-child(2)')
    click('#ref-tab-wallet')
    until("document.querySelector('.ref-payout-setup')?.textContent.includes('Bank verification pending')")
    for _ in range(50):
        if fixture.service.payout.summary(fixture.employee.id)['provider_status']=='verification_pending':
            break
        time.sleep(.1)
    else:
        raise AssertionError('Mocked background payout setup did not finish.')
    click_text('.ref-payout-setup button','Check bank status')
    until("document.querySelector('.ref-payout-setup')?.textContent.includes('Bank verification pending')")
    assert evaluate("document.querySelector('.ref-wallet-shortcut').textContent.includes('View wallet status')")
    assert evaluate("!document.querySelector('.ref-wallet-shortcut').textContent.includes('Set up wallet')")
    assert sum(call.args[:2]==('POST','/accounts') for call in fixture.service._gateway.call_args_list)==2
    assert evaluate("document.querySelector('.ref-payout-setup').textContent.includes('9012')")
    assert not evaluate(f"document.body.innerText.includes({json.dumps(scenario.body['account_number'])})")
    assert not evaluate(f"document.body.innerText.includes({json.dumps(scenario.body['pan'])})")
    screenshot('payout-verification-pending-390.png',390,844)
    cdp('Page.navigate',{'url':frontend_url + '/admin'})
    until("Boolean(document.querySelector('.admin-sidebar'))")
    click_text('.admin-sidebar nav button span','Verifications')
    until("document.querySelectorAll('.admin-review-card').length===2")
    evaluate("[...document.querySelectorAll('.admin-review-card')].find(card=>card.querySelector('h3').textContent==='Employee').dataset.qa='payout'")
    assert evaluate("document.querySelectorAll('[data-qa=payout] input').length") == 0
    assert evaluate("document.querySelector('[data-qa=payout] .admin-bank-review button').disabled")
    fill('[data-qa=payout] .admin-employment-review textarea','Employment evidence checked independently of bank verification.')
    until("!document.querySelector('[data-qa=payout] .admin-employment-review button').disabled")
    screenshot('admin-employment-bank-pending-1440.png')
    evaluate("document.querySelector('[data-qa=payout] .admin-employment-review').requestSubmit()")
    until("!document.querySelector('.admin-loading') && [...document.querySelectorAll('.admin-review-card')].some(card=>card.querySelector('h3').textContent==='Employee' && !card.querySelector('.admin-employment-review'))")
    assert fixture.service.dashboard(fixture.employee)['profile']['employee_status'] == 'approved'
    assert not fixture.service.dashboard(fixture.employee)['payout_ready']
    evaluate("[...document.querySelectorAll('.admin-review-card')].find(card=>card.querySelector('h3').textContent==='Employee').dataset.qa='payout'")
    assert not evaluate(f"document.body.innerText.includes({json.dumps(scenario.body['account_number'])})")
    assert not evaluate(f"document.body.innerText.includes({json.dumps(scenario.body['pan'])})")
    scenario.bank_status='verified'
    click_text('[data-qa=payout] button','Check bank status')
    until("!document.querySelector('.admin-loading') && [...document.querySelectorAll('.admin-review-card')].some(card=>card.querySelector('h3').textContent==='Employee' && card.textContent.includes('Bank verified'))")
    evaluate("[...document.querySelectorAll('.admin-review-card')].find(card=>card.querySelector('h3').textContent==='Employee').dataset.qa='payout'")
    fill('[data-qa=payout] .admin-bank-review textarea','Bank account holder evidence checked.')
    until("document.querySelector('[data-qa=payout] .admin-bank-review button') && !document.querySelector('[data-qa=payout] .admin-bank-review button').disabled")
    screenshot('admin-payout-verified-1440.png')
    screenshot('admin-payout-verified-390.png',390,844)
    evaluate("document.querySelector('[data-qa=payout] .admin-bank-review').requestSubmit()")
    until("document.querySelector('.admin-notice')?.textContent.includes('approved') && !document.querySelector('.admin-loading')")
    assert fixture.service.payout.summary(fixture.employee.id)['status']=='approved'
    cdp('Page.navigate',{'url':frontend_url + '/#referrals'})
    until("Boolean(document.querySelector('.ref-mode-switch'))")
    click('.ref-mode-switch button:nth-child(2)')
    click('#ref-tab-wallet')
    until("document.querySelector('.ref-payout-setup')?.textContent.includes('Payouts approved')")
    assert not evaluate("document.querySelector('.ref-payout-setup').textContent.includes('Awaiting administrator review')")
    assert evaluate("document.querySelector('.ref-wallet-shortcut').textContent.includes('Open wallet')")
    assert evaluate("document.querySelector('.ref-wallet-shortcut').textContent.includes('Bank account ready')")
    click('.ref-wallet-shortcut')
    assert not evaluate("Boolean(document.querySelector('.ref-payout-form'))")
    screenshot('payout-approved-1440.png')
    screenshot('payout-approved-390.png',390,844)
    assert evaluate('window.__qaErrors')==[],evaluate('window.__qaErrors')
    print('PASS: legacy failed setup recovery, Route access guidance, wallet/admin retry actions, identical saved request on admin retry, wallet setup shortcut, confirmation/consent, independent employment approval, masked bank review, automatic account linking, approved wallet, desktop/mobile layouts. Provider operations were mocked; no live account or payment created.')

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
    scenario.doCleanups()
    assert profile.is_relative_to(qa) and profile.name.startswith('payout-onboarding-edge-profile-')
    shutil.rmtree(profile, ignore_errors=True)
