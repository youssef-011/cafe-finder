import { Suspense } from "react";
import { Catalogue } from "../../features/search/catalogue";

export const metadata = { title: "Search the café catalogue", description: "Find Cairo cafés by name, tag, catalogue rating and price." };

export default function SearchPage() {
  return <section className="catalogue"><h1>Search the catalogue</h1>
    <p>Start with a café name or an exact tag, such as wifi or quiet.</p>
    <Suspense fallback={<p role="status">Loading search…</p>}><Catalogue /></Suspense></section>;
}
