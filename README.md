# Barcodes.gg: a KicksDB alternative for StockX and GOAT prices

**[Barcodes.gg](https://barcodes.gg/sneaker-price-api) is a sneaker price API and an alternative to KicksDB.** It gives StockX and GOAT (Alias) prices for each size, by style code or by box barcode, and eBay sold prices. You can make a new account today. KicksDB closed new sign-ups in October 2026.

You have code for the KicksDB v3 batch prices? Keep it. This repository holds a small server that takes the same requests and answers in the same shape, with the prices of Barcodes.gg. You change only the host.

```sh
export BARCODES_TOKEN=...
python kicksdb_compat.py --port 8080
```

```diff
- https://api.kicks.dev/v3/stockx/prices
+ http://127.0.0.1:8080/v3/stockx/prices
```

We run Barcodes.gg and made this repository. The API is a paid service with a free test: 250 calls for 7 days, without a payment method. We are not connected to KicksDB, Packet, StockX or GOAT.

## Which KicksDB requests work with Barcodes.gg

| KicksDB request | Barcodes.gg | Difference |
|---|---|---|
| `POST /v3/stockx/prices` with `skus` | yes, up to 50 | `id` and `asks` are `null`. Only the type `standard` |
| `POST /v3/goat/prices` with `skus` | yes, up to 50 | Alias prices in USD. `instant_price` is `null` |
| `GET /v3/unified/gtin` with `identifier` or `sku` | yes | no `retail_price`, `link` or `release_date` |
| the same with `product_ids` | no, HTTP 422 | the product ids of StockX and GOAT do not exist here |
| `GET /v3/stockx/products`, sales history, Kream, Novelship, SNKRS, Shopify | no, HTTP 501 | see "Which KicksDB alternative fits you?" |

A request that has no equivalent gets an error and never an empty list. So you see at once what to change.
Markets: US, UK, FR, DE, ES, IT, NL, BE and AT. Other markets get HTTP 422.

## Example

```sh
curl -X POST http://127.0.0.1:8080/v3/stockx/prices \
  -H "Content-Type: application/json" \
  -d '{"market": "DE", "skus": ["DD1391-100"]}'
```

```json
{
  "data": [{
    "product_id": null,
    "sku": "DD1391-100",
    "variants": [{
      "id": null, "size": "3.5", "size_type": "us m", "price": 133, "asks": null, "type": "standard",
      "sizes": [{"size": "US 3.5", "type": "us"}, {"size": "UK 3", "type": "uk"}, {"size": "EU 35 1/2", "type": "eu"}]
    }]
  }],
  "meta": {"currency": "EUR", "market": "DE"}
}
```

Read on 30 December 2026, cut to one size. The price is the lowest ask without buyer fees and shipping.

## New code: use the Barcodes.gg API directly

New code does not need the server. One request to Barcodes.gg gives StockX and Alias together, with bids and sales:

```sh
curl "https://barcodes.gg/api/v2/prices/DD1391-100?sites=stockx,alias&currency=EUR&market=EU" \
  -H "Authorization: Bearer $BARCODES_TOKEN" -H "Accept: application/json"
```

## Which KicksDB alternative fits you?

- You need StockX and GOAT prices per size, a price for one box barcode, or eBay sold prices: **Barcodes.gg**.
- You have a KicksDB account: stay there for now. Its team says that nothing changes for existing accounts.
- You need Kream, Novelship, SNKRS or Shopify data, or StockX product ids: Packet comes from the KicksDB team and has these sources.
- You sell on StockX and need your own listings: use the [official StockX API](https://developer.stockx.com/).

## Questions

**What does Barcodes.gg cost?**
A new [barcodes.gg](https://barcodes.gg/pricing) account has 250 test calls for 7 days, without a payment method. After that, you need a plan. Each style code that the API finds is one call.

**How fresh are the prices?**
The batch route reads stored prices. For a live price, use `GET /api/v2/prices/{style_code}` with `fresh=auto`. Each row there has the time `as_of`.

**Why does a style code not come back?**
The API has no stored price for it. KicksDB leaves out unknown products too. Such a code costs no call.

**Is it safe to open the port to the internet?**
No. The server listens on 127.0.0.1 only, because everybody who reaches it can use your token.

## Test

```sh
python test_kicksdb_compat.py
```

It needs no token and no network. MIT licence.
