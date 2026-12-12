"""Serve the local site and relay bounded queries to its public evidence sources."""

import argparse
import base64
import json
from functools import lru_cache
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import BoundedSemaphore
from time import monotonic
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from genlayer_py import create_account, create_client
from genlayer_py.abi import calldata
from genlayer_py.chains import studionet

from lookup import LookupError, lookup


DIST = Path(__file__).resolve().parent / "site" / "dist"
PREVIEW_SLOTS = BoundedSemaphore(3)
VERDICTS = {"SUPPORTED": "true", "CONTRADICTED": "false", "INSUFFICIENT": "unknown", "ANSWER": "answer"}


@lru_cache(maxsize=96)
def simulate(address, claim, urls, question, bucket):
    with PREVIEW_SLOTS:
        client = create_client(chain=studionet, account=create_account())
        receipt = client.simulate_write_contract(
            address=address, function_name="verify_web", args=[uuid4().hex, claim, list(urls), question], leader_only=True,
        )
    if receipt.get("execution_result") != "SUCCESS":
        raise RuntimeError("StudioNet preview execution failed")
    result = base64.b64decode(receipt["result"])
    if not result or result[0] != 0:
        raise RuntimeError("StudioNet did not return a preview")
    value = calldata.decode(result[1:])
    if not isinstance(value, dict) or value.get("verdict") not in VERDICTS:
        raise RuntimeError("StudioNet preview returned an invalid result")
    return value


def add_preview(result):
    if result["kind"] != "web" or not result.get("chain"):
        return
    claim, urls, question = result["chain"]
    try:
        address = json.loads((DIST / "network.json").read_text(encoding="utf-8"))["address"]
        value = simulate(address, claim, tuple(urls), question, int(monotonic() // 120))
    except Exception:
        result["message"] = "暂时无法获取 GenLayer 预览。下面是找到的候选来源。"
        return
    verdict = VERDICTS[value["verdict"]]
    result.update(verdict=verdict, answer=value.get("answer", ""))
    index = value.get("source", 0)
    if 1 <= index <= len(urls):
        for source in result["sources"]:
            source["cited"] = source["url"] == urls[index - 1]
    if verdict == "unknown":
        result["message"] = "GenLayer 预览未在所读来源中找到足够证据。"
    else:
        result["message"] = "GenLayer 单节点预览 · 结论基于下方引用来源。"


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(DIST), **kwargs)

    def do_GET(self):
        route = urlsplit(self.path)
        if route.path != "/api/lookup":
            super().do_GET()
            return
        query = parse_qs(route.query)
        try:
            offset = int(query.get("offset", ["480"])[0])
            result = lookup(query.get("q", [""])[0], offset)
            add_preview(result)
        except (LookupError, ValueError) as error:
            message = str(error) if isinstance(error, LookupError) else "查询格式无效。"
            self.send_json(400, {"message": message})
        except (OSError, KeyError, TypeError) as error:
            self.log_error("Evidence source failed: %s", error)
            self.send_json(502, {"message": "公开数据源暂时不可用。请稍后重试。"})
        else:
            self.send_json(200, result)

    def send_json(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8770)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        print(f"Sourcecheck at http://127.0.0.1:{args.port}/", flush=True)
        server.serve_forever()
