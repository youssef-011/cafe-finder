"use client";

import "./nearby.css";
import { resultDelay } from "./motion";
import Link from "next/link";
import dynamic from "next/dynamic";
import { Component, type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { readNearby, type NearbyPage, type Point } from "../../api/nearby";
import { Notice } from "../../components/notice";

const CafeMap = dynamic(() => import("./cafe-map"), {
  ssr: false, loading: () => <div className="map-pane map-loading">Loading map…</div>,
});
class MapBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    return this.state.failed ? <p className="map-pane map-loading" role="status">Map unavailable. Use the nearby list.</p> : this.props.children;
  }
}

const districts: Record<string, Point> = {
  Zamalek: { lat: 30.0636, lng: 31.2199 }, Downtown: { lat: 30.0484, lng: 31.2385 },
  Maadi: { lat: 29.9589, lng: 31.2598 }, Heliopolis: { lat: 30.0891, lng: 31.3238 },
  "Nasr City": { lat: 30.0561, lng: 31.3366 },
};
const empty: NearbyPage = { items: [], next_offset: null };

function Results({ origin, radius, label, onSearch }: {
  origin: Point; radius: number; label: string; onSearch: (point: Point) => void;
}) {
  const [page, setPage] = useState(empty);
  const [offset, setOffset] = useState(0);
  const [attempt, setAttempt] = useState(0);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const [view, setView] = useState<"initial" | "list" | "map">("initial");
  const listOnly = view === "list";
  const mapSlot = useRef<HTMLDivElement>(null);
  const [mapVisible, setMapVisible] = useState(false);
  useEffect(() => {
    if (mapVisible || listOnly || !mapSlot.current) return;
    const observer = new IntersectionObserver(entries => {
      if (entries.some(entry => entry.isIntersecting)) {
        setMapVisible(true);
        observer.disconnect();
      }
    }, { rootMargin: "80px" });
    observer.observe(mapSlot.current);
    return () => observer.disconnect();
  }, [mapVisible, listOnly]);
  const rows = useRef(new Map<string, HTMLButtonElement>());
  const selectPin = useCallback((id: string) => {
    setSelected(id);
    rows.current.get(id)?.scrollIntoView({ block: "nearest" });
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      const params = new URLSearchParams({
        lat: origin.lat.toFixed(6), lng: origin.lng.toFixed(6), radius: String(radius), limit: "8", offset: String(offset),
      });
      try {
        const res = await fetch("/api/nearby?" + params, { signal: controller.signal, cache: "no-store" });
        if (!res.ok) {
          const wait = res.headers.get("retry-after");
          const hint = wait && /^\d+$/u.test(wait) ? " Try again in " + wait + " seconds." : " Try again shortly.";
          throw new Error((res.status === 429 ? "Too many nearby searches." : "Nearby search is temporarily unavailable.") + hint);
        }
        const data = readNearby(await res.json());
        if (!data || (data.next_offset !== null && data.next_offset <= offset)) throw new Error("Nearby results could not be read. Try again shortly.");
        if (!controller.signal.aborted) setPage(data);
      } catch (e) {
        if (!controller.signal.aborted) setError(e instanceof TypeError ? "Connection unavailable. Try again shortly." : e instanceof Error ? e.message : "Nearby search failed.");
      } finally {
        if (!controller.signal.aborted) setBusy(false);
      }
    }
    void load();
    return () => controller.abort();
  }, [origin, radius, offset, attempt]);

  function navigate(next: number) {
    setBusy(true); setError(""); setPage(empty); setSelected(null); setOffset(next); setAttempt(n => n + 1);
  }
  return <>
    <div className="scope-line"><p>Within {radius / 1000} km of <strong>{label}</strong></p>
      <button className="view-toggle" onClick={() => setView(listOnly ? "map" : "list")} aria-pressed={listOnly}>{listOnly ? "Show map and list" : "Show full list"}</button>
    </div>
    <div className="discovery" data-list-only={listOnly}>
      {!listOnly && <div ref={mapSlot} className="map-pane">{mapVisible ? <MapBoundary><CafeMap origin={origin} radius={radius} items={page.items} selected={selected} onSelect={selectPin} onSearch={onSearch} /></MapBoundary> : null}</div>}
      <section className="result-sheet" data-view={view} aria-label="Nearby cafe list">
        <h3>Nearest cafés</h3>
        <div role="status" aria-live="polite">{busy ? "Finding nearby cafés…" : error ?
          <Notice kind="error">{error}</Notice> : !page.items.length ? "No cafés in this area. Try a wider radius or another district." :
          <span>Showing {offset + 1}–{offset + page.items.length} by distance</span>}</div>
        {error && <button className="button button-secondary" onClick={() => navigate(offset)}>Retry search</button>}
        <ol start={offset + 1}>{page.items.map((place, i) => <li key={place.id} style={{ animationDelay: resultDelay(i) }}>
          <button className="cafe-row" aria-pressed={selected === place.id} onClick={() => setSelected(place.id)}
            ref={node => { if (node) rows.current.set(place.id, node); else rows.current.delete(place.id); }}>
            <span className="row-index">{i + 1}</span>
            <span><strong><bdi>{place.name}</bdi></strong>
              {place.tags.includes("synthetic-demo") && <small className="fiction">Fictional demo café</small>}
              <small><bdi>{place.address}</bdi></small>
              {place.rating !== null && <small>Catalogue rating · {place.rating} / 5</small>}
              {place.tags.some(t => !["synthetic-demo", "openstreetmap"].includes(t)) &&
                <small>{place.tags.filter(t => !["synthetic-demo", "openstreetmap"].includes(t)).join(" · ")}</small>}
            </span>
            <span className="distance">{place.distance_m < 1000 ? Math.round(place.distance_m) + " m" : (place.distance_m / 1000).toFixed(1) + " km"}</span>
          </button>
          <Link className="detail-link" href={"/cafes/" + encodeURIComponent(place.id)} aria-label={"View details for " + place.name}>View details →</Link>
        </li>)}</ol>
        <div className="page-actions">
          {offset > 0 && <button className="button button-secondary" disabled={busy} onClick={() => navigate(Math.max(0, offset - 8))}>Previous cafés</button>}
          {page.next_offset !== null && <button className="button button-secondary" onClick={() => navigate(page.next_offset!)}>Next cafés</button>}
        </div>
      </section>
    </div>
    <p className="catalogue-credit">Catalogue includes data from <a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a>.</p>
  </>;
}

