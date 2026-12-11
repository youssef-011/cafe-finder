import { AccountNav } from "../features/account/account-nav";
import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";
import { Brand } from "../components/brand";
import { readOrigin } from "../server/config";
import { fraunces, manrope } from "./fonts/fonts";
import "./globals.css";
import "../features/account/account.css";

const webOrigin = readOrigin(process.env.CAFE_FINDER_WEB_ORIGIN);
export const metadata: Metadata = {
  ...(webOrigin ? { metadataBase: new URL(webOrigin) } : {}),
  title: { default: "Cafe Finder | A Cairo café guide", template: "%s | Cafe Finder" },
  description: "A guide to Cairo cafes for working, catching up, and taking a break.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={`${fraunces.variable} ${manrope.variable}`}>
      <body className="flex min-h-dvh flex-col">
        <a className="skip-link" href="#main-content">Skip to content</a>
        <header className="wrap masthead">
          <Brand />
          <nav aria-label="Main navigation">
            <AccountNav />
          </nav>
        </header>
        <main id="main-content" className="wrap grow" tabIndex={-1}>
          {children}
        </main>
        <footer className="wrap site-footer">
          <Brand />
          <div className="footer-guide"><strong>A café guide for Cairo.</strong><p>Zamalek · Downtown · Maadi · Heliopolis · Nasr City</p><a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a></div>
          <nav aria-label="Footer"><Link href="/#nearby">Explore</Link><Link href="/favorites">Favorites</Link><Link href="/#guide">Guide coverage</Link></nav>
        </footer>
      </body>
    </html>
  );
}
