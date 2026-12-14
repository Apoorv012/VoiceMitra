"use client";

// Above every page of the public demo: that it's made up, until when, and whose page to look at.

import { useState } from "react";
import { Icon } from "@/components/Icon";
import { switchDemoView } from "@/lib/demo";
import { timeOf } from "@/lib/format";
import { signOut, useIdentity } from "@/lib/identity";
import { useT } from "@/lib/i18n";

export function DemoBar() {
  const me = useIdentity();
  const { t } = useT();
  const [busy, setBusy] = useState(false);
  if (!me?.demo_until) return null;

  const show = async (role: "patient" | "caregiver") => {
    if (role === me.role) return;
    setBusy(true);
    try {
      await switchDemoView(role);
    } catch {
      setBusy(false);
    }
  };
  const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;

  return (
    <section className="demo-bar" aria-label={t("demo_title")}>
      <p>
        <strong>{t("demo_title")}</strong> · {t("demo_until", { time: timeOf(me.demo_until, tz) })}
      </p>
      <p>{t("demo_warning")}</p>
      <p>{t(me.role === "patient" ? "demo_tip_patient" : "demo_tip_family")}</p>
      <div className="row wrap" style={{ gap: 10, marginTop: 10 }}>
        <div className="lang-switch" role="group" aria-label={t("demo_view")}>
          {(["patient", "caregiver"] as const).map((role) => (
            <button
              key={role} type="button" className={me.role === role ? "on" : ""} aria-pressed={me.role === role}
              disabled={busy} onClick={() => void show(role)}
            >
              {t(role === "patient" ? "demo_view_patient" : "demo_view_family")}
            </button>
          ))}
        </div>
        <button type="button" className="btn ghost sm" disabled={busy} onClick={() => { setBusy(true); void signOut("/"); }}>
          <Icon name="x" />{t("demo_end")}
        </button>
      </div>
    </section>
  );
}
