import assert from "node:assert/strict";
import { test } from "node:test";
import { proxyRequest } from "../../src/server/proxy.ts";
import { csrfFor, permitsWrite, sessionCookieOptions } from "../../src/server/session.ts";

const webOrigin = "https://guide.example";
const upstream = "http://127.0.0.1:8000";
const access = "header.payload.signature";
const request = (path: string, init?: RequestInit) => new Request(`${webOrigin}${path}`, init);

test("the health proxy only sends its fixed URL and transport headers", async () => {
  const response = await proxyRequest("health", request("/api/health", {
    headers: {
      "x-forwarded-for": "192.0.2.42",
      "x-forwarded-host": "untrusted.example",
      authorization: "Bearer untrusted",
      cookie: `__Host-cafe-access=${access}`,
    },
  }), {
    upstream, webOrigin,
    async fetchUpstream(url, init) {
      assert.equal(String(url), `${upstream}/health`);
      assert.equal(init?.redirect, "manual");
      assert.equal(init?.cache, "no-store");
      assert.ok(init?.signal instanceof AbortSignal);
      assert.deepEqual(Object.fromEntries(new Headers(init?.headers)), { accept: "application/json" });
      return Response.json({ status: "ok" });
    },
  });
  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), { status: "ok" });
});

test("private profile requests use the access cookie and expose only profile fields", async () => {
  const profile = { id: "sample-id", email: "person@example.com", created_at: "2026-12-10T00:00:00Z" };
  const browserRequest = request("/api/me", { headers: { cookie: `__Host-cafe-access=${access}` } });
  const response = await proxyRequest("me", browserRequest, {
    upstream, webOrigin,
    async fetchUpstream(url, init) {
      assert.equal(String(url), `${upstream}/me`);
      assert.equal(new Headers(init?.headers).get("authorization"), `Bearer ${access}`);
      return Response.json({ ...profile, access_token: "private", password_hash: "private" }, {
        headers: { "set-cookie": "untrusted=1", "cache-control": "public" },
      });
    },
  });
  assert.deepEqual(await response.json(), profile);
  assert.equal(response.headers.get("cache-control"), "no-store");
  assert.equal(response.headers.get("set-cookie"), null);
});

test("the route and method allowlist reject input before calling upstream", async () => {
  let calls = 0;
  const options = {
    upstream, webOrigin,
    async fetchUpstream() { calls += 1; return Response.json({ status: "ok" }); },
  };
  assert.equal((await proxyRequest("auth", request("/api/auth"), options)).status, 404);
  assert.equal((await proxyRequest("health", request("/api/health?url=https://example.com"), options)).status, 422);
  assert.equal((await proxyRequest("health", request("/api/health", { method: "POST" }), options)).status, 403);
  const unsupported = await proxyRequest("health", request("/api/health", {
    method: "POST", headers: { origin: webOrigin },
  }), options);
  assert.equal(unsupported.status, 405);
  assert.equal(unsupported.headers.get("allow"), "GET, HEAD");
  for (const cookie of ["", `__Host-cafe-access=${access}; __Host-cafe-access=${access}`]) {
    const response = await proxyRequest("me", request("/api/me", {
      headers: { authorization: "Bearer browser-input", cookie },
    }), options);
    assert.equal(response.status, 401);
    assert.equal(response.headers.get("www-authenticate"), "Bearer");
  }
  assert.equal(calls, 0);
});

test("rate limit, outage, and authentication responses preserve contract headers and status", async () => {
  const cases = [
    [429, "retry-after", "14"],
    [503, "retry-after", "4"],
    [401, "www-authenticate", "Bearer"],
  ] as const;
  for (const [status, name, value] of cases) {
    const response = await proxyRequest("health", request("/api/health"), {
      upstream, webOrigin,
      async fetchUpstream() {
        return Response.json({ detail: "API response" }, { status, headers: { [name]: value } });
      },
    });
    assert.equal(response.status, status);
    assert.equal(response.headers.get(name), value);
    assert.deepEqual(await response.json(), { detail: "API response" });
  }
});

test("HEAD and upstream no-content responses have no response body", async () => {
  const result = await proxyRequest("health", request("/api/health", { method: "HEAD" }), {
    upstream, webOrigin,
    async fetchUpstream() { return Response.json({ status: "ok" }); },
  });
  assert.equal(result.status, 200);
  assert.equal(result.body, null);

  const noContent = await proxyRequest("health", request("/api/health"), {
    upstream, webOrigin,
    async fetchUpstream() { return new Response(null, { status: 204 }); },
  });
  assert.equal(noContent.status, 204);
  assert.equal(noContent.body, null);
});

test("invalid configuration, redirects, and upstream exceptions fail closed", async () => {
  const blocked = await proxyRequest("health", request("/api/health"), {
    upstream: "https://user:password@api.example/path", webOrigin,
    async fetchUpstream() { assert.fail("invalid configuration cannot be forwarded"); },
  });
  const failingFetches = [
    async () => Response.redirect("https://elsewhere.example/"),
    async () => Response.json({ invalid: true }),
    async () => { throw new DOMException("private URL", "TimeoutError"); },
  ];
  const results = await Promise.all(failingFetches.map((fetchUpstream) => (
    proxyRequest("health", request("/api/health"), { upstream, webOrigin, fetchUpstream })
  )));
  for (const result of [blocked, ...results]) {
    assert.equal(result.status, 503);
    assert.equal(result.headers.get("location"), null);
    assert.deepEqual(await result.json(), { detail: "The cafe service is temporarily unavailable." });
  }
});

test("the CSRF value is bound to the access cookie and exact configured origin", () => {
  const post = (origin: string, csrf = "") => request("/api/me", {
    method: "POST", headers: { origin, "x-csrf-token": csrf },
  });
  assert.ok(permitsWrite(post(webOrigin, csrfFor(access)), webOrigin, access));
  assert.ok(!permitsWrite(post(webOrigin), webOrigin, access));
  assert.ok(!permitsWrite(post(webOrigin, csrfFor("different.session.token")), webOrigin, access));
  assert.ok(!permitsWrite(post("https://guide.example.other", csrfFor(access)), webOrigin, access));
  assert.ok(!permitsWrite(post(webOrigin), null, null));
  assert.ok(permitsWrite(post(webOrigin), webOrigin, null));
});

test("session cookie policy is Secure and HttpOnly, with a scoped refresh path", () => {
  assert.deepEqual(sessionCookieOptions("access", 900), {
    name: "__Host-cafe-access", path: "/", httpOnly: true, secure: true, sameSite: "lax", maxAge: 900,
  });
  assert.deepEqual(sessionCookieOptions("refresh", 604800), {
    name: "__Secure-cafe-refresh", path: "/api/auth/refresh", httpOnly: true, secure: true,
    sameSite: "lax", maxAge: 604800,
  });
});
