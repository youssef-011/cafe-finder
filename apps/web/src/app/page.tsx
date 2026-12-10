import Image from "next/image";
import editorialCafe from "./editorial-cafe.webp";
import { ServiceStatus } from "../features/guide/service-status";

export default function Home() {
  return (
    <>
      <section className="hero editorial-grid" aria-labelledby="hero-heading">
        <div className="hero-copy">
          <h1 id="hero-heading">Find a cafe in Cairo</h1>
          <p>Find a place to work, catch up, or take a break.</p>
          <a className="button button-primary" href="#guide">About the guide</a>
        </div>
        <figure className="hero-figure">
          <Image
            src={editorialCafe}
            alt="Sunlight across a cafe window and a small outdoor table"
            sizes="(min-width: 1264px) 690px, (min-width: 1024px) 56vw, (min-width: 768px) calc(100vw - 48px), calc(100vw - 32px)"
            preload
          />
          <figcaption>Illustrative image</figcaption>
        </figure>
      </section>
      <section id="guide" className="guide editorial-grid" aria-labelledby="guide-heading">
        <div className="guide-copy">
          <h2 id="guide-heading">Guide coverage</h2>
          <p>
            The demonstration catalogue covers Zamalek, Downtown, Maadi, Heliopolis, and Nasr City in{" "}
            <bdi lang="ar" dir="auto">القاهرة</bdi> (Cairo).
          </p>
          <p>
            It combines independently mapped cafes with clearly labeled fictional examples.
            <br /><a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a>
          </p>
        </div>
        <ServiceStatus />
      </section>
    </>
  );
}
