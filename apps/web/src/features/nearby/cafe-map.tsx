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
    items.forEach((place, i) => {
      const marker = L.marker([place.latitude, place.longitude], {
        title: place.name, alt: place.name,
        icon: L.divIcon({ className: "cafe-pin", html: String(i + 1), iconSize: [44, 44], iconAnchor: [22, 22] }),
      }).on("click", () => onSelect(place.id)).addTo(layer);
      const button = marker.getElement();
      button?.setAttribute("aria-label", "Select " + place.name);
      button?.addEventListener("keydown", event => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          event.stopPropagation();
          onSelect(place.id);
        }
      });
      pins.set(place.id, marker);
    });
    return () => { pins.clear(); layer.remove(); };
  }, [items, onSelect]);

  useEffect(() => {
    markers.current.forEach((pin, id) => {
      const active = selected === id;
      pin.getElement()?.setAttribute("aria-pressed", String(active));
      pin.setZIndexOffset(active ? 1000 : 0);
      if (active) map.current?.panInside(pin.getLatLng(), { padding: [36, 36], animate: false });
    });
  }, [selected, items]);

  const moved = center && (Math.abs(center.lat - origin.lat) + Math.abs(center.lng - origin.lng) > 0.0001);
  return <div className="map-pane">
    <div ref={host} className="map-canvas" role="region" aria-label="Cafe map, use arrow keys to pan" />
    {moved && <button className="button button-secondary map-search" onClick={() => onSearch(center)}>Search this area</button>}
    {tileError && <p className="map-feedback" role="status">Street map unavailable. Use the nearby list.</p>}
    <a className="map-credit" href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a>
  </div>;
}
