import Link from "next/link";

export default function NotFound() {
  return (
    <section className="missing">
      <h1>Page not found</h1>
      <p>Check the address or return to the cafe guide.</p>
      <Link className="button button-primary" href="/">Back to the guide</Link>
    </section>
  );
}
