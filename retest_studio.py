"""Run from the repo root. Default reads only. --send funds temporary StudioNet accounts."""
import sys, json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4
from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet

address="0xaeD4987c2b80C952CF4759327DaBcE788d0AAa03"
out=Path("retest-evidence.json")
def load(name):
    return json.loads(Path(name).read_text())
jobs=[]
for file in ["scope-evidence.json","integrity-evidence.json"]:
    data=load(file)
    assert data["address"]==address
    for old in data["cases"]:
        r=old["result"]
        if r["kind"]=="football":
            method="verify_score"
            args=[r["event"],r["fixture_id"],r["code"],r["team"],r["kickoff"],r["claimed_scores"],3,r["opponent"],r["names"]]
        elif r["kind"]=="web":
            method,args="verify_web",[r["query"],r["sources"],False]
        else:
            method,args="verify_quote",[r["post_id"],r["day"],r["query"]]
        jobs.append((method,args,r))

def run(i):
    method,args,old=jobs[i]
    account=create_account()
    c=create_client(chain=studionet,account=account)
    path=Path(f".retest-{i}.json")
    if out.exists():
        row=load(out)["cases"][i]
    elif path.exists():
        row=load(path)
    else:
        if sys.argv[1:]!=["--send"]:
            raise RuntimeError("No archived receipt")
        c.fund_account(account.address,10**18)
        nonce=uuid4().hex
        est=c.estimate_transaction_fees()
        fees={k:est[k] for k in ("distribution","feeValue","messageAllocations") if k in est}
        h=c.write_contract(address=address,function_name=method,args=[nonce,*args],fees=fees)
        row=dict(tx=h,id=account.address.lower()+"-"+nonce,method=method,expected=old["verdict"])
        path.write_text(json.dumps(row))
    print(i,row["tx"],flush=True)
    receipt=c.wait_for_transaction_receipt(row["tx"],wait_until="finalized",interval=4000,retries=115)
    life=receipt["lifecycle"]
    d=c.read_contract(address=address,function_name="get_case",args=[row["id"]])
    keys=["kind","verdict","sources","source"]
    if old["kind"]=="football":
        keys+=["competition","event","fixture_id","code","team","opponent","names","kickoff","claimed_scores","reason","home_score","away_score"]
    else:
        keys+=["query","day","post_id"]
    passed=(life["state"]=="finalized" and life["outcome"]=="accepted" and
            receipt["txExecutionResultName"]=="FINISHED_WITH_RETURN" and all(old.get(k)==d.get(k) for k in keys)
            and (old["kind"]!="web" or bool(d.get("passage"))))
    if out.exists():
        assert row["result"]==d
    row.update(result=d,lifecycle=life,execution=receipt["txExecutionResultName"],passed=passed)
    print(i,life,d.get("verdict"),d.get("reason"),passed,flush=True)
    return row

if __name__=="__main__":
    with ThreadPoolExecutor(4) as pool:
        cases=list(pool.map(run,range(4)))
    if not out.exists():
        out.write_text(json.dumps(dict(address=address,cases=cases),indent=2))
    assert all(r["passed"] for r in cases)
