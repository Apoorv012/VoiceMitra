"use client";

import Link from "next/link";
import { useStartDemo } from "@/lib/demo";
import { translate } from "@/lib/i18n";
import s from "./landing.module.css";

/** The homepage's main button: opens a made-up patient of the visitor's own. */
export function TryDemo() {
  const { start, busy, problem } = useStartDemo();
  return (
    <>
      <button type="button" className={`${s.b} ${s.lg} ${s.dark}`} disabled={busy} onClick={() => void start()}>
        {busy ? "Opening…" : "Try the demo"}
      </button>
      {problem && (
        <p className={s.demoProblem} role="alert">
          {translate("en", problem)} {problem === "demo_signed_in" && <Link href="/login">Go to your page</Link>}
        </p>
      )}
    </>
  );
}
