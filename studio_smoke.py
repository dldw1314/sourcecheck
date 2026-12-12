"""Deploy and exercise the original technology-release prototype."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet


ROOT = Path(__file__).resolve().parent
REPORT = ROOT / "studio-evidence.json"
SOURCE = "https://nodejs.org/en/blog/release/v24.0.0"
EXAMPLES = {
    "SUPPORTED": "Node.js 24.0.0 ships with npm 11.",
    "CONTRADICTED": "Node.js 24.0.0 ships with npm 10.",
    "INSUFFICIENT": "Node.js 24.0.0 was downloaded one million times on launch day.",
}


def save(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def fees(estimate):
    return {key: estimate[key] for key in ("distribution", "feeValue", "messageAllocations") if key in estimate}


def wait(client, tx):
    receipt = client.wait_for_transaction_receipt(tx, wait_until="finalized", retries=150, interval=3000)
    lifecycle = receipt["lifecycle"]
    execution = receipt["txExecutionResultName"]
    if lifecycle["outcome"] != "accepted" or execution != "FINISHED_WITH_RETURN":
        leader = (receipt.get("consensus_data") or {}).get("leader_receipt")
        raise RuntimeError(f"{tx}: {lifecycle} / {execution}; leader: {str(leader)[:2300]}")
    return receipt


def main():
    report = json.loads(REPORT.read_text(encoding="utf-8")) if REPORT.exists() else {}
    deployer = create_client(chain=studionet, account=create_account())
    if "deployment" not in report:
        code = (ROOT / "contracts" / "news_check.py").read_bytes()
        tx = deployer.deploy_contract(code=code, args=[], fees=fees(deployer.estimate_transaction_fees()))
        report["deployment"] = {"tx": tx}
        save(REPORT, report)
        print("DEPLOY", tx, flush=True)
    deployment = report["deployment"]
    if "address" not in deployment:
        receipt = wait(deployer, deployment["tx"])
        deployment.update(address=receipt["data"]["contract_address"], lifecycle=receipt["lifecycle"],
                          execution=receipt["txExecutionResultName"])
        save(REPORT, report)
    address = deployment["address"]
    print("CONTRACT", address, flush=True)
    entries = report.setdefault("cases", {})

    def publish(verdict, claim):
        account = create_account()
        client = create_client(chain=studionet, account=account)
        nonce = uuid4().hex
        case_id = account.address.lower() + "-" + nonce
        call = dict(address=address, function_name="verify_claim", args=[nonce, claim, [SOURCE]])
        quote = client.estimate_transaction_fees_for_write(**call)
        tx = client.write_contract(**call, fees=fees(quote))
        print(verdict, tx, case_id, flush=True)
        return {"id": case_id, "tx": tx}

    def inspect(entry):
        receipt = wait(deployer, entry["tx"])
        transaction = deployer.get_transaction(entry["tx"])
        result = deployer.read_contract(address=address, function_name="get_case", args=[entry["id"]])
        return {**entry, "lifecycle": receipt["lifecycle"], "execution": receipt["txExecutionResultName"],
                "submittedAt": transaction.get("created_at"), "result": result}

    errors = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        for verdict, claim in EXAMPLES.items():
            if verdict not in entries:
                try:
                    entries[verdict] = publish(verdict, claim)
                    save(REPORT, report)
                except Exception as error:
                    errors.append(f"{verdict}: {error}")
        futures = {
            verdict: pool.submit(inspect, entry)
            for verdict, entry in entries.items()
            if "result" not in entry or "submittedAt" not in entry
        }
        for verdict, future in futures.items():
            try:
                entries[verdict] = future.result()
                save(REPORT, report)
            except Exception as error:
                errors.append(f"{verdict}: {error}")

    examples = {verdict: {"id": entry["id"], "tx": entry["tx"], "submittedAt": entry.get("submittedAt")}
                for verdict, entry in entries.items()
                if entry.get("result", {}).get("verdict") == verdict}
    for verdict, entry in entries.items():
        if "result" in entry and entry["result"].get("verdict") != verdict:
            errors.append(f"{verdict}: unexpected result {entry['result']}")
    if errors:
        raise RuntimeError("\n".join(errors))
    print(f"Verified {len(examples)} finalized examples.", flush=True)


if __name__ == "__main__":
    main()
