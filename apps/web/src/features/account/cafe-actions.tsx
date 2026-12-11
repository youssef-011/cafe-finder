"use client";
import { useEffect, useRef, useState } from "react";
import { feedback, signIn, session, write } from "../../api/account";
import { readReview } from "../../api/detail";


type Mode = "idle" | "compose" | "delete";
const offline = "Connection unavailable. Check your connection and try again.";

export function CafeActions({ id, onReviewChange }: { id: string; onReviewChange: () => void }) {
  const [owned, setOwned] = useState<ReturnType<typeof readReview>>(null);
  const [version, reload] = useState(0);
  const [loading, setLoading] = useState(true);
  const [lookupError, setLookupError] = useState("");
  const [mode, setMode] = useState<Mode>("idle");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const firstRating = useRef<HTMLInputElement>(null);
  const editButton = useRef<HTMLButtonElement>(null);
  const cancelDelete = useRef<HTMLButtonElement>(null);
  const path = "/api/auth/review?id=" + id;
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      const profile = await session();
      if (profile.status === 401) return null;
      if (!profile.ok) throw new Error(feedback(profile));
      const res = await fetch(path, { cache: "no-store", signal: controller.signal });
      if (res.status === 404) return null;
      if (!res.ok) throw new Error(feedback(res));
      const review = readReview(await res.json());
      if (!review) throw new Error("Your review could not be read.");
      return review;
    }
    load().then(review => { if (!controller.signal.aborted) setOwned(review); })
      .catch(e => { if (!controller.signal.aborted) setLookupError(e instanceof TypeError ? offline : e.message); })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [path, version]);
  useEffect(() => {
    if (mode === "compose") firstRating.current?.focus();
    if (mode === "delete") cancelDelete.current?.focus();
  }, [mode]);
  function refreshOwner() { setLoading(true); setLookupError(""); reload(v => v + 1); }
  function close() { setMode("idle"); requestAnimationFrame(() => editButton.current?.focus()); }
  async function act(action: "save" | "compose" | "publish" | "delete", data?: FormData) {
    if (busy) return;
    setBusy(true); setMessage("");
    try {
      const profile = await session();
      const destination = "/cafes/" + id + (action === "save" ? "" : "#review");
      if (profile.status === 401) { signIn(destination); return; }
      if (!profile.ok) { setMessage(feedback(profile)); return; }
      if (action === "compose") { setMode("compose"); return; }
      const url = owned ? path + "&reviewId=" + encodeURIComponent(owned.id) : path;
      const res = action === "save" ? await write("/api/auth/favorites?id=" + id, "PUT") :
        action === "delete" ? await write(url, "DELETE") :
        await write(url, owned ? "PUT" : "POST", { rating: Number(data?.get("rating")), comment: data?.get("comment") || null });
      if (res.status === 401) { signIn(destination); return; }
      if (!res.ok) {
        if (action !== "save" && [404,409].includes(res.status)) {
          close(); refreshOwner(); onReviewChange(); setMessage("Your review changed. Check its current state.");
        } else setMessage(feedback(res));
        return;
      }
      if (action === "save") { setMessage("Saved to favorites."); return; }
      setMessage(action === "delete" ? "Review deleted." : owned ? "Review updated." : "Review published.");
      close(); refreshOwner(); onReviewChange();
    } catch { setMessage(offline); } finally { setBusy(false); }
  }
  return <div className="cafe-actions" id="review">
    {mode === "idle" && <><button className="button button-primary" disabled={busy} onClick={() => act("save")}>Save to favorites</button>
      {lookupError ? <><p role="alert">{lookupError}</p><button className="button button-secondary" onClick={refreshOwner}>Reload your review</button></> :
        <button ref={editButton} className="button button-secondary" disabled={busy || loading} onClick={() => act("compose")}>{owned ? "Edit your review" : "Write a review"}</button>}
      {owned && !lookupError && !loading && <button className="button button-secondary" onClick={() => setMode("delete")} disabled={busy}>Delete your review</button>}</>}
    {mode === "compose" && <form onSubmit={e => { e.preventDefault(); void act("publish",new FormData(e.currentTarget)); }}>
      <h2>{owned ? "Edit your review" : "Write a review"}</h2>
      <fieldset className="rating-picker"><legend>Your rating</legend>{[1,2,3,4,5].map(n => <label key={n}><input ref={n === (owned?.rating ?? 1) ? firstRating : undefined} type="radio" name="rating" value={n} defaultChecked={owned?.rating === n} required aria-label={n + " out of 5"} /><span>{n}</span></label>)}</fieldset>
      <label>Comment (optional)<textarea className="field" name="comment" defaultValue={owned?.comment ?? ""} maxLength={2000} /></label>
      <button className="button button-primary" disabled={busy}>{owned ? "Save changes" : "Publish review"}</button>
      <button type="button" className="cancel-review" disabled={busy} onClick={close}>Cancel</button></form>}
    {mode === "delete" && <section aria-labelledby="delete-title"><h2 id="delete-title">Delete your review?</h2><p>Your rating and comment will be removed from this café.</p>
      <button ref={cancelDelete} className="button button-secondary" disabled={busy} onClick={close}>Keep review</button>
      <button className="button button-primary" disabled={busy} onClick={() => act("delete")}>Confirm deletion</button></section>}
    <p role="status">{message}</p></div>;
}
