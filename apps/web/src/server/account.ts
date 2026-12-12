import "server-only";
import { isRecord } from "../api/contracts.ts";
import { readCafe } from "../api/nearby.ts";
import { cafeId, readReview } from "../api/detail.ts";
import { readOrigin } from "./config.ts";
import { csrfFor, permitsWrite, readAccess, sessionCookieOptions } from "./session.ts";

function json(value: unknown, status = 200) {
  return Response.json(value, { status, headers: { "Cache-Control": "no-store" } });
}
function fail(status: number) { return json({ status }, status); }

function tokenAge(value: unknown): number {
  if (typeof value !== "string" || !/^[\w-]+\.[\w-]+\.[\w-]+$/u.test(value)) return 0;
  try {
    const { exp } = JSON.parse(Buffer.from(value.split(".")[1], "base64url").toString());
    return Number.isSafeInteger(exp) ? Math.max(0, exp - Math.floor(Date.now() / 1000)) : 0;
  } catch { return 0; }
}

function cookie(response: Response, kind: "access" | "refresh", token = "", age = 0) {
  const opts = sessionCookieOptions(kind, age);
  response.headers.append("set-cookie", `${opts.name}=${token}; Path=${opts.path}; Max-Age=${age}; HttpOnly; Secure; SameSite=Lax`);
}
function clear(response: Response) {
  cookie(response, "access");
  cookie(response, "refresh");
  return response;
}

export async function accountRequest(request: Request, action: string, upstream = process.env.CAFE_FINDER_API_ORIGIN,
  webOrigin = process.env.CAFE_FINDER_WEB_ORIGIN, send: typeof fetch = fetch) {
  const access = readAccess(request);
  const refreshCookies = (request.headers.get("cookie") ?? "").split(";").map(v => v.trim()).filter(v => v.startsWith("__Secure-cafe-refresh="));
  const refresh = refreshCookies.length === 1 ? refreshCookies[0].slice("__Secure-cafe-refresh=".length) : null;
  const query = new URL(request.url).searchParams;
  const proof = action === "refresh" ? refresh ?? access : access;
  if (request.method === "GET" && (action === "csrf" || action === "refresh"))
    return json({ csrf: proof ? csrfFor(proof) : null, available: Boolean(proof) });
  const method = request.method;
  if (method !== "GET" && !permitsWrite(request, readOrigin(webOrigin), proof)) return fail(403);
  const origin = readOrigin(upstream);
  if (action === "refresh" && method === "DELETE" && !refresh) return clear(json({ signedOut: true }));
  if (!origin) return fail(503);
  let path: string;
  let body: unknown;
  const headers = new Headers({ accept: "application/json" });
  if (action === "login" || action === "register") {
    if (method !== "POST") return fail(405);
    const input: unknown = await request.json().catch(() => null);
    if (!isRecord(input) || typeof input.email !== "string" || typeof input.password !== "string") return fail(422);
    body = { email: input.email, password: input.password };
    path = action === "login" ? "/auth/login" : "/users/register";
  } else if (action === "refresh" && (method === "POST" || method === "DELETE")) {
    if (!refresh) return clear(fail(401));
    body = { refresh_token: refresh };
    path = method === "DELETE" ? "/auth/logout" : "/auth/refresh";
  } else if (action === "favorites" || action === "review") {
    if (!access) return fail(401);
    headers.set("authorization", "Bearer " + access);
    const id = query.get("id") ?? "";
    if (action === "favorites" && method === "GET") {
      const offset = query.get("offset") ?? "0";
      if (!/^\d{1,5}$/u.test(offset) || Number(offset) > 10000) return fail(422);
      path = "/favorites?limit=10&offset=" + offset;
    } else {
      if (!cafeId.test(id)) return fail(422);
      if (action === "favorites" && ["PUT","DELETE"].includes(method)) path = "/favorites/" + id;
      else if (action === "review" && ["GET","POST","PUT","DELETE"].includes(method)) {
        path = "/cafes/" + id + "/reviews";
        if (method === "GET") path += "/mine";
        if (method === "PUT" || method === "DELETE") {
          const reviewId = query.get("reviewId") ?? "";
          if (!cafeId.test(reviewId)) return fail(422);
          path += "/" + reviewId;
        }
        if (method === "POST" || method === "PUT") {
          const input = await request.json().catch(() => null);
          if (!isRecord(input)) return fail(422);
          body = { rating: input.rating, comment: input.comment };
        }
      } else return fail(405);
    }
  } else return fail(404);
  try {
    if (body !== undefined) headers.set("content-type", "application/json");
    const res = await send(new URL(path, origin), { method: path === "/auth/logout" ? "POST" : method, headers, body: JSON.stringify(body),
      cache: "no-store", redirect: "manual", signal: AbortSignal.timeout(3000) });
    if (path === "/auth/logout" && (res.ok || res.status === 401)) return clear(json({ signedOut: true }));
    if (!res.ok) {
      const error = fail(res.status >= 400 ? res.status : 503);
      const wait = res.headers.get("retry-after");
      if (wait) error.headers.set("retry-after", wait);
      return action === "refresh" && res.status === 401 ? clear(error) : error;
    }
    if (action === "register" || method !== "GET" && (action === "favorites" || action === "review")) return json({ success: true }, res.status === 201 ? 201 : 200);
    const data: unknown = await res.json();
    if (!isRecord(data)) return fail(503);
    if (action === "review") {
      const review = readReview(data);
      return review ? json(review) : fail(503);
    }
    if (action === "favorites") {
      if (!Array.isArray(data.items) || !(data.next_offset === null || Number.isSafeInteger(data.next_offset))) return fail(503);
      const items = data.items.map(row => isRecord(row) ? readCafe(row.cafe) : null);
      return items.every(Boolean) ? json({ items, next_offset: data.next_offset }) : fail(503);
    }
    const ttl = tokenAge(data.access_token);
    if (!ttl || typeof data.access_token !== "string" || data.token_type !== "bearer") return fail(503);
    const response = json({ signedIn: true });
    if (action === "login" || action === "refresh") {
      const age = tokenAge(data.refresh_token);
      if (!age || typeof data.refresh_token !== "string") return fail(503);
      cookie(response, "refresh", data.refresh_token, age);
    }
    cookie(response, "access", data.access_token, ttl);
    return response;
  } catch { return fail(503); }
}
