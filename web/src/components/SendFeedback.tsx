"use client";

// "Send feedback" for anyone signed in, the demo included. It lands with the homepage's messages on the staff side.

import { useId, useState, type FormEvent } from "react";
import { Icon } from "@/components/Icon";
import { api, ApiError } from "@/lib/api";
import { useT, type MessageKey } from "@/lib/i18n";

export function SendFeedback() {
  const { t } = useT();
  const ids = useId();
  const [open, setOpen] = useState(false);
  const [message, setMessage] = useState("");
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<MessageKey | null>(null);
  const [sent, setSent] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!message.trim()) return setProblem("fb_empty");
    setBusy(true);
    setProblem(null);
    try {
      await api("/api/feedback", { method: "POST", json: { message: message.trim(), email: email.trim() || null } });
      setSent(true);
      setOpen(false);
      setMessage("");
    } catch (err) {
      setProblem(err instanceof ApiError && err.status === 422 ? "fb_bad_email"
        : err instanceof ApiError && err.status === 429 ? "fb_busy" : "fb_error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="card">
      <div className="row top">
        <Icon name="send" className="lg" />
        <div className="grow">
          <h2>{t("fb_title")}</h2>
          <p className="small ink-2" style={{ margin: "4px 0 12px" }} role={sent ? "status" : undefined}>
            {t(sent ? "fb_thanks" : "fb_sub")}
          </p>
          {!open ? (
            <button type="button" className="btn secondary" onClick={() => { setOpen(true); setSent(false); }}>
              {t(sent ? "fb_more" : "fb_open")}
            </button>
          ) : (
            <form onSubmit={(e) => void submit(e)} noValidate style={{ display: "grid", gap: 14 }}>
              <div className="field">
                <label htmlFor={`${ids}-m`}>{t("fb_message")}</label>
                <textarea id={`${ids}-m`} value={message} onChange={(e) => setMessage(e.target.value)} maxLength={2000} rows={4} autoFocus />
                <span className="hint">{t("fb_hint")}</span>
              </div>
              <div className="field">
                <label htmlFor={`${ids}-e`}>{t("fb_email")}</label>
                <input id={`${ids}-e`} type="email" inputMode="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} maxLength={200} />
              </div>
              {problem && <div className="callout crit" role="alert"><Icon name="alert" /><p>{t(problem)}</p></div>}
              <div className="row" style={{ gap: 8 }}>
                <button type="submit" className="btn" disabled={busy}>{t("send")}</button>
                <button type="button" className="btn ghost" onClick={() => { setOpen(false); setProblem(null); }}>{t("f_cancel")}</button>
              </div>
            </form>
          )}
        </div>
      </div>
    </section>
  );
}
