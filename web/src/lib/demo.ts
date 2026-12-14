"use client";

// The public demo: a made-up patient of the visitor's own, deleted after two hours (backend/demo.py).

import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import { homePath, useIdentity, type Me } from "@/lib/identity";
import type { MessageKey } from "@/lib/i18n";

/** A full load on purpose: the next page belongs to someone else, so nothing cached may carry over. */
function open(me: Me) {
  window.location.assign(homePath(me));
}

export function useStartDemo() {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<MessageKey | null>(null);

  const start = async () => {
    setBusy(true);
    setProblem(null);
    try {
      open(await api<Me>("/api/auth/demo", { method: "POST" })); // stays busy while the page changes
    } catch (err) {
      const status = err instanceof ApiError ? err.status : 0;
      setProblem(status === 409 ? "demo_signed_in" : status === 429 ? "demo_busy" : status === 404 ? "demo_off" : "demo_error");
      setBusy(false);
    }
  };
  return { start, busy, problem };
}

/** Whether the person looking is a demo visitor. */
export function useIsDemo(): boolean {
  return Boolean(useIdentity()?.demo_until);
}

/** See the demo patient as themself, or as their family does. */
export async function switchDemoView(role: "patient" | "caregiver"): Promise<void> {
  open(await api<Me>("/api/auth/demo/view", { method: "POST", json: { role } }));
}

/** What a refused demo call says, or null when it was refused for another reason. */
export function demoLimitKey(err: unknown, kind: "voice" | "chat"): MessageKey | null {
  if (!(err instanceof ApiError) || err.status !== 429) return null;
  if (err.message === "demo_visitor_limit") return kind === "voice" ? "demo_no_calls" : "demo_no_messages";
  return err.message === "demo_day_limit" ? (kind === "voice" ? "demo_no_calls_today" : "demo_no_messages_today") : null;
}
