import assert from "node:assert/strict";
import { test } from "node:test";
import { proxyRequest } from "../../src/server/proxy.ts";
import { validNearbyQuery } from "../../src/api/nearby.ts";

test("nearby accepts only bounded named coordinates, radius and paging parameters", () => {
  const base = "lat=30&lng=31&radius=3000";
  for (const input of ["lat=&lng=31&radius=10", "lat=91&lng=0&radius=10", "lat=1&lng=181&radius=5",
    "lat=30&lng=31&radius=0", base + "&radius=50", base + "&limit=101", base + "&offset=-1", base + "&enrich=true"]) {
    assert.equal(validNearbyQuery(new URLSearchParams(input)), false);
  }
  assert.equal(validNearbyQuery(new URLSearchParams(base + "&limit=8&offset=8")), true);
});

test("nearby forwards the validated public query and projects a bounded catalogue response", async () => {
  const query = "lat=30&lng=31&radius=3000";
  const point = { id: "one", name: "Cafe", address: "Cairo", latitude: 30, longitude: 31,
    rating: null, price_level: null, tags: [], distance_m: 0 };
  const req = new Request("https://guide.example/api/nearby?" + query, { headers: { authorization: "Bearer secret" } });
  const options = { webOrigin: "https://guide.example", upstream: "http://127.0.0.1:8000" };
  const response = await proxyRequest("nearby", req, { ...options, async fetchUpstream(url, init) {
    assert.equal(String(url), options.upstream + "/cafes/nearby?" + query);
    assert.equal(new Headers(init?.headers).has("authorization"), false);
    return Response.json({ items: [{ ...point, google_place_id: null }], next_offset: null });
  }});
  assert.deepEqual(await response.json(), { items: [point], next_offset: null });
  const broken = await proxyRequest("nearby", req, { ...options, async fetchUpstream() {
    return Response.json({ items: [{ ...point, latitude: "30" }], next_offset: null });
  }});
  assert.equal(broken.status, 503);
});
