"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { session } from "../../api/account";

export function AccountNav() {
  const pathname = usePathname();
  const [name, setName] = useState("Account");
  useEffect(() => {
    let active = true;
    session().then(res => { if (active) setName(res.ok ? "Your account" : res.status === 401 ? "Sign in" : "Account"); }).catch(() => {});
    return () => { active = false; };
  }, []);
  return <><Link href="/#nearby" aria-current={pathname === "/" ? "page" : undefined}>Explore</Link><Link href="/search" aria-current={pathname === "/search" ? "page" : undefined}>Search</Link><Link href="/favorites" aria-current={pathname === "/favorites" ? "page" : undefined}>Favorites</Link><Link aria-current={["/signin","/register","/account"].includes(pathname) ? "page" : undefined} href={name === "Sign in" ? "/signin" : "/account"}>{name}</Link></>;
}
