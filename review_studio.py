"""Read back saved receipts by default. --send runs StudioNet regression tests."""
from retest_studio import jobs,load,create_account,create_client,studionet,Path,ThreadPoolExecutor,uuid4,json,sys
from deploy import fee_args
address=load("deployment.json")["address"]
cases=[(m,args,r["verdict"]) for m,args,r in jobs]
for value,expected in [(" "*8,"REJECT"),(" "*180,"REJECT"),("123    456","REJECT"),("unrelated words from sourcecheck","INSUFFICIENT")]:
    cases.append(("verify_quote",[*jobs[3][1][:2],value],expected))
out=Path("review-evidence.json")
saved=load(out) if out.exists() else None

def run(i):
    method,args,expected=cases[i]
    a=create_account()
    c=create_client(chain=studionet,account=a)
    path=Path(f".check-{address}-{i}.json")
    if saved or path.exists():
        row=saved["cases"][i] if saved else load(path)
        assert row["address"]==address and row["args"]==args
    else:
        assert sys.argv[1:]==["--send"]
        nonce=uuid4().hex
        c.fund_account(a.address,10**18)
        tx=c.write_contract(address=address,function_name=method,args=[nonce,*args],fees=fee_args(c.estimate_transaction_fees()))
        row=dict(address=address,tx=tx,id=a.address.lower()+"-"+nonce,method=method,args=args,expected=expected)
        path.write_text(json.dumps(row))
    print(i,row["tx"],flush=True)
    receipt=c.wait_for_transaction_receipt(row["tx"],wait_until="finalized",interval=4000,retries=120)
    life=receipt["lifecycle"]
    execution=receipt["txExecutionResultName"]
    result=c.read_contract(address=address,function_name="get_case",args=[row["id"]])
    ok=life["state"]=="finalized" and life["outcome"]=="accepted"
    if expected=="REJECT":
        ok=ok and execution=="FINISHED_WITH_ERROR" and result=={}
    else:
        ok=ok and execution=="FINISHED_WITH_RETURN" and result.get("verdict")==expected
        if method=="verify_score":
            ok=ok and result["kickoff"]==args[4] and result["names"]==args[-1]
        if method=="verify_quote":
            ok=ok and result["query"]==args[-1].casefold()
    if saved:assert result==row["result"]
    row.update(execution=execution,lifecycle=life,result=result,passed=ok)
    print(i,life,execution,result.get("verdict"),ok,flush=True)
    return row

if __name__=="__main__":
    with ThreadPoolExecutor(4) as pool:
        rows=list(pool.map(run,range(len(cases))))
    if not saved:

        out.write_text(json.dumps(dict(address=address,cases=rows),indent=2))
    assert all(r["passed"] for r in rows)

