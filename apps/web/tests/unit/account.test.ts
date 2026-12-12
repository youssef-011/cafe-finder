import assert from "node:assert/strict";
import { test } from "node:test";
import { accountRequest } from "../../src/server/account.ts";
import { returnPath } from "../../src/api/account.ts";
import { csrfFor } from "../../src/server/session.ts";

const origin = "https://guide.example";
const api = "https://api.example";
const token = "a." + Buffer.from(JSON.stringify({ exp: Math.floor(Date.now()/1000) + 600 })).toString("base64url") + ".b";
const req = (action: string, method: string, headers = {}, body?: unknown) => new Request(origin + "/api/auth/" + action,
  { method, headers: { origin, ...headers }, body: JSON.stringify(body) });

test("login consumes tokens server-side and issues scoped secure cookies", async () => {
  const response = await accountRequest(req("login","POST",{ authorization:"untrusted" },{email:"person@example.com",password:"example"}),"login",api,origin,async (url,options) => {
    assert.equal(String(url),api+"/auth/login");
    assert.equal(new Headers(options?.headers).has("authorization"),false);
    return Response.json({ access_token:token,refresh_token:token,token_type:"bearer" });
  });
  assert.deepEqual(await response.json(),{ signedIn:true });
  const cookies = response.headers.getSetCookie();
  assert.equal(cookies.length,2);
  assert.ok(cookies.every(c=>c.includes("HttpOnly; Secure; SameSite=Lax")));
  assert.ok(cookies.some(c=>c.includes("Path=/api/auth/refresh;")));
});

test("mutations verify exact origin and session proof, invalid refresh clears both cookies",async () => {
  const cookie = "__Secure-cafe-refresh=" + token;
  for(const headers of [{cookie},{cookie,origin:"https://other.example","x-csrf-token":csrfFor(token)}]) {
    const res=await accountRequest(req("refresh","POST",headers),"refresh",api,origin);
    assert.equal(res.status,403);
  }
  const authorized = { cookie,"x-csrf-token":csrfFor(token) };
  const refreshed=await accountRequest(req("refresh","POST",authorized),"refresh",api,origin,async () => Response.json({ access_token:token,refresh_token:token,token_type:"bearer" }));
  assert.equal(refreshed.headers.getSetCookie().length,2);
  const invalid=await accountRequest(req("refresh","POST",authorized),"refresh",api,origin,async () => new Response(null,{status:401}));
  assert.equal(invalid.status,401);
  assert.ok(invalid.headers.getSetCookie().every(c=>c.includes("Max-Age=0")));
  const logout=await accountRequest(req("refresh","DELETE",authorized),"refresh",api,origin,async (url, init) => { assert.equal(String(url),api+"/auth/logout"); assert.equal(init?.method,"POST"); return new Response(null,{status:204}); });
  assert.equal(logout.headers.getSetCookie().length,2);
});
test("return destinations are limited to existing internal pages",()=>{
  for(const input of ["//outside.example","https://outside.example","/\\outside.example","/%2foutside","/signin"]) assert.equal(returnPath(input),"/favorites");
  assert.equal(returnPath("/cafes/00000000-0000-4000-8000-000000000001#review"),"/cafes/00000000-0000-4000-8000-000000000001#review");
});
