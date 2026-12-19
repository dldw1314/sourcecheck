from verify_studio import *
from urllib.request import urlopen
root = "https://fantasy.premierleague.com/api/"
def fetch(path):
    return json.load(urlopen(root+path,timeout=30))
teams = {t['id']:t['name'] for t in fetch('bootstrap-static/')['teams']}
f = next(f for f in fetch('fixtures/?event=14') if f['team_h']==16 and f['finished'])
a,b=f['team_h'],f['team_a']
address=json.loads(Path('site/dist/network.json').read_text())['address']
assert address.lower()!='0xaaa75adc69950a59b87cc1071028c64e6e78425e'
def run(mode):
    account=create_account()
    c=create_client(chain=studionet,account=account)
    nonce=uuid4().hex
    k=f['kickoff_time']
    if mode=='changed':
        k=k[:14]+str((int(k[14:16])+1)%60).zfill(2)+k[16:]
    args=[nonce,14,f['id'],f['code'],a,k,[2,1],3,b,[teams[a],teams[b]]]
    call=dict(address=address,function_name='verify_score',args=args)
    h=c.write_contract(**call,fees=fee_args(c.estimate_transaction_fees()))
    print(mode,h,flush=True)
    row=receipt_for(address,dict(tx=h,id=account.address.lower()+'-'+nonce,expected='INSUFFICIENT' if mode=='changed' else 'SUPPORTED' if [f['team_h_score'],f['team_a_score']]==[2,1] else 'CONTRADICTED'))
    print(row,flush=True)
    r=row['result']
    assert r['kickoff']==k and r['names']==args[-1] and r['opponent']==b and r['verdict']==row['expected']
    if mode=='changed':assert r['reason']=='kickoff_changed'
    return row
with ThreadPoolExecutor(2) as pool:
    rows=list(pool.map(run,['changed','normal']))
Path('scope-evidence.json').write_text(json.dumps(dict(address=address,cases=rows),indent=2))
