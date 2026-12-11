"use client";

import { CafeActions } from "../account/cafe-actions";
import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";
import { readCafe } from "../../api/nearby";
import { readReviews } from "../../api/detail";
import { Notice } from "../../components/notice";
import "./detail.css";

function Resource<T>({ url, read, children }: {
  url: string; read: (value: unknown) => T | null; children: (data: T) => ReactNode;
}) {
  const [result, setResult] = useState<{ data: T } | { status: number; wait: string | null } | null>(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const response = await fetch(url, { cache: "no-store", signal: controller.signal });
        const data = response.ok ? read(await response.json()) : null;
        if (!controller.signal.aborted) setResult(data !== null ? { data } : {
          status: response.status, wait: response.headers.get("retry-after"),
        });
      } catch {
        if (!controller.signal.aborted) setResult({ status: 503, wait: null });
      }
    }
    void load();
    return () => controller.abort();
  }, [url, read, attempt]);
  if (!result) return <p role="status">Loading…</p>;
  if ("data" in result) return children(result.data);
  if (result.status === 404) return <h2>Café not found</h2>;
  return <div role="status"><Notice kind={result.status === 429 ? "warning" : "error"}>
    {result.status === 429 ? "Too many requests." : "The catalogue is temporarily unavailable."}
    {result.wait && /^\d+$/u.test(result.wait) ? " Try again in " + result.wait + " seconds." : " Try again shortly."}
  </Notice><button className="button button-secondary" onClick={() => { setResult(null); setAttempt(n => n + 1); }}>Try again</button></div>;
}

function Reviews({ id }: { id: string }) {
  const [offset, setOffset] = useState(0);
  return <section className="review-thread" aria-labelledby="review-heading">
    <h2 id="review-heading">Community reviews</h2>
    <Resource key={offset} url={`/api/reviews?id=${id}&limit=10&offset=${offset}`} read={readReviews}>{page => <>
      <p className="review-summary">{page.review_rating.count === 0 ? "No reviews yet." :
        `${page.review_rating.average?.toLocaleString("en", { maximumFractionDigits: 2 }) ?? "Unrated"} / 5 from ${page.review_rating.count} community reviews`}</p>
      <ol>{page.items.map(review => <li key={review.id}>
        <strong>{review.rating} / 5</strong> <time dateTime={review.created_at}>{new Date(review.created_at).toLocaleDateString("en-GB", { dateStyle: "medium", timeZone: "UTC" })}</time>
        {review.comment && <p dir="auto">{review.comment}</p>}
      </li>)}</ol>
      {page.next_offset !== null && <button className="button button-secondary" onClick={() => setOffset(page.next_offset!)}>Older reviews</button>}
    </>}</Resource>
    {offset > 0 && <button className="button button-secondary" onClick={() => setOffset(Math.max(0, offset - 10))}>Newer reviews</button>}
  </section>;
}

export function Detail({ id }: { id: string }) {
  const [revision, refresh] = useState(0);
  return <article className="cafe-detail">
    <Link href="/#nearby">← Explore nearby</Link>
    <Resource url={"/api/detail?id=" + id} read={readCafe}>{cafe => {
      const amenities = cafe.tags.filter(tag => !["synthetic-demo", "openstreetmap", "zamalek", "downtown", "maadi", "heliopolis", "nasr-city"].includes(tag));
      return <>
        <header>{cafe.tags.includes("synthetic-demo") && <p className="fiction-label">Fictional demo café</p>}
          <h1><bdi>{cafe.name}</bdi></h1><p><bdi>{cafe.address}</bdi></p>
          <CafeActions id={id} onReviewChange={() => refresh(v => v + 1)} />
        </header>
        <div className="detail-columns"><section aria-label="Catalogue information"><h2>At a glance</h2>
          <dl><dt>Catalogue rating</dt><dd>{cafe.rating === null ? "Not listed" : cafe.rating + " / 5"}</dd>
          <dt>Price level</dt><dd>{cafe.price_level === null ? "Not listed" : cafe.price_level + " / 4"}</dd>
          <dt>Amenities & tags</dt><dd>{amenities.join(" · ") || "Not listed"}</dd></dl>
          {cafe.tags.includes("openstreetmap") && <a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a>}
        </section><Reviews key={revision} id={id} /></div>
      </>;
    }}</Resource>
  </article>;
}
