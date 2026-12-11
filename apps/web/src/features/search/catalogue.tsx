"use client";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { feedback } from "../../api/account";
import { readSearchPage, validSearch } from "../../api/search";
import "./search.css";

function Results({ query }: { query: string }) {
  const [page, setPage] = useState<ReturnType<typeof readSearchPage>>(null);
  const [error, setError] = useState("");
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      const res = await fetch("/api/search?" + query, { cache: "no-store", signal: controller.signal });
      if (!res.ok) throw new Error(feedback(res));
      const result = readSearchPage(await res.json());
      if (!result) throw new Error("Catalogue results could not be read.");
      if (!controller.signal.aborted) setPage(result);
    }
    load().catch(e => { if (!controller.signal.aborted) setError(e instanceof TypeError ? "Connection unavailable." : e.message); });
    return () => controller.abort();
  }, [query, attempt]);
  if (error) return <div role="status">{error} <button className="button button-secondary" onClick={() => { setError(""); retry(n => n + 1); }}>Try again</button></div>;
  if (!page) return <p role="status">Searching the catalogue…</p>;
  const params = new URLSearchParams(query);
  const offset = Number(params.get("offset") ?? 0);
  function pageLink(next: number) {
    const copy = new URLSearchParams(params);
    copy.set("offset", String(next));
    return "/search?" + copy;
  }
  return <section aria-label="Catalogue results"><p role="status">{page.items.length ? `Showing ${offset + 1}–${offset + page.items.length}` : "No cafés match this search. Try another name, tag or filter."}</p>
    <ol start={offset + 1}>{page.items.map(cafe => <li key={cafe.id}><Link href={"/cafes/" + cafe.id}><bdi>{cafe.name}</bdi></Link>
      {cafe.tags.includes("synthetic-demo") && <small>Fictional demo café</small>}
      <p><bdi>{cafe.address}</bdi></p><p>Catalogue rating · {cafe.rating === null ? "Not listed" : cafe.rating + " / 5"} · Price level · {cafe.price_level === null ? "Not listed" : cafe.price_level + " / 4"}</p></li>)}</ol>
    <nav aria-label="Search pages">{offset > 0 && <a href={pageLink(Math.max(0, offset - Number(params.get("limit") ?? 8)))}>Previous page</a>}
      {page.next_offset !== null && <a href={pageLink(page.next_offset)}>Next page</a>}</nav>
    {page.items.some(c => c.tags.includes("openstreetmap")) && <a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a>}
  </section>;
}

export function Catalogue() {
  const params = useSearchParams();
  const query = new URLSearchParams(params);
  const [error, setError] = useState("");
  if (!query.has("limit")) query.set("limit","8");
  return <><form key={params.toString()} onSubmit={event => {
    event.preventDefault();
    const next = new URLSearchParams();
    for (const [key, raw] of new FormData(event.currentTarget)) if (String(raw).trim()) next.set(key,String(raw).trim());
    next.set("limit","8");
    if (!validSearch(next)) { setError("Enter at least two name characters or one exact tag, and check the filters."); return; }
    setError(""); window.location.assign("/search?" + next);
  }}>
    <label>Café name begins with<input className="field" name="q" minLength={2} maxLength={100} defaultValue={params.get("q") ?? ""} /></label>
    <label>Exact tag<input className="field" name="tag" maxLength={64} defaultValue={params.get("tag") ?? ""} /></label>
    <label>Minimum catalogue rating<input className="field" name="min_rating" type="number" min="0" max="5" step="any" defaultValue={params.get("min_rating") ?? ""} /></label>
    <label>Price level<select className="field" name="price_level" defaultValue={params.get("price_level") ?? ""}><option value="">Any price</option>{[0,1,2,3,4].map(n => <option key={n}>{n}</option>)}</select></label>
    <label>Sort by<select className="field" name="sort" defaultValue={params.get("sort") ?? "name"}><option value="name">Name A–Z</option><option value="rating">Highest catalogue rating</option></select></label>
    <div><button className="button button-primary">Search cafés</button> <button className="button button-secondary" type="button" onClick={() => window.location.assign("/search")}>Clear search</button></div>
  </form>{error && <p role="alert">{error}</p>}
    {params.size > 0 && (validSearch(query) ? <Results key={query.toString()} query={query.toString()} /> : <p role="alert">This search link has invalid parameters.</p>)}</>;
}
