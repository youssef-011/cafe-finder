import { AccountNav } from "../features/account/account";
import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";
import { fraunces, manrope } from "./fonts/fonts";
import "./globals.css";

export const metadata: Metadata = {
  title: "Cafe Finder | A Cairo cafe guide",
  description: "A guide to Cairo cafes for working, catching up, and taking a break.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={`${fraunces.variable} ${manrope.variable}`}>
      <body className="flex min-h-dvh flex-col">
        <a className="skip-link" href="#main-content">Skip to content</a>
        <header className="wrap masthead">
          <Link href="/" className="wordmark">Cafe Finder</Link>
          <nav aria-label="Main navigation">
            <AccountNav /><Link href="/#guide">Guide coverage</Link>
          </nav>
        </header>
        <main id="main-content" className="wrap grow" tabIndex={-1}>
          {children}
        </main>
        <footer className="wrap site-footer">
          <Link href="/" className="wordmark">Cafe Finder</Link>
          <span>A cafe guide for Cairo.</span>
        </footer>
      </body>
    </html>
  );
}
