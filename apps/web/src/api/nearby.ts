import { isRecord } from "./contracts.ts";

export type Point = { lat: number; lng: number };
export type Place = {
  id: string; name: string; address: string; latitude: number; longitude: number;
  distance_m: number; tags: string[]; rating: number | null; price_level: number | null;
};
export type NearbyPage = { items: Place[]; next_offset: number | null };

function within(n: unknown, min: number, max: number): n is number {
  return typeof n === "number" && Number.isFinite(n) && n >= min && n <= max;
}

export function readCafe(value: unknown): Omit<Place, "distance_m"> | null {
  if (!isRecord(value)) return null;
  const { id, name, address, latitude, longitude, tags, rating, price_level } = value;
  if (typeof id !== "string" || typeof name !== "string" || typeof address !== "string"
    || !within(latitude, -90, 90) || !within(longitude, -180, 180)
    || !Array.isArray(tags)
    || !tags.every((tag): tag is string => typeof tag === "string")
    || !(rating === null || within(rating, 0, 5))
    || !(price_level === null || (within(price_level, 0, 4) && Number.isInteger(price_level)))) return null;
  return { id, name, address, latitude, longitude, tags, rating, price_level };
}

export function readNearby(value: unknown): NearbyPage | null {
  if (!isRecord(value) || !Array.isArray(value.items) || value.items.length > 100) return null;
  const { next_offset } = value;
  if (!(next_offset === null || (within(next_offset, 1, 10000) && Number.isInteger(next_offset)))) return null;
  const items: Place[] = [];
  for (const raw of value.items) {
    const cafe = readCafe(raw);
    if (!cafe || !isRecord(raw) || !within(raw.distance_m, 0, Infinity)) return null;
    items.push({ ...cafe, distance_m: raw.distance_m });
  }
  return { items, next_offset };
}

export function validNearbyQuery(query: URLSearchParams): boolean {
  const bounds: Record<string, readonly [number, number]> = {
    lat: [-90, 90], lng: [-180, 180], radius: [1, 50000], limit: [1, 100], offset: [0, 10000],
  };
  return ["lat", "lng", "radius"].every(key => query.has(key)) && [...query].every(([key, raw]) => {
    if (!Object.hasOwn(bounds, key) || query.getAll(key).length !== 1 || !/^-?\d+(?:\.\d+)?$/u.test(raw)) return false;
    const n = Number(raw);
    return within(n, ...bounds[key]) && (!(key === "limit" || key === "offset") || Number.isInteger(n));
  });
}
