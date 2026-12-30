import json
import threading
import urllib.error
import urllib.request

import kicksdb_compat as k

calls = []


def fake(path, body=None):
    calls.append((path, body))
    if path == "/prices/batch":
        alias = body["sites"] == "alias"
        size = {"us": "9", "uk": "8", "eu": "42 1/2", **({"ask": 120} if alias else {"price": 88, "bid": 66})}
        return {"results": {c: {"found": c != "ZZ0000-000", "data": {"sites": [{"sizes": [size, {**size, "price": None, "ask": None}]}]}} for c in body["style_codes"]}}
    if "/sku/" in path:
        return {"barcodes": [{"product_barcode_type": "GTIN12", "product_barcode_value": "194502875966", "product_size": {"us": "5"}}]}
    return None


a = k.prices("stockx", {"market": "UK", "skus": ["DD1391-100", "ZZ0000-000"]}, fake)
assert calls[-1][1]["currency"] == "GBP" and calls[-1][1]["market"] == "GB"
assert [d["sku"] for d in a["data"]] == ["DD1391-100"] and len(a["data"][0]["variants"]) == 1
assert a["data"][0]["variants"][0]["price"] == 88 and a["data"][0]["variants"][0]["size_type"] == "us m"
g = k.prices("alias", {"skus": ["FQ8138 600"]}, fake)
assert calls[-1][1]["style_codes"] == ["FQ8138-600"] and g["data"][0]["sku"] == "FQ8138 600"  # The caller finds its own code.
assert g["data"][0]["variants"] == [{"size": "9", "price": 120, "instant_price": None, "available": True}]
calls.clear(); k.prices("stockx", {"skus": [f"AA{i:04}-100" for i in range(50)]}, fake); assert len(calls) == 2
for bad in ({}, {"product_ids": ["x"]}, {"skus": ["A"], "market": "JP"}, {"skus": ["A"] * 51}):
    try:
        k.prices("stockx", bad, fake); raise SystemExit(f"accepted {bad}")
    except k.Refused as e:
        assert e.status == 422
assert k.gtins({"sku": "DD1391 100"}, fake)["data"][0] == {"identifier": "194502875966", "identifier_type": "UPC", "sku": "DD1391-100", "size": "US 5"}
assert k.gtins({"identifier": "4062059925839"}, fake)["data"] == []

server = k.ThreadingHTTPServer(("127.0.0.1", 0), k.Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{server.server_port}"
for path, data, want in (("/v3/stockx/products", None, 501), ("/v3/stockx/prices", b"not json", 502), ("/v3/unified/gtin", None, 422)):
    try:
        urllib.request.urlopen(urllib.request.Request(base + path, data)); raise SystemExit("no error")
    except urllib.error.HTTPError as e:
        assert e.code == want and json.load(e)["status"] == want, (path, e.code)
server.shutdown()
print("ok")
