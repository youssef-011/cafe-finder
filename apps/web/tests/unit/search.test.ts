import assert from "node:assert/strict";
import { test } from "node:test";
import { validSearch, readSearchPage } from "../../src/api/search.ts";
import { accountRequest } from "../../src/server/account.ts";

test("catalogue searches require a prefix or tag, bounded filters and supported sort", () => {
  for (const query of ["q=ca&tag=wifi&min_rating=4.2&price_level=0&sort=rating&limit=8&offset=8","tag=Quiet"]) {
    assert.ok(validSearch(new URLSearchParams(query)));
  }
  for (const query of ["q=c","tag=","sort=name","q=ca&sort=distance","tag=x&offset=10001","tag=x&price_level=5","q=ca&q=cb"]) {
    assert.equal(validSearch(new URLSearchParams(query)),false);
  }
  const result = readSearchPage({ items: [{ id:"one",name:"Cafe",address:"Cairo",latitude:30,longitude:31,tags:[],price_level:null,rating:null }], next_offset:null });
  assert.equal(result?.items[0].price_level,null);
  assert.equal(result?.items[0].rating,null);
});

test("review replacement and deletion require an exact origin and session-bound proof", async () => {
  for (const method of ["PUT","DELETE"]) {
    const request = new Request("https://guide.example/api/auth/review?id=one", { method, headers: { origin:"https://guide.example",cookie:"__Host-cafe-access=unit.fixture.token" } });
    const response = await accountRequest(request,"review","https://api.example","https://guide.example",async () => { throw Error("unexpected upstream"); });
    assert.equal(response.status,403);
  }
});