export function Nearby() {
  const [area, setArea] = useState({ label: "Zamalek", point: districts.Zamalek });
  const [radius, setRadius] = useState(3000);
  const [geo, setGeo] = useState("");
  const locationRequest = useRef(0);
  function change(label: string, point: Point) {
    locationRequest.current++; setGeo(""); setArea({ label, point });
  }
  function locate() {
    const id = ++locationRequest.current;
    const fallback = "Location unavailable. Choose a Cairo district below.";
    if (!navigator.geolocation) { setGeo(fallback); return; }
    setGeo("Finding your location…");
    navigator.geolocation.getCurrentPosition(({ coords }) => {
      if (id === locationRequest.current) change("Your location", { lat: coords.latitude, lng: coords.longitude });
    }, e => {
      if (id === locationRequest.current) setGeo(e.code === 1 ? "Location permission denied. Choose a Cairo district below." : fallback);
    }, { timeout: 8000, maximumAge: 60000 });
  }
  return <section id="nearby" aria-labelledby="nearby-heading" className="nearby">
    <div className="nearby-title"><h2 id="nearby-heading">Explore nearby</h2><Link href="/search">Search the catalogue</Link>
      </div>
    {geo && <p role="status">{geo}</p>}
    <div className="area-controls">
      <label>Search origin<select className="field" value={area.label} onChange={e => change(e.target.value, districts[e.target.value])}>
        {!Object.hasOwn(districts, area.label) && <option>{area.label}</option>}
        {Object.keys(districts).map(d => <option key={d}>{d}</option>)}</select></label>
      <label>Radius<select className="field" value={radius} onChange={e => setRadius(Number(e.target.value))}>
        {[500, 1000, 3000, 5000, 10000].map(m => <option key={m} value={m}>{m < 1000 ? m + " m" : m / 1000 + " km"}</option>)}</select></label>
      <button className="button button-secondary" onClick={locate}>Use my location</button>
    </div>
    <Results key={[area.label, area.point.lat, area.point.lng, radius].join("/")} origin={area.point} radius={radius} label={area.label}
      onSearch={point => change("Map center", point)} />
  </section>;
}
