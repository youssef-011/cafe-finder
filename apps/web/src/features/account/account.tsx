"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { feedback, returnPath, session, write } from "../../api/account";
import { readProfile } from "../../api/contracts";
import type { Place } from "../../api/nearby";
import "./account.css";

const offline = "Could not reach the service. Check your connection and try again.";
export function AccountNav() {
  const [name, setName] = useState("Account");
  useEffect(() => {
    let active = true;
    session().then(res => { if (active) setName(res.ok ? "Your account" : res.status === 401 ? "Sign in" : "Account"); }).catch(() => {});
    return () => { active = false; };
  }, []);
  return <><Link href="/favorites">Favorites</Link><Link href={name === "Sign in" ? "/signin" : "/account"}>{name}</Link></>;
}

export function AuthForm({ register, destination }: { register: boolean; destination: string }) {
  const [visible, show] = useState(false);
  const passwordInput = useRef<HTMLInputElement>(null);
  const [passwordError, setPasswordError] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const target = returnPath(destination);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const values = new FormData(event.currentTarget);
    const email = String(values.get("email"));
    const password = String(values.get("password"));
    if (Array.from(password).length > 128 || (register && Array.from(password).length < 15)) {
      setMessage("");
      setPasswordError("Use " + (register ? "15 to 128" : "at most 128") + " characters for your password.");
      passwordInput.current?.focus();
      return;
    }
    setBusy(true); setMessage("");
    try {
      const res = await write("/api/auth/" + (register ? "register" : "login"), "POST", { email, password });
      if (!res.ok) {
        setMessage(res.status === 409 ? "An account with this email already exists." :
          res.status === 401 ? "Email or password is incorrect." : feedback(res));
      } else if (register) {
        window.location.assign("/signin?created=1&returnTo=" + encodeURIComponent(target));
      } else window.location.replace(target);
    } catch { setMessage(offline); }
    finally { setBusy(false); }
  }
  return <section className="account-form"><h1>{register ? "Create an account" : "Welcome back"}</h1>
    <p>{register ? "Save cafés and share your own reviews." : "Sign in to your Cairo café guide."}</p>
    <form onSubmit={submit}>
      <label>Email address<input className="field" type="email" name="email" autoComplete="email" required /></label>
      <label htmlFor="password">Password</label>
      <div className="password-field"><input ref={passwordInput} id="password" className="field" name="password" type={visible ? "text" : "password"}
        autoComplete={register ? "new-password" : "current-password"} required aria-invalid={passwordError ? true : undefined}
        aria-describedby={passwordError ? "password-error" : register ? "password-hint" : undefined}
        onChange={() => { if (passwordError) setPasswordError(""); }} />
        <button type="button" aria-pressed={visible} onClick={() => show(!visible)}>{visible ? "Hide" : "Show"} password</button></div>
      {passwordError ? <small id="password-error" role="alert">{passwordError}</small> :
        register && <small id="password-hint">Use 15 to 128 characters.</small>}
      <button className="button button-primary" disabled={busy}>{busy ? "Please wait…" : register ? "Create account" : "Sign in"}</button>
      <p role="status">{message}</p>
    </form>
    <Link href={(register ? "/signin" : "/register") + "?returnTo=" + encodeURIComponent(target)}>{register ? "Sign in to an existing account" : "Create an account"}</Link>
  </section>;
}

function signIn(path: string) { window.location.replace("/signin?returnTo=" + encodeURIComponent(path)); }

