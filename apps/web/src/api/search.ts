import { isRecord } from "./contracts.ts";
import { readCafe } from "./nearby.ts";

export function validSearch(query: URLSearchParams) {
  if (!query.has("q") && !query.has("tag")) return false;
  for (const [key, raw] of query) {
    if (query.getAll(key).length !== 1) return false;
    const value = raw.trim();
    if (key === "q" || key === "tag") {
      const chars = Array.from(value);
      if (chars.length < (key === "q" ? 2 : 1) || chars.length > (key === "q" ? 100 : 64) ||
        chars.some(c => c.charCodeAt(0) < 32 || c.charCodeAt(0) === 127)) return false;
    } else if (key === "sort") {
      if (value !== "name" && value !== "rating") return false;
    } else if (key === "min_rating") {
      if (!/^(?:\d+(?:\.\d*)?|\.\d+)$/u.test(value) || Number(value) > 5) return false;
    } else {
      const max = { price_level: 4, limit: 100, offset: 10000 }[key];
      if (max === undefined || !/^\d+$/u.test(value) || Number(value) > max || (key === "limit" && Number(value) < 1)) return false;
    }
  }
  return true;
}

export function readSearchPage(value: unknown) {
  if (!isRecord(value) || !Array.isArray(value.items) || value.items.length > 100) return null;
  const next = value.next_offset;
  if (!(next === null || (typeof next === "number" && Number.isInteger(next) && next > 0 && next <= 10000))) return null;
  const items = [];
  for (const row of value.items) {
    const cafe = readCafe(row);
    if (!cafe) return null;
    items.push(cafe);
  }
  return { items, next_offset: next };
}
