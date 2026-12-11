import { cafeId } from "./detail.ts";

export function signIn(path: string) { window.location.replace("/signin?returnTo=" + encodeURIComponent(path)); }

export function returnPath(value: string | null) {
  if (value === "/" || value === "/account" || value === "/favorites" || value === "/#nearby") return value;
  if (value?.startsWith("/cafes/") && cafeId.test(value.slice(7).replace(/#review$/u, ""))) return value;
  return "/favorites";
}

export async function write(path: string, method: string, body?: unknown) {
  const operation = () => sendWrite(path, method, body);
  if (navigator.locks && (path === "/api/auth/login" || path === "/api/auth/refresh")) {
    return navigator.locks.request("cafe-session-refresh", operation);
  }
  return operation();
}

async function sendWrite(path: string, method: string, body?: unknown) {
  const proof = await fetch(path === "/api/auth/refresh" ? path : "/api/auth/csrf", { cache: "no-store" });
  if (!proof.ok) return proof;
  const { csrf } = await proof.json();
  return fetch(path, { method, headers: { "content-type": "application/json", ...(csrf ? { "x-csrf-token": csrf } : {}) },
    body: JSON.stringify(body), cache: "no-store" });
}

let pending: Promise<Response> | undefined;
async function resolveSession() {
  const profile = () => fetch("/api/me", { cache: "no-store" });
  const first = await profile();
  if (first.status !== 401) return first;
  async function refresh() {
    const proof = await fetch("/api/auth/refresh", { cache: "no-store" });
    if (!proof.ok) return proof;
    const { csrf, available } = await proof.json();
    if (!available) return first;
    const current = await profile();
    if (current.status !== 401) return current;
    const renewed = await fetch("/api/auth/refresh", { method: "POST", headers: { "x-csrf-token": csrf } });
    return renewed.ok ? profile() : renewed;
  }
  return navigator.locks ? navigator.locks.request("cafe-session-refresh", refresh) : refresh();
}
export async function session() {
  pending ??= resolveSession().finally(() => { pending = undefined; });
  return (await pending).clone();
}

export function feedback(res: Response) {
  const delay = res.headers.get("retry-after");
  if (res.status === 429) return delay && /^\d+$/u.test(delay) ? "Too many requests. Try again in " + delay + " seconds." : "Too many requests. Try again later.";
  if (res.status === 503) return "The service is temporarily unavailable. Try again shortly.";
  if (res.status === 401) return "Your session has expired. Sign in again.";
  if (res.status === 403) return "Your session changed. Reload and try again.";
  if (res.status === 422) return "Check your entries and try again.";
  return "The request could not be completed. Try again.";
}
