import { isRecord } from "./contracts.ts";
import { readCafe } from "./nearby.ts";

export const cafeId = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/iu;

export function readDetail(value: unknown) {
  return isRecord(value) ? readCafe(value.cafe) : null;
}

export function readReviews(value: unknown) {
  if (!isRecord(value) || !Array.isArray(value.items) || !isRecord(value.review_rating)) return null;
  const { average, count } = value.review_rating;
  const next = value.next_offset;
  if (typeof count !== "number" || !Number.isSafeInteger(count) || count < 0 ||
    !(average === null || (typeof average === "number" && average >= 1 && average <= 5)) ||
    !(next === null || (typeof next === "number" && Number.isInteger(next) && next > 0 && next <= 10000))) return null;
  const items = [];
  for (const item of value.items) {
    const review = readReview(item);
    if (!review) return null;
    items.push(review);
  }
  return { items, next_offset: next, review_rating: { count, average } };
}

export function readReview(item: unknown) {
  if (!isRecord(item)) return null;
  const { id, rating, comment, created_at } = item;
  if (typeof id !== "string" || typeof rating !== "number" || !Number.isInteger(rating) || rating < 1 || rating > 5 ||
    !(comment === null || typeof comment === "string") || typeof created_at !== "string" || !Number.isFinite(Date.parse(created_at))) return null;
  return { id, rating, comment, created_at };
}
