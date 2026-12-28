"""Deploy Sourcecheck to StudioNet and save the active frontend configuration."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet


ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "site" / "dist" / "network.json"
RECORD = ROOT / "deployment.json"


def fee_args(estimate):
    return {key: estimate[key] for key in ("distribution", "feeValue", "messageAllocations") if key in estimate}


def save(path, record):
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--discovery", action="store_true", help="Deploy the public search adapter.")
    options = parser.parse_args()
    if options.discovery:
        RECORD = ROOT / "discovery-deployment.json"
    report = json.loads(RECORD.read_text(encoding="utf-8")) if RECORD.exists() else {}
    account = create_account()
    client = create_client(chain=studionet, account=account)
    filename = "discovery.py" if options.discovery else "sourcecheck.py"
    source = (ROOT / "contracts" / filename).read_bytes()
    digest = sha256(source).hexdigest()
    if report.get("source_sha256") != digest:
        history = report.pop("previous", [])
        if "hash" in report:
            history.append(report)
        report = {"source_sha256": digest, "previous": history}
        client.fund_account(account.address, 10**18)
        report["hash"] = client.deploy_contract(code=source, args=[], fees=fee_args(client.estimate_transaction_fees()))
        save(RECORD, report)
    print("Deployment", report["hash"], flush=True)
    receipt = client.wait_for_transaction_receipt(report["hash"], interval=3000, retries=150, wait_until="finalized")
    lifecycle = receipt["lifecycle"]
    execution = receipt["txExecutionResultName"]
    if lifecycle["state"] != "finalized" or lifecycle["outcome"] != "accepted" or execution != "FINISHED_WITH_RETURN":
        raise RuntimeError(f"Deployment failed: {lifecycle} / {execution}")
    address = receipt["data"]["contract_address"]
    report.update(address=address, lifecycle=lifecycle, execution=execution)
    save(RECORD, report)
    config = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}
    config["discovery" if options.discovery else "address"] = address
    save(CONFIG, config)
    print("Contract", address, flush=True)
