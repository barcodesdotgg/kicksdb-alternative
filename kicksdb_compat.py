#!/usr/bin/env python3
"""Answers KicksDB v3 requests with prices from the Barcodes.gg API.

    export BARCODES_TOKEN=...
    python kicksdb_compat.py --port 8080

Then change https://api.kicks.dev to http://127.0.0.1:8080 in your code.
Routes: POST /v3/stockx/prices, POST /v3/goat/prices, GET /v3/unified/gtin
Python 3.8 or later, no packages.
"""
import argparse
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

API = "https://barcodes.gg/api/v2"
# KicksDB market -> (market, currency) of Barcodes.gg.
MARKETS = {"US": ("US", "USD"), "UK": ("GB", "GBP"), "GB": ("GB", "GBP"),
           **{c: (c, "EUR") for c in ("FR", "DE", "ES", "IT", "NL", "BE", "AT")}}


class Refused(Exception):
    def __init__(self, status, detail):
        super().__init__(detail)
        self.status = status


def api(path, body=None, token=None):
    token = token or os.environ.get("BARCODES_TOKEN")
    if not token:
        raise Refused(401, "Set BARCODES_TOKEN. Get a token at https://barcodes.gg/pricing")
    request = urllib.request.Request(API + path, None if body is None else json.dumps(body).encode(), {
        "Authorization": f"Bearer {token}", "Accept": "application/json",
        "Content-Type": "application/json", "User-Agent": "kicksdb-alternative/1"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise Refused(error.code, f"Barcodes.gg answered HTTP {error.code}")


def sku(text):
    """KicksDB writes GOAT codes with a space: 'FQ8138 600'."""
    return re.sub(r"\s+", "-", str(text).strip().upper())


def price_row(size, site):
    if site == "alias":
        return {"size": size["us"], "price": size.get("ask"), "instant_price": None, "available": size.get("ask") is not None}
    return {"id": None, "size": size["us"], "size_type": "us m", "price": size.get("price"), "asks": None, "type": "standard",
            "sizes": [{"size": f"{k.upper()} {size[k]}", "type": k} for k in ("us", "uk", "eu") if size.get(k)]}


def prices(site, body, call=api):
    """The answer of POST /v3/stockx/prices or /v3/goat/prices."""
    codes = body.get("skus") or []
    if not codes:
        raise Refused(422, "Send 'skus'. KicksDB product_ids do not exist at Barcodes.gg.")
    if len(codes) > 50:
        raise Refused(422, "Send at most 50 skus in one request.")
    market = str(body.get("market") or "US").upper()
    if market not in MARKETS:
        raise Refused(422, f"Market {market} has no equivalent here. Use one of: {', '.join(sorted(MARKETS))}")
    region, currency = MARKETS[market] if site == "stockx" else ("US", "USD")  # Alias prices are in USD.
    asked, data = {sku(c): c for c in codes}, []
    todo = list(asked)
    for start in range(0, len(todo), 25):
        answer = call("/prices/batch", {"style_codes": todo[start:start + 25], "sites": site, "currency": currency, "market": region})
        for code, item in ((answer or {}).get("results") or {}).items():
            if not item.get("found"):
                continue  # KicksDB leaves out unknown products too.
            rows = [price_row(size, site) for block in item["data"]["sites"] for size in block["sizes"]]
            data.append({"product_id": None, "sku": asked.get(sku(code), code), "variants": [r for r in rows if r["price"]]})
    return {"data": data, "meta": {"currency": currency, "market": market}}


def gtins(query, call=api):
    """The answer of GET /v3/unified/gtin with 'identifier' or 'sku'."""
    kind = {"GTIN12": "UPC", "GTIN13": "EAN-13", "GTIN14": "GTIN-14"}
    if query.get("identifier"):
        code = re.sub(r"\D", "", query["identifier"])
        answer = call(f"/barcode/lookup/{code}?fields=*") if code else None
        product = (answer or {}).get("product")
        if not product:
            return {"data": [], "meta": {"total": 0}}
        size = (answer.get("barcode") or {}).get("product_size") or {}
        rows = [{"identifier": code, "identifier_type": {12: "UPC", 13: "EAN-13", 14: "GTIN-14"}.get(len(code), "GTIN"),
                 "name": product.get("product_name"), "brand": product.get("product_brand"),
                 "sku": product.get("product_style_code"), "image": product.get("product_image"),
                 "size": f"US {size['us']}" if size.get("us") else None}]
    elif query.get("sku"):
        code = sku(query["sku"])
        answer = call(f"/barcode/lookup/sku/{urllib.parse.quote(code)}?sizerun=true") or {}
        rows = [{"identifier": b["product_barcode_value"], "identifier_type": kind.get(b["product_barcode_type"], b["product_barcode_type"]),
                 "sku": code, "size": f"US {b['product_size'].get('us')}"} for b in answer.get("barcodes") or []]
    else:
        raise Refused(422, "Send 'identifier' or 'sku'.")
    return {"data": rows, "meta": {"total": len(rows)}}


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json" if status == 200 else "application/problem+json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def handle_route(self, work):
        try:
            self.reply(200, work())
        except Refused as error:
            self.reply(error.status, {"title": "Request refused", "status": error.status, "detail": str(error)})
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            self.reply(502, {"title": "No answer", "status": 502, "detail": type(error).__name__})

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        if url.path.rstrip("/") == "/v3/unified/gtin":
            return self.handle_route(lambda: gtins(dict(urllib.parse.parse_qsl(url.query))))
        self.reply(501, {"title": "Not supported", "status": 501, "detail": f"{url.path} has no equivalent here. See the table in the README."})

    def do_POST(self):
        site = {"/v3/stockx/prices": "stockx", "/v3/goat/prices": "alias"}.get(urllib.parse.urlsplit(self.path).path.rstrip("/"))
        if not site:
            return self.do_GET()
        size = min(int(self.headers.get("Content-Length") or 0), 100_000)
        raw = self.rfile.read(size)
        self.handle_route(lambda: prices(site, json.loads(raw or b"{}")))

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, default=8080)
    port = parser.parse_args().port
    print(f"http://127.0.0.1:{port} answers KicksDB v3 requests")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
