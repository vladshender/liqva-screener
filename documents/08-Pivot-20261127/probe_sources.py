"""Bounded free public metadata probes. Never requests paid S3 or trading endpoints."""
import json
import hashlib
import time
import urllib.request
import urllib.parse
import urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent


def get(url, limit=4_000_000):
    start = time.monotonic()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "LiqvaResearch/1.0"}), timeout=12) as response:
            body = response.read(limit + 1)
            if len(body) > limit:
                raise ValueError("probe_byte_limit")
            return {"url": url, "status": response.status, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(), "body": body, "elapsed_s": time.monotonic()-start}
    except Exception as exc:
        return {"url": url, "error": type(exc).__name__, "detail": str(exc)[:300], "elapsed_s": time.monotonic()-start}


def main():
    results = []
    for kind in ("fundingRate", "markPriceKlines", "indexPriceKlines"):
        for symbol in ("BTCUSDT", "ETHUSDT", "SOLUSDT"):
            prefix = f"data/futures/um/monthly/{kind}/{symbol}/" + ("1m/" if kind != "fundingRate" else "")
            query = urllib.parse.urlencode({"list-type": "2", "prefix": prefix, "max-keys": 4})
            r = get("https://s3-ap-northeast-1.amazonaws.com/data.binance.vision?" + query)
            if "body" in r:
                root = ET.fromstring(r.pop("body"))
                ns = {"s": "http://s3.amazonaws.com/doc/2006-03-01/"}
                r["objects"] = [{"key": n.findtext("s:Key", namespaces=ns), "bytes": int(n.findtext("s:Size", namespaces=ns))} for n in root.findall("s:Contents", ns)]
                r["truncated"] = root.findtext("s:IsTruncated", namespaces=ns)
            results.append(r)
    r = get("https://fapi.binance.com/fapi/v1/fundingRate?symbol=BTCUSDT&startTime=1567296000000&limit=1")
    if "body" in r:
        r["data"] = json.loads(r.pop("body"))
    results.append(r)
    packages = []
    for name in ("nautilus_trader", "vectorbt", "backtesting", "hftbacktest", "freqtrade"):
        r = get("https://pypi.org/pypi/"+name+"/json")
        if "body" in r:
            data = json.loads(r.pop("body")); info = data["info"]
            r.update(package=name,version=info["version"],requires_python=info.get("requires_python"),license=info.get("license_expression") or info.get("license"),
                     windows_wheels=[{"name": f["filename"], "bytes": f["size"], "sha256": f["digests"]["sha256"]} for f in data["urls"] if "win_amd64" in f["filename"]])
        packages.append(r)
    result = {"observed_utc": datetime.now(timezone.utc).isoformat(), "probes": results, "packages": packages,
              "limits": "First listing page only, not total coverage. No paid requests, archive payload downloads, credentials, or full backfill."}
    (HERE/"source-probes.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__ == "__main__":
    main()
