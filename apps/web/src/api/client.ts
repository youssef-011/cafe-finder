import { readHealth } from "./contracts.ts";
import type { Health } from "./contracts.ts";

type ApiFailure =
  | { ok: false; kind: "limited"; retryAfter: string | null }
  | { ok: false; kind: "unavailable" | "unexpected" };

export async function fetchHealth(): Promise<{ ok: true; data: Health } | ApiFailure> {
  try {
    const response = await fetch("/api/health", { cache: "no-store" });
    if (response.status === 429) {
      return { ok: false, kind: "limited", retryAfter: response.headers.get("retry-after") };
    }
    if (response.status === 503) return { ok: false, kind: "unavailable" };
    const data = response.ok ? readHealth(await response.json()) : null;
    return data ? { ok: true, data } : { ok: false, kind: "unexpected" };
  } catch {
    return { ok: false, kind: "unavailable" };
  }
}
