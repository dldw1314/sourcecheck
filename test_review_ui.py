import json
from pathlib import Path

def main():
    from playwright.sync_api import sync_playwright, expect
    base='https://dldw1314.github.io/sourcecheck/'
    import sys
    if '--stage' in sys.argv:
     from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
     from functools import partial
     import threading
     server=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory='site/dist'))
     threading.Thread(target=server.serve_forever,daemon=True).start()
     base=f'http://127.0.0.1:{server.server_port}/'
    rows=sum([json.loads(Path(f+'-evidence.json').read_text())['cases'] for f in ['scope','integrity','retest']],[])
    current=[r for r in json.loads(Path('review-evidence.json').read_text())['cases'] if r['result']]
    rows=current+rows[:2]+[r for r in rows if r['result']['kind']=='quote'][:1]
    with sync_playwright() as pw:
     b=pw.chromium.launch(channel='chrome',headless=True)
     errors=[]
     for zone,w in [('Asia/Shanghai',390),('America/Los_Angeles',1366)]:
      ctx=b.new_context(timezone_id=zone,viewport={'width':w,'height':840})
      pages=[]
      for row in rows:
       p=ctx.new_page()
       p.on('pageerror',lambda e:errors.append(str(e)))
       p.goto(base+'?case='+row['id'],wait_until='commit')
       pages.append(p)
       if len(pages)%2==0: p.wait_for_timeout(1300)
      for p,row in zip(pages,rows):
       r=row['result']
       box=p.locator('#recorded')
       try:
        if row not in current:
            expect(p.locator('#status')).to_contain_text('archived',timeout=55000)
            assert box.is_hidden()
            print(zone,'archived PASS')
            continue
        box.wait_for(timeout=55000)
        s=box.inner_text()
        assert ('Legacy record' in s)==(row not in current),s
        expected=[{'INSUFFICIENT':'Uncertain','CONTRADICTED':'False','SUPPORTED':'True'}[r['verdict']]]
        if r['kind']=='football':
         expected+=r['names']+[r['kickoff'],'Premier League','2–1']
         expected+=['no longer matches'] if r.get('reason') else ['Home 3']
        else: expected+=[r['query']]
        assert all(x in s for x in expected),s
        assert box.get_by_text("Shareable record", exact=True).get_attribute("href").startswith(base+"?case="+row["id"]+"&contract=")
        assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
        p.locator('#claim').fill('Trump posted "        " on 2026-12-11')
        assert box.is_hidden() and '?case=' not in p.url
        p.click('#verify')
        expect(p.locator('#status')).to_contain_text('No transaction sent')
        p.locator('#claim').fill('Is it sunny in Shanghai today?')
        p.click('#verify')
        expect(p.locator('#status')).to_contain_text('No transaction sent')
        print(zone,r['kind'],r['verdict'],'PASS')
       except Exception as e:
        errors.append((zone,r['kind'],str(e)[:260],p.locator('#status').inner_text()[:120]))
        print(errors[-1])
      ctx.close()
     p=b.new_page()
     p.add_init_script("""window.walletCalls=[];window.ethereum={isMetaMask:true,request:async({method})=>{walletCalls.push(method);throw {code:4001}}}""")
     p.goto(base)
     p.locator('#wallet').click()
     p.get_by_role('button',name='Cancel',exact=True).click(timeout=4000)
     expect(p.locator('#status')).to_contain_text('canceled')
     p.locator('#wallet').click()
     p.get_by_role('button',name='MetaMask').click()
     expect(p.locator('#status')).to_contain_text('declined')
     print('wallet cancel + reject',p.evaluate('walletCalls'))
     assert p.evaluate('walletCalls')==['eth_requestAccounts']
     saved=dict(contract=json.loads(Path('site/dist/network.json').read_text())['address'],hash=rows[0]['tx'],id=rows[0]['id'])
     p.evaluate("s=>sessionStorage.setItem('sourcecheck:pending-v2',JSON.stringify({...s,contract:'0x'+'1'.repeat(40)}))",saved)
     p.reload()
     expect(p.locator('#verify')).to_be_enabled()
     assert p.evaluate("sessionStorage.getItem('sourcecheck:pending-v2')") is None
     p.evaluate("s=>sessionStorage.setItem('sourcecheck:pending-v2',JSON.stringify(s))",saved)
     p.reload()
     expect(p.locator('#resume')).to_be_visible()
     print('pending reload PASS')
     b.close()
     assert not errors,errors

if __name__=="__main__":
    main()
