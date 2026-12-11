import "server-only";
import { readNearby, validNearbyQuery } from "../api/nearby.ts";
import { readHealth, readProblem, readProfile } from "../api/contracts.ts";
import { readOrigin } from "./config.ts";
import { permitsWrite, readAccess } from "./session.ts";

import { cafeId, readDetail, readReviews } from "../api/detail.ts";

import { readSearchPage, validSearch } from "../api/search.ts";

const routes = {
  search: { path: "/cafes/search", read: readSearchPage, requiresSession: false },
  detail: { path: "/cafes", read: readDetail, requiresSession: false },
  reviews: { path: "/cafes", read: readReviews, requiresSession: false },
  nearby: { path: "/cafes/nearby", read: readNearby, requiresSession: false },
  health: { path: "/health", read: readHealth, requiresSession: false },
  me: { path: "/me", read: readProfile, requiresSession: true },
} as const;
const forwardedResponseHeaders = ["retry-after", "www-authenticate", "allow"];
const upstreamDeadlineMs = 3_000;

type ProxyOptions = {
  upstream: string | undefined;
  webOrigin: string | undefined;
  fetchUpstream?: typeof fetch;
};

function responseHeaders(upstream?: Headers): Headers {
  const headers = new Headers({ "cache-control": "no-store" });
  for (const name of forwardedResponseHeaders) {
    const value = upstream?.get(name);
    if (value !== null && value !== undefined) headers.set(name, value);
  }
  return headers;
}

function reply(head: boolean, status: number, payload: object | null, headers = responseHeaders()) {
  if (head || payload === null) return new Response(null, { status, headers });
  return Response.json(payload, { status, headers });
}

export async function proxyRequest(resource: string, request: Request, options: ProxyOptions): Promise<Response> {
  const head = request.method === "HEAD";
  if (resource !== "search" && resource !== "health" && resource !== "me" && resource !== "nearby" && resource !== "detail" && resource !== "reviews") {
    return reply(head, 404, { detail: "API route not found." });
  }

  const route = routes[resource];
  const access = readAccess(request);
  if (request.method !== "GET" && !head) {
    if (request.method !== "OPTIONS" && !permitsWrite(request, readOrigin(options.webOrigin), access)) {
      return reply(head, 403, { detail: "Request origin or CSRF token is invalid." });
    }
    const headers = responseHeaders();
    headers.set("allow", "GET, HEAD");
    return reply(head, 405, { detail: "Method not allowed." }, headers);
  }
  const query = new URL(request.url).searchParams;
  let path: string = route.path;
  if (resource === "detail" || resource === "reviews") {
    const id = query.get("id") ?? "";
    if (!cafeId.test(id) || query.getAll("id").length !== 1) return reply(head, 422, { detail: "Invalid cafe identifier." });
    query.delete("id");
    path = "/cafes/" + id;
    if (resource === "reviews") {
      path += "/reviews";
      for (const [key, value] of query) {
        const n = Number(value);
        const valid = key === "limit" ? n >= 1 && n <= 100 : key === "offset" && n >= 0 && n <= 10000;
        if (!valid || !/^\d+$/u.test(value) || query.getAll(key).length !== 1) return reply(head, 422, { detail: "Invalid pagination." });
      }
    } else if (query.size) return reply(head, 422, { detail: "Unexpected detail parameters." });
  } else if (resource === "search") {
    if (!validSearch(query)) return reply(head, 422, { detail: "Provide a valid name prefix or exact tag and supported filters." });
  } else if (resource === "nearby" ? !validNearbyQuery(query) : query.size > 0) return reply(head, 422, { detail: "Invalid query parameters." });
  if (route.requiresSession && !access) {
    const headers = responseHeaders();
    headers.set("www-authenticate", "Bearer");
    return reply(head, 401, { detail: "Authentication required." }, headers);
  }

  const origin = readOrigin(options.upstream);
  const unavailable = { detail: "The cafe service is temporarily unavailable." };
  if (!origin) return reply(head, 503, unavailable);

  const headers = new Headers({ accept: "application/json" });
  if (route.requiresSession && access) headers.set("authorization", `Bearer ${access}`);

  try {
    const target = new URL(path, origin);
    target.search = query.toString();
    const upstream = await (options.fetchUpstream ?? fetch)(target, {
      method: "GET",
      headers,
      cache: "no-store",
      redirect: "manual",
      signal: AbortSignal.timeout(upstreamDeadlineMs),
    });
    if (upstream.status >= 300 && upstream.status < 400) {
      await upstream.body?.cancel();
      return reply(head, 503, unavailable);
    }
    const outgoing = responseHeaders(upstream.headers);
    if (head || upstream.status === 204 || upstream.status === 205) {
      await upstream.body?.cancel();
      return reply(head, upstream.status, null, outgoing);
    }

    const payload: unknown = await upstream.json().catch(() => null);
    if (!upstream.ok) {
      const fallback = upstream.status === 429 ? { detail: "Rate limit exceeded." } : unavailable;
      return reply(head, upstream.status, readProblem(payload) ?? fallback, outgoing);
    }

    const data = route.read(payload);
    return data ? reply(head, upstream.status, data, outgoing) : reply(head, 503, unavailable);
  } catch {
    return reply(head, 503, unavailable);
  }
}
