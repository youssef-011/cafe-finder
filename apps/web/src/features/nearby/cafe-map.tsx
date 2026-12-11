"use client";

import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useEffect, useRef, useState } from "react";
import type { Place, Point } from "../../api/nearby";

type Props = {
  origin: Point; radius: number; items: Place[]; selected: string | null;
  onSelect: (id: string) => void; onSearch: (point: Point) => void;
};

export default function CafeMap({ origin, radius, items, selected, onSelect, onSearch }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map | null>(null);
  const markers = useRef(new Map<string, L.Marker>());
  const [zoom, setZoom] = useState(0);
  const [choices, setChoices] = useState<Place[]>([]);
  const chooser = useRef<HTMLDialogElement>(null);
  const opener = useRef<HTMLElement | null>(null);
  const [center, setCenter] = useState<Point | null>(null);
  const [tileError, setTileError] = useState(false);
  useEffect(() => {
    if (!host.current) return;
    const animate = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const view = L.map(host.current, {
      scrollWheelZoom: false, attributionControl: false, worldCopyJump: true,
      zoomAnimation: animate, fadeAnimation: animate, markerZoomAnimation: animate, inertia: animate,
    });
    map.current = view;
    view.on("zoomend", () => setZoom(view.getZoom()));
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19 })
      .on("tileerror", () => setTileError(true))
      .on("tileload", () => setTileError(false)).addTo(view);
    view.on("moveend", () => {
      const point = view.getCenter().wrap();
      setCenter({ lat: point.lat, lng: point.lng });
    });
    const observer = new ResizeObserver(() => view.invalidateSize());
    observer.observe(host.current);
    return () => { observer.disconnect(); view.remove(); map.current = null; };
  }, []);

  useEffect(() => {
    const view = map.current;
    if (!view) return;
    const circle = L.circle(origin, { radius, color: "#43513d", weight: 1, fillOpacity: 0.04, interactive: false }).addTo(view);
    const dot = L.circleMarker(origin, { radius: 5, color: "#fffcf6", fillColor: "#24231f", fillOpacity: 1 }).addTo(view);
    view.fitBounds(L.latLng(origin).toBounds(radius * 2), { padding: [12, 12], animate: false, maxZoom: 16 });
    return () => { circle.remove(); dot.remove(); };
  }, [origin, radius]);

  useEffect(() => {
    const view = map.current;
    if (!view) return;
    const layer = L.layerGroup().addTo(view);
    const pins = markers.current;
    // Anchor each group at its first (nearest) result. Separate anchors never overlap.
    const groups: { point: L.Point; places: Place[]; first: number }[] = [];
    items.forEach((place, index) => {
      const point = view.project([place.latitude, place.longitude], view.getZoom());
      const group = groups.find(g => Math.abs(g.point.x - point.x) < 46 && Math.abs(g.point.y - point.y) < 46);
      if (group) group.places.push(place);
      else groups.push({ point, places: [place], first: index });
    });
    for (const { places, first } of groups) {
      const place = places[0];
      const grouped = places.length > 1;
      const label = grouped ? `Choose from ${places.length} nearby cafés` : "Select " + place.name + ", marker " + (first + 1);
      const marker = L.marker([place.latitude, place.longitude], {
        title: label, alt: label,
        icon: L.divIcon({ className: grouped ? "cafe-pin cafe-cluster" : "cafe-pin",
          html: grouped ? String(places.length) : String(first + 1), iconSize: [44, 44], iconAnchor: [22, 22] }),
      }).addTo(layer);
      const button = marker.getElement();
      const activate = () => {
        if (!grouped) { onSelect(place.id); return; }
        opener.current = button ?? null;
        setChoices(places);
        chooser.current?.showModal();
      };
      marker.on("click", activate);
      button?.setAttribute("aria-label", label);
      if (grouped) button?.setAttribute("aria-haspopup", "dialog");
      button?.addEventListener("keydown", event => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          event.stopPropagation();
          activate();
        }
      });
      for (const member of places) pins.set(member.id, marker);
    }
    return () => { pins.clear(); layer.remove(); };
  }, [items, onSelect, zoom]);

  useEffect(() => {
    const selection = selected ? markers.current.get(selected) : undefined;
    new Set(markers.current.values()).forEach(pin => {
      const active = selection === pin;
      pin.getElement()?.setAttribute("aria-pressed", String(active));
      pin.setZIndexOffset(active ? 1000 : 0);
      if (active) map.current?.panInside(pin.getLatLng(), { padding: [36, 36], animate: false });
    });
  }, [selected, items, zoom]);

  const moved = center && (Math.abs(center.lat - origin.lat) + Math.abs(center.lng - origin.lng) > 0.0001);
  return <div className="map-pane">
    <div ref={host} className="map-canvas" role="region" aria-label="Cafe map, use arrow keys to pan" />
    <dialog className="cluster-chooser" ref={chooser} aria-labelledby="cluster-heading" onClose={() => opener.current?.focus({ preventScroll: true })}>
      <header><h3 id="cluster-heading">Cafés at this spot</h3><button type="button" onClick={() => chooser.current?.close()}>Close</button></header>
      <ul>{choices.map(place => <li key={place.id}><button type="button" onClick={() => {
        chooser.current?.close(); onSelect(place.id);
      }}><bdi>{place.name}</bdi><small>{place.tags.includes("synthetic-demo") && "Fictional demo café · "}<bdi>{place.address}</bdi></small></button></li>)}</ul>
    </dialog>
    {moved && <button className="button button-secondary map-search" onClick={() => onSearch(center)}>Search this area</button>}
    {tileError && <p className="map-feedback" role="status">Street map unavailable. Use the nearby list.</p>}
    <a className="map-credit" href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a>
  </div>;
}
