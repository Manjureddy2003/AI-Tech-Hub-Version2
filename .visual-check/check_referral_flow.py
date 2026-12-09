import base64
import json
import os
import shutil
import socket
import stat
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import websocket

qa = Path(__file__).resolve().parent
profile = Path(tempfile.mkdtemp(prefix="edge-profile-", dir=qa)).resolve()
assert profile.is_relative_to(qa)
with socket.socket() as listener:
    listener.bind(("127.0.0.1", 0))
    port = listener.getsockname()[1]
browser = subprocess.Popen([
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "--headless=new", "--disable-gpu", "--disable-extensions", "--no-first-run", "--no-default-browser-check",
    f"--remote-debugging-port={port}", "--remote-allow-origins=*", f"--user-data-dir={profile}", "about:blank",
], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
ws = None
counter = 0
try:
    for attempt in range(60):
        try:
            tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=1))
            page = next((t for t in tabs if t.get("type") == "page"), None)
            if page:
                break
        except Exception:
            time.sleep(.2)
    else:
        raise RuntimeError("Headless browser did not start.")
    ws = websocket.create_connection(page["webSocketDebuggerUrl"], timeout=20, suppress_origin=True)

    def cdp(method, params=None):
        global counter
        counter += 1
        ws.send(json.dumps({"id": counter, "method": method, "params": params or {}}))
        while True:
            result = json.loads(ws.recv())
            if result.get("id") == counter:
                if "error" in result:
                    raise RuntimeError(result["error"])
                return result.get("result", {})

    def evaluate(expression):
        response = cdp("Runtime.evaluate", {"expression": expression, "returnByValue": True, "awaitPromise": True})
        if "exceptionDetails" in response:
            raise RuntimeError(response["exceptionDetails"])
        return response["result"].get("value")

    def until(expression):
        for attempt in range(60):
            if evaluate(expression):
                return
            time.sleep(.2)
        raise AssertionError(expression)

    def click(selector):
        evaluate(f"document.querySelector({json.dumps(selector)}).click()")
        time.sleep(.2)

    def screenshot(name):
        evaluate("scrollTo(0,0)")
        time.sleep(.2)
        result = cdp("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False})
        (qa / name).write_bytes(base64.b64decode(result["data"]))

    cdp("Page.enable")
    cdp("Page.addScriptToEvaluateOnNewDocument", {"source": r"""
        localStorage.setItem('ai-career-hub-auth-token','visual-check');
        localStorage.setItem('ai-tech-hub-theme','dark');
        localStorage.setItem('referral-mode-100','looking');
        const job = { id: 1, employee_id: 200, employee_name: 'Verified Employee', company: 'Capco', title: 'Software Engineer', job_id: 'CAP-1042', location: 'Bengaluru · Hybrid', eligibility: 'experienced', job_url: 'https://example.com/jobs/CAP-1042', description: 'Build reliable Python APIs and data workflows.\n\nRequirements\n• Python, SQL, and REST APIs\n• 2+ years of professional experience\n• Clear communication and collaboration' };
        const ownJob = { ...job, id: 2, employee_id: 100, employee_name: 'Manu', title: 'Data Engineer', job_id: 'CAP-1043', active: 1 };
        const wallet = { currency: 'INR', available: 5000, pending: 2500, processing: 0, withdrawn: 0, total_earned: 7500, credits: [{ request_id: 5, title: 'Data Engineer', company: 'Capco', job_id: 'CAP-1043', amount: 5000, state: 'available', note: '' }], withdrawals: [] };
        const fixture = { profile: { user_id: 100, name: 'Manu', role: 'both', experience: 'experienced', contact_email: 'manu@example.com', contact_phone: '+919876543210', profile_url: 'https://example.com/profile', status: 'approved', employee_status: 'approved', company: 'Capco', company_email: 'manu@capco.example', linked_account_id: 'acc_visual123', evidence_url: 'https://example.com/evidence', verification_note: 'Visual QA profile.' }, is_admin: false, requests: [], my_listings: [ownJob], wallet, prices: { fresher: 2500, experienced: 5000 } };
        const original = fetch.bind(window);
        window.fetch = async (input, options={}) => {
            const url = typeof input === 'string' ? input : input.url;
            if (!url.includes('/api/v1/')) return original(input,options);
            let data = {};
            if (url.includes('/auth/me')) data = { id:100, name:'Manu', email:'manu@example.com' };
            else if (url.includes('/payments/access')) data = { access:{} };
            else if (url.includes('/referrals/dashboard')) data = fixture;
            else if (url.includes('/referrals/listings')) data = { listings:[job,ownJob] };
            else if (url.endsWith('/referrals/orders')) data = { order_id:'order_visual123', amount:5000, currency:'INR', key_id:'rzp_test_visual', title:job.title };
            else if (url.endsWith('/referrals/verify')) {
                fixture.requests = [{ id:1, listing_id:1, applicant_id:100, employee_id:200, title:job.title, job_id:job.job_id, company:job.company, employee_name:job.employee_name, status:'paid', payment_status:'captured', amount:5000, created_at:new Date().toISOString() }];
                data = { captured:true, request_id:1, message:'Contact unlocked.' };
            }
            else if (url.endsWith('/requests/1/contact')) data = { name:'Verified Employee', email:'employee@example.com', phone:'+919123456789', profile_url:'https://example.com/employee' };
            else if (url.endsWith('/wallet/withdraw')) {
                wallet.available=0; wallet.withdrawn=5000; wallet.credits[0].state='released';
                wallet.withdrawals=[{ id:'wd_visual', amount:5000, status:'released', note:'Released to your verified account; bank settlement follows the provider schedule.', created_at:new Date().toISOString() }];
                data={ message:wallet.withdrawals[0].note, wallet };
            }
            else if (url.includes('/wallet')) data={...wallet,warnings:[]};
            return new Response(JSON.stringify(data), {status:200,headers:{'Content-Type':'application/json'}});
        };
        window.Razorpay = class { constructor(options) { this.options=options; } on() {} open() { this.options.handler({razorpay_order_id:'order_visual123',razorpay_payment_id:'pay_visual123',razorpay_signature:'a'.repeat(64)}); } };
    """})
    cdp("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 1150, "deviceScaleFactor": 1, "mobile": False})
    cdp("Page.navigate", {"url": "http://127.0.0.1:5176/#referrals"})
    until("Boolean(document.querySelector('.ref-job-choice'))")
    assert not evaluate("Boolean(document.querySelector('.ref-job-detail'))")
    click(".ref-job-choice")
    until("Boolean(document.querySelector('.ref-job-detail'))")
    evaluate("Promise.race([document.fonts.ready.then(() => true), new Promise(r => setTimeout(() => r(false),3000))])")
    assert evaluate("document.querySelector('.ref-job-detail').innerText.includes('CAP-1042')")
    assert evaluate("document.querySelector('.ref-job-detail').innerText.includes('Job description')")
    assert not evaluate("document.body.innerText.includes('employee@example.com')")
    screenshot("referrals-looking-1440.png")
    click(".ref-detail-actions .ref-button")
    until("Boolean(document.querySelector('.ref-checkout'))")
    assert evaluate("document.querySelector('.ref-checkout').innerText.includes('₹50')")
    assert evaluate("document.querySelector('.ref-checkout > .ref-button').disabled")
    click(".ref-checkout input[type=checkbox]")
    click(".ref-checkout > .ref-button")
    until("Boolean(document.querySelector('.ref-contact'))")
    assert evaluate("document.querySelector('.ref-contact').innerText.includes('employee@example.com')")
    assert evaluate("document.querySelector('.ref-contact a[href^=tel]').getAttribute('href') === 'tel:+919123456789'")
    click(".ref-mode-switch button:nth-child(2)")
    until("Boolean(document.querySelector('.ref-employee-layout'))")
    assert evaluate("document.querySelector('.ref-employee-layout form').innerText.includes('Job ID')")
    assert evaluate("document.querySelector('.ref-employee-layout form').innerText.includes('Job description (JD)')")
    screenshot("referrals-giving-1440.png")
    click("#ref-tab-wallet")
    until("Boolean(document.querySelector('.ref-wallet-balance'))")
    screenshot("referrals-wallet-1440.png")
    click(".ref-wallet-balance .ref-button")
    until("Boolean(document.querySelector('.ref-checkout'))")
    assert evaluate("document.querySelector('.ref-checkout button').disabled")
    click(".ref-checkout input[type=checkbox]")
    evaluate("document.querySelector('.ref-checkout form, form.ref-checkout').requestSubmit()")
    until("document.querySelector('.ref-wallet-balance strong').innerText === '₹0'")
    assert evaluate("document.body.innerText.includes('bank settlement pending')")
    assert not evaluate("document.body.innerText.includes('Bank settlement confirmed')")
    for width in [1920,1440,1280,1240,1024,768,390]:
        cdp("Emulation.setDeviceMetricsOverride", {"width":width,"height":1150,"deviceScaleFactor":1,"mobile":False})
        for mode_selector in [".ref-mode-switch button:first-child", ".ref-mode-switch button:nth-child(2)"]:
            click(mode_selector)
            evaluate("scrollTo(0,0)")
            assert evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        click("#ref-tab-wallet")
        assert evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        if width == 390:
            screenshot("referrals-wallet-390.png")
            click(".ref-mode-switch button:first-child")
            screenshot("referrals-looking-390.png")
    print("PASS: role switching, job ID/JD, consent before payment, captured-payment contact unlock, private phone link, job-post form, wallet withdrawal consent, pending bank settlement, and 7 responsive widths.", flush=True)
finally:
    if ws:
        try:
            cdp("Browser.close")
        except Exception:
            pass
        ws.close()
    try:
        browser.wait(timeout=5)
    except subprocess.TimeoutExpired:
        browser.terminate()
        browser.wait(timeout=5)
    def clear_readonly(function, path, exception):
        os.chmod(path, stat.S_IWRITE)
        function(path)
    try:
        shutil.rmtree(chr(92) * 2 + '?' + chr(92) + str(profile), onexc=clear_readonly)
    except OSError:
        print("Temporary profile cleanup pending.", flush=True)
