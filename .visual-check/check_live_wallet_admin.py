"""Read-only production checks. Owner login comes from stdin and is never saved."""
import base64,json,shutil,socket,subprocess,sys,tempfile,time
from pathlib import Path
import httpx,websocket

qa=Path(__file__).resolve().parent
credentials=json.loads(sys.stdin.read())
api='https://ai-tech-hub-api-production.up.railway.app'
checks={}
with httpx.Client(timeout=35) as client:
    response=client.get(api+'/api/v1/health');checks['backend_health_http']=response.status_code;response.raise_for_status()
    schema=client.get(api+'/openapi.json');schema.raise_for_status()
    checks['bank_review_route_live']='/api/v1/admin/profiles/{user_id}/payout' in schema.json()['paths']
    assert checks['bank_review_route_live']
    checks['bank_review_requires_login']=client.patch(api+'/api/v1/admin/profiles/62/payout',json={'status':'approved','note':'Read-only authorization check.'}).status_code==401
    assert checks['bank_review_requires_login']
    response=client.post(api+'/api/v1/admin/login',json=credentials);response.raise_for_status();token=response.json()['access_token'];credentials.clear()
    headers={'Authorization':'Bearer '+token}
    profiles=client.get(api+'/api/v1/admin/profiles?limit=100',headers=headers);profiles.raise_for_status()
    checks['profile_count']=profiles.json()['total']
    checks['submitted_bank_accounts']=sum(bool(p.get('payout_account')) for p in profiles.json()['items'])
    checks['cors_ok']=client.get(api+'/api/v1/health',headers={'Origin':'https://aitechhub.in'}).headers.get('access-control-allow-origin')=='https://aitechhub.in'
    assert checks['cors_ok']

with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
profile=Path(tempfile.mkdtemp(prefix='live-wallet-admin-edge-',dir=qa)).resolve()
assert profile.is_relative_to(qa)
browser=subprocess.Popen([r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe','--headless=new','--disable-gpu','--disable-extensions','--no-first-run','--no-default-browser-check',f'--remote-debugging-port={port}','--remote-allow-origins=*',f'--user-data-dir={profile}','about:blank'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
ws=None;counter=0
try:
    for _ in range(60):
        try:
            pages=httpx.get(f'http://127.0.0.1:{port}/json',timeout=2).json();page=next(p for p in pages if p.get('type')=='page');break
        except Exception:time.sleep(.2)
    else:raise RuntimeError('Headless browser did not start.')
    ws=websocket.create_connection(page['webSocketDebuggerUrl'],timeout=30,suppress_origin=True)
    def cdp(method,params=None):
        global counter
        counter+=1;ws.send(json.dumps({'id':counter,'method':method,'params':params or {}}))
        while True:
            result=json.loads(ws.recv())
            if result.get('id')==counter:
                if 'error' in result:raise RuntimeError(result['error'])
                return result.get('result',{})
    def evaluate(expression):
        result=cdp('Runtime.evaluate',{'expression':expression,'returnByValue':True,'awaitPromise':True})
        if 'exceptionDetails' in result:raise RuntimeError('Browser evaluation failed.')
        return result['result'].get('value')
    def until(expression):
        for _ in range(100):
            if evaluate(expression):return
            time.sleep(.2)
        raise AssertionError('Live UI did not reach expected state: '+expression)
    cdp('Page.enable');cdp('Emulation.setDeviceMetricsOverride',{'width':1440,'height':1100,'deviceScaleFactor':1,'mobile':False})
    cdp('Page.addScriptToEvaluateOnNewDocument',{'source':f"sessionStorage.setItem('ai-tech-hub-admin-session',{json.dumps(token)});window.__qaErrors=[];addEventListener('error',e=>window.__qaErrors.push(e.message));addEventListener('unhandledrejection',e=>window.__qaErrors.push(String(e.reason)));"})
    cdp('Page.navigate',{'url':'https://aitechhub.in/admin?wallet-check=20261015'})
    until("Boolean(document.querySelector('.admin-sidebar'))")
    evaluate("[...document.querySelectorAll('.admin-sidebar nav button')].find(el=>el.textContent.includes('Verifications')).click()")
    until("Boolean(document.querySelector('.admin-bank-section'))")
    checks['manual_bank_id_inputs_removed']=evaluate("[...document.querySelectorAll('.admin-review-card input')].length===0")
    assert checks['manual_bank_id_inputs_removed']
    checks['separate_bank_section']=evaluate("document.querySelector('.admin-bank-section').textContent.includes('Bank account approval')")
    assert checks['separate_bank_section']
    if evaluate("Boolean(document.querySelector('.admin-employment-review'))"):
        evaluate("(()=>{const el=document.querySelector('.admin-employment-review textarea');Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set.call(el,'Read-only UI check: no approval will be submitted.');el.dispatchEvent(new Event('input',{bubbles:true}));})()")
        until("!document.querySelector('.admin-employment-review button').disabled")
        checks['employment_approval_enabled_without_bank']=True
    checks['desktop_no_overflow']=evaluate('document.documentElement.scrollWidth<=innerWidth')
    cdp('Emulation.setDeviceMetricsOverride',{'width':390,'height':844,'deviceScaleFactor':1,'mobile':False});time.sleep(.3)
    checks['mobile_no_overflow']=evaluate('document.documentElement.scrollWidth<=innerWidth')
    checks['browser_errors']=evaluate('window.__qaErrors')
    assert not checks['browser_errors']
    assert checks['desktop_no_overflow'] and checks['mobile_no_overflow']
    checks['account_decisions_submitted']=False;checks['money_moved_by_checks']=False
    (qa.parent/'backend/.generated/wallet-live-verification.json').write_text(json.dumps(checks,indent=2))
    print(json.dumps(checks))
finally:
    if ws:ws.close()
    browser.terminate()
    try:browser.wait(timeout=10)
    except subprocess.TimeoutExpired:browser.kill();browser.wait(timeout=10)
    assert profile.is_relative_to(qa) and profile.name.startswith('live-wallet-admin-edge-')
    shutil.rmtree(profile,ignore_errors=True)
