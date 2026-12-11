import assert from "node:assert/strict";
import { test } from "node:test";
import { proxyRequest } from "../../src/server/proxy.ts";
const id = "00000000-0000-4000-8000-000000000001";
test("public review proxy forwards validated pagination and rejects enrichment and malformed IDs", async () => {
  const opts = { upstream: "http://127.0.0.1:8000", webOrigin: undefined, async fetchUpstream(url: URL | RequestInfo) {
    assert.equal(String(url), "http://127.0.0.1:8000/cafes/" + id + "/reviews?limit=10&offset=10");
    return Response.json({ items: [], review_rating: { count: 0, average: null }, next_offset: null });
  }};
  const call = (resource: string, query: string) => proxyRequest(resource, new Request("https://guide.example/api/" + resource + "?" + query), opts);
  assert.equal((await call("reviews", "id=" + id + "&limit=10&offset=10")).status, 200);
  assert.equal((await call("reviews", "id=" + id + "&offset=10001")).status, 422);
  assert.equal((await call("detail", "id=" + id + "&enrich=true")).status, 422);
  assert.equal((await call("detail", "id=invalid")).status, 422);
});