export function PersonalPage({ favorites }: { favorites: boolean }) {
  const [email, setEmail] = useState("");
  const [items, setItems] = useState<Omit<Place, "distance_m">[]>([]);
  const [next, setNext] = useState<number | null>(null);
  const [offset, setOffset] = useState(0);
  const [version, reload] = useState(0);
  const [pending, setPending] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const path = favorites ? "/favorites" : "/account";
  useEffect(() => {
    let active = true;
    async function load() {
      const res = await session();
      if (!active) return;
      if (res.status === 401) { signIn(path); return; }
      if (!res.ok) throw new Error(feedback(res));
      const profile = readProfile(await res.json());
      if (!profile) throw new Error("Account data is temporarily unavailable.");
      if (favorites) {
        const list = await fetch("/api/auth/favorites?offset=" + offset, { cache: "no-store" });
        if (!active) return;
        if (list.status === 401) { signIn(path); return; }
        if (!list.ok) throw new Error(feedback(list));
        const page = await list.json();
        if (active) { setItems(page.items); setNext(page.next_offset); }
      }
      if (active) setEmail(profile.email);
    }
    load().catch(e => { if (active) setError(e instanceof TypeError ? offline : e.message); })
      .finally(() => { if (active) setPending(false); });
    return () => { active = false; };
  }, [favorites, offset, path, version]);
  function refresh(to: number) { setError(""); setPending(true); setOffset(to); reload(v => v + 1); }
  async function mutate(id?: string) {
    setBusy(true);
    try {
      const res = await write(id ? "/api/auth/favorites?id=" + id : "/api/auth/refresh", "DELETE");
      if (!res.ok) { if (res.status === 401) signIn(path); else setError(feedback(res)); return; }
      if (!id) window.location.replace("/");
      else refresh(items.length === 1 ? Math.max(0, offset - 10) : offset);
    } catch { setError(offline); }
    finally { setBusy(false); }
  }
  return <section className="personal"><h1>{favorites ? "Your favorites" : "Your account"}</h1>
    {pending ? <p role="status">Loading…</p> : error ? <><p role="alert">{error}</p><button className="button button-secondary" onClick={() => refresh(offset)}>Try again</button></> :
      email && (favorites ? <>
        {!items.length && <p>You haven’t saved any cafés here yet. <Link href="/#nearby">Explore nearby</Link></p>}
        <ul>{items.map(c => <li key={c.id}><div><Link href={"/cafes/" + c.id}><bdi>{c.name}</bdi></Link>
          <p><bdi>{c.address}</bdi></p>{c.tags.includes("synthetic-demo") && <small>Fictional demo café</small>}</div>
          <button className="button button-secondary" disabled={busy} onClick={() => mutate(c.id)}>Remove</button></li>)}</ul>
        {offset > 0 && <button className="button" onClick={() => refresh(Math.max(0, offset - 10))}>Previous</button>}
        {next !== null && <button className="button" onClick={() => refresh(next)}>Next</button>}
        {items.some(c => c.tags.includes("openstreetmap")) && <a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a>}
      </> : <><p>Signed in as <bdi>{email}</bdi></p><Link href="/favorites">View favorites</Link>
        </>)}
    {!favorites && !pending && <button className="button button-secondary" disabled={busy} onClick={() => mutate()}>Sign out</button>}
  </section>;
}

export function CafeActions({ id }: { id: string }) {
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [compose, setCompose] = useState(false);
  async function act(action: "save" | "compose" | "submit", data?: FormData) {
    setBusy(true); setMessage("");
    try {
      const profile = await session();
      if (profile.status === 401) { signIn("/cafes/" + id + (action === "save" ? "" : "#review")); return; }
      if (!profile.ok) { setMessage(feedback(profile)); return; }
      if (action === "compose") { setCompose(true); return; }
      const res = action === "save" ? await write("/api/auth/favorites?id=" + id, "PUT") :
        await write("/api/auth/review?id=" + id, "POST", { rating: Number(data?.get("rating")), comment: data?.get("comment") || null });
      if (res.status === 401) { signIn("/cafes/" + id); return; }
      if (res.ok && action === "submit") { window.location.reload(); return; }
      setMessage(res.ok ? "Saved to favorites." : res.status === 409 ? "You already reviewed this café." : feedback(res));
    } catch { setMessage(offline); }
    finally { setBusy(false); }
  }
  return <div className="cafe-actions" id="review"><button className="button button-primary" disabled={busy} onClick={() => act("save")}>Save to favorites</button>
    <button className="button button-secondary" disabled={busy} onClick={() => act("compose")}>Write a review</button>
    {compose && <form onSubmit={e => { e.preventDefault(); void act("submit",new FormData(e.currentTarget)); }}>
      <fieldset><legend>Your rating</legend>{[1,2,3,4,5].map(n => <label key={n}><input type="radio" name="rating" value={n} required /> {n} </label>)}</fieldset>
      <label>Comment (optional)<textarea className="field" name="comment" maxLength={2000} /></label>
      <button className="button button-primary" disabled={busy}>Publish review</button></form>}
    <p role="status">{message}</p></div>;
}
