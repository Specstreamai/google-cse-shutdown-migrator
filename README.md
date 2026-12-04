# Google Custom Search shutdown migrator

[![SpecStream Authority](https://api.specstream.ai/v1/badge/authority?domain=specstream.ai)](https://specstream.ai/tools/backlink-checker?domain=specstream.ai)

Google ends the Custom Search JSON API for existing customers on **January 1, 2027**. After that date every call to `www.googleapis.com/customsearch/v1` stops answering.

This tool finds those calls in your codebase, shows the exact diff, and with `--apply` moves them to [SpecStream](https://specstream.ai/tools/google-cse-migrator), which answers the same request in Google's own response shape. Your parsing code stays as it is: `items[]`, `items[].link`, `title`, `snippet`, `displayLink`, `searchInformation.totalResults` and `queries.nextPage` all come back where your code already reads them.

No dependencies and no network calls. Install it from PyPI or npm, or run the single file from a clone.

## Install

```bash
pipx install google-cse-migrator          # or: pip install google-cse-migrator
cd your-project
google-cse-migrator .                     # dry run: lists every call and prints the diff
google-cse-migrator . --apply             # rewrite the endpoint URLs in place
google-cse-migrator . --json              # JSON report for CI

npx @specstream/google-cse-migrator .     # the same tool on Node.js 18+, nothing to install
```

PyPI: [google-cse-migrator](https://pypi.org/project/google-cse-migrator/). npm: [@specstream/google-cse-migrator](https://www.npmjs.com/package/@specstream/google-cse-migrator).

## Run it from a clone

```bash
git clone https://github.com/Specstreamai/google-cse-shutdown-migrator
cd your-project

# Dry run: lists every call and prints the diff. Writes nothing.
python3 ../google-cse-shutdown-migrator/migrate_cse.py .

# Same thing in Node.js 18+
node ../google-cse-shutdown-migrator/migrate-cse.mjs .

# Rewrite the endpoint URLs in place
python3 ../google-cse-shutdown-migrator/migrate_cse.py . --apply

# JSON report for CI
python3 ../google-cse-shutdown-migrator/migrate_cse.py . --json
```

Example output:

```text
src/search.py
  L5 [endpoint] https://www.googleapis.com/customsearch/v1
  L6 [endpoint] https://customsearch.googleapis.com/customsearch/v1/siterestrict
  L17 [python-google-api-client] service = build("customsearch", "v1", developerKey=os.environ["CSE_KEY"])
      -> googleapiclient build('customsearch', ...): call the REST endpoint directly, GET https://api.specstream.ai/customsearch/v1?key=SPECSTREAM_KEY&q=..., the response keeps Google's shape (items[], searchInformation, queries.nextPage).
  L18 [cse-list-call] return service.cse().list(q=q, cx=os.environ["CSE_CX"]).execute()
      -> Custom Search client call: same response fields at https://api.specstream.ai/customsearch/v1.
--- a/src/search.py
+++ b/src/search.py
@@ -2,8 +2,8 @@
 import requests
 from googleapiclient.discovery import build
 
-URL = "https://www.googleapis.com/customsearch/v1"
-SITE_URL = "https://customsearch.googleapis.com/customsearch/v1/siterestrict"
+URL = "https://api.specstream.ai/customsearch/v1"
+SITE_URL = "https://api.specstream.ai/customsearch/v1/siterestrict"
 OTHER = "https://www.googleapis.com/youtube/v3/search"
 
 

4 endpoint URL(s), 3 client library call(s) in 3 file(s).
Would rewrite 3 file(s). Run again with --apply to write.
Use a SpecStream API key in key= (or X-Goog-Api-Key, or a Bearer token): a Google key returns 401. cx is accepted and ignored. Get a key with $2 free credit, no card: https://specstream.ai/tools/google-cse-migrator
```

## What it changes

| Found | What happens |
| --- | --- |
| `https://www.googleapis.com/customsearch/v1` | rewritten to `https://api.specstream.ai/customsearch/v1` |
| `https://customsearch.googleapis.com/customsearch/v1` | rewritten to `https://api.specstream.ai/customsearch/v1` |
| `.../customsearch/v1/siterestrict` | rewritten, the path is kept |
| `build("customsearch", "v1", ...)` in google-api-python-client | reported with the change to make |
| `google.customsearch("v1")` in googleapis for Node.js | reported: pass `rootUrl: "https://api.specstream.ai/"` |
| `.cse().list(...)` calls | reported |
| Any other `googleapis.com` URL (YouTube, Maps, a bare base URL) | left alone |

Only the host changes, so `--apply` is safe to run twice. It skips `.git`, `node_modules`, virtualenvs, build output and files over 2 MB.

## After the rewrite

Put a SpecStream API key where the Google key was. The key goes in `key=`, in the `X-Goog-Api-Key` header or as a Bearer token. `cx` is accepted and ignored, so you can leave it in place.

```bash
curl "https://api.specstream.ai/customsearch/v1?key=$SPECSTREAM_KEY&q=eu+dora+register+of+information&num=10"
```

Pricing: $1 per 1,000 calls of up to 10 results. Sign up gives $2 of free credit with no card. Paginate with `start=` exactly as before, and image search works with `searchType=image`.

Try a query in the browser first: **https://specstream.ai/tools/google-cse-migrator**

The full shutdown timeline and the field by field comparison: **https://specstream.ai/google-custom-search-api-shutdown**

## Use it in CI

```yaml
  cse-check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: |
          curl -fsSLO https://raw.githubusercontent.com/Specstreamai/google-cse-shutdown-migrator/main/migrate_cse.py
          python3 migrate_cse.py . --json | python3 -c "import json,sys; s=json.load(sys.stdin)['summary']; sys.exit(1 if s['endpoints'] else 0)"
```

The job fails while any Google Custom Search endpoint is left in the code.

## Links

* Drop in endpoint, tried in the browser: [specstream.ai/tools/google-cse-migrator](https://specstream.ai/tools/google-cse-migrator)
* Search API reference: [specstream.ai/search-api](https://specstream.ai/search-api)
* Link Graph API (authority, backlinks, anchors): [specstream.ai/backlinks-api](https://specstream.ai/backlinks-api)
* Pricing: [specstream.ai/pricing](https://specstream.ai/pricing)
* What each search reply costs your model in tokens: [specstream.ai/tools/token-tax-calculator](https://specstream.ai/tools/token-tax-calculator)
* $49 once for 80,000 fast searches that never expire: [specstream.ai/deals](https://specstream.ai/deals)

## Free tools and the MCP server

In the browser, no signup:

* [Token tax calculator](https://specstream.ai/tools/token-tax-calculator): how many tokens a search reply puts in front of your model, and what that costs. Measured script and results: [web-search-api-benchmarks/token-tax](https://github.com/Specstreamai/web-search-api-benchmarks/tree/main/token-tax).
* [Backlink checker](https://specstream.ai/tools/backlink-checker): authority, rank, referring domains and anchors for any domain.
* [DORA subprocessor check](https://specstream.ai/tools/dora-subprocessor-check): a SaaS vendor's subprocessors with their LEIs, as Register of Information rows.
* [Domain profile, stripe.com](https://specstream.ai/data/domain/stripe.com): the public page for one domain, with its authority, referring domains, rank and top backlinks.

For agents:

* MCP server: `https://api.specstream.ai/mcp` (Streamable HTTP, Bearer key or OAuth) gives an agent the same calls. Setup for each client: [specstream.ai/docs/mcp](https://specstream.ai/docs/mcp).

## Tests

```bash
python3 -m unittest -v test_migrate_cse
```

The suite checks both hosts, `siterestrict`, that other Google APIs are left alone, that a dry run writes nothing, that a second `--apply` changes nothing, and that the Python and Node.js tools produce the same report and the same files.

## Related data and plans

* Side by side: [SerpApi alternative](https://specstream.ai/alternatives/serpapi), [Exa alternative](https://specstream.ai/alternatives/exa), [Tavily alternative](https://specstream.ai/alternatives/tavily), [Firecrawl alternative](https://specstream.ai/alternatives/firecrawl)
* Open samples with DOIs: [SpecStream tools](https://zenodo.org/records/23904369) and [Open Web Authority 100K](https://zenodo.org/records/24798026)
* API reference, quickstarts and the MCP server: [specstream.ai/docs](https://specstream.ai/docs)
* Every request ready to run in Postman: [SpecStream API collection](https://www.postman.com/specstream-9463290/specstream/collection/b1o0cmn/specstream-api)
* Ready datasets searched in plain words: [dataset finder](https://specstream.ai/tools/dataset-finder)
* Current offers: [specstream.ai/deals](https://specstream.ai/deals)
* Monthly plans: Starter $49, Growth $199 and Scale $499, each fee paid back as API credit; Enterprise from $2,500 a month. Every new account starts with $2 of credit, no card: [specstream.ai/pricing](https://specstream.ai/pricing)

## License

MIT. Made by [SpecStream](https://specstream.ai), the live web data engine.
