"""Exercise all three Sourcecheck write paths on the deployed public testnet."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet

from deploy import fee_args
from lookup import lookup


ROOT = Path(__file__).resolve().parent
REPORT = ROOT / "verification-evidence.json"
CASES = {
    "football": ("Premier League: Manchester United vs Coventry City 2–1 on 2026-12-05", "verify_score", "CONTRADICTED"),
    "public_quote": ("特朗普 2026-12-11 发文说 “The Fed Is Killing The Market”", "verify_quote", "SUPPORTED"),
    "open_web": ("NASA Artemis II launched in April 2026", "verify_web", "SUPPORTED"),
}


def send(address, query, method, expected):
    found = lookup(query, 480)
    args = found["posts"][0]["chain"] if method == "verify_quote" else found["chain"]
    if not args:
        raise RuntimeError(f"Could not find verifiable sources for {query}")
    account = create_account()
    client = create_client(chain=studionet, account=account)
    nonce = uuid4().hex
    call = dict(address=address, function_name=method, args=[nonce, *args])
    estimate = client.estimate_transaction_fees_for_write(**call)
    tx = client.write_contract(**call, fees=fee_args(estimate))
    print(method, tx, flush=True)
    return {"tx": tx, "id": account.address.lower() + "-" + nonce, "expected": expected}


def receipt_for(address, entry):
    client = create_client(chain=studionet, account=create_account())
    receipt = client.wait_for_transaction_receipt(entry["tx"], wait_until="finalized", interval=3500, retries=110)
    result = client.read_contract(address=address, function_name="get_case", args=[entry["id"]])
    execution = receipt["txExecutionResultName"]
    lifecycle = receipt["lifecycle"]
    passed = (lifecycle["state"] == "finalized" and lifecycle["outcome"] == "accepted"
              and execution == "FINISHED_WITH_RETURN" and result.get("verdict") == entry["expected"])
    return {**entry, "lifecycle": lifecycle, "execution": execution, "result": result, "passed": passed}


def main():
    address = json.loads((ROOT / "site" / "dist" / "network.json").read_text(encoding="utf-8"))["address"]
    report = json.loads(REPORT.read_text(encoding="utf-8")) if REPORT.exists() else {}
    if report.get("address") != address:
        report = {"address": address, "cases": {}}
    entries = report["cases"]

    def save():
        REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    errors = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        sending = {key: pool.submit(send, address, *case) for key, case in CASES.items() if key not in entries}
        for key, future in sending.items():
            try:
                entries[key] = future.result()
                save()
            except Exception as error:
                errors.append(f"{key}: {error}")
        waiting = {key: pool.submit(receipt_for, address, entry) for key, entry in entries.items() if not entry.get("passed")}
        for key, future in waiting.items():
            try:
                entries[key] = future.result()
                save()
                print(key, entries[key]["execution"], entries[key]["result"].get("verdict"), flush=True)
                if not entries[key]["passed"]:
                    errors.append(f"{key}: unexpected outcome for {entries[key]['tx']}")
            except Exception as error:
                errors.append(f"{key}: {error}")
    if errors:
        raise RuntimeError("\n".join(errors))


if __name__ == "__main__":
    main()
