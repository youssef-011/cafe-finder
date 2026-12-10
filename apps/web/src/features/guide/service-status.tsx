"use client";

import { useState } from "react";
import { fetchHealth } from "../../api/client";
import { Notice } from "../../components/notice";

type Status = Awaited<ReturnType<typeof fetchHealth>> | "unchecked" | "checking";

function statusNotice(status: Status) {
  if (status === "unchecked") return <Notice kind="neutral">Check whether the API is responding.</Notice>;
  if (status === "checking") return <Notice kind="neutral">Checking the API…</Notice>;
  if (status.ok) return <Notice kind="success">The API is responding.</Notice>;
  if (status.kind === "limited") {
    const delay = status.retryAfter;
    const wait = delay && /^\d+$/u.test(delay) ? ` Try again in ${delay} seconds.` : " Try again later.";
    return <Notice kind="warning">Too many requests.{wait}</Notice>;
  }
  if (status.kind === "unavailable") {
    return <Notice kind="error">The service is temporarily unavailable. Try again shortly.</Notice>;
  }
  return <Notice kind="error">The status check failed. Try again shortly.</Notice>;
}

export function ServiceStatus() {
  const [status, setStatus] = useState<Status>("unchecked");
  const checking = status === "checking";

  async function check() {
    if (checking) return;
    setStatus("checking");
    setStatus(await fetchHealth());
  }

  return (
    <section className="service" aria-labelledby="service-heading">
      <h3 id="service-heading">Service status</h3>
      <div role="status">{statusNotice(status)}</div>
      <button className="button button-secondary" type="button" aria-disabled={checking} onClick={check}>
        Check API status
      </button>
    </section>
  );
}
