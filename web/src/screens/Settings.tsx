import { NumberInput } from "../components/NumberInput";
import { BellSimpleRinging, CheckCircle, WarningCircle } from "@phosphor-icons/react";
import { useEffect, useRef, useState } from "react";
import { Sheet } from "../components/Sheet";
import { fetchLastRun, fetchRecentScores, saveSettings } from "../lib/api";
import { useApp } from "../lib/app";
import { BUYER_PAYS } from "../lib/flip";
import { ago, CATEGORY_NAME, SITE_NAME } from "../lib/format";
import { disablePush, enablePush, pushState, sendTestPush, type PushState } from "../lib/push";
import { supabase } from "../lib/supabase";
import type { Category, JobRun, Settings as S, Site } from "../lib/types";

const PLATFORMS: { id: string; label: string; fee: number }[] = [
  { id: "ebay", label: "eBay", fee: 13 },
  { id: "poshmark", label: "Poshmark", fee: 20 },
  { id: "depop", label: "Depop", fee: 3.3 },
];

export function Settings() {
  const app = useApp();
  const st = app.settings;
  const [push, setPush] = useState<PushState | null>(null);
  const [pushBusy, setPushBusy] = useState(false);
  const [run, setRun] = useState<JobRun | null>(null);
  const [pwOpen, setPwOpen] = useState(false);
  const timer = useRef<number | undefined>(undefined);
  const [recent, setRecent] = useState<{ deal_score: number; signals: string[] }[] | null>(null);

  useEffect(() => {
    pushState().then(setPush);
    fetchLastRun().then(setRun).catch(() => undefined);
    fetchRecentScores().then(setRecent).catch(() => undefined);
  }, []);

  const pending = useRef<Partial<S>>({});

  // Leaving Settings within the save delay still saves what was typed.
  useEffect(
    () => () => {
      window.clearTimeout(timer.current);
      if (Object.keys(pending.current).length) saveSettings(app.userId, pending.current).catch(() => undefined);
    },
    [app.userId],
  );

  if (!st) return <div className="screen" />;

  const update = (patch: Partial<S>, now = false) => {
    const next = { ...st, ...patch };
    app.setSettings(next);
    window.clearTimeout(timer.current);
    pending.current = { ...pending.current, ...patch };
    const go = async () => {
      const body = pending.current;
      pending.current = {};
      try {
        await saveSettings(app.userId, body);
      } catch {
        app.toast("Couldn't save settings. Check your connection.");
      }
    };
    if (now) go();
    else timer.current = window.setTimeout(go, 600);
  };

  const onEnable = async () => {
    setPushBusy(true);
    try {
      setPush(await enablePush(app.userId));
    } catch (e) {
      app.toast(e instanceof Error ? e.message : "Couldn't turn on notifications");
    }
    setPushBusy(false);
  };
  const onDisable = async () => {
    setPushBusy(true);
    await disablePush().catch(() => undefined);
    setPush(await pushState());
    setPushBusy(false);
  };
  const onTest = async () => {
    setPushBusy(true);
    try {
      app.toast(await sendTestPush());
    } catch (e) {
      app.toast(e instanceof Error ? e.message : "Test failed");
    }
    setPushBusy(false);
  };

  const quiet = st.quiet_hours;
  const sites = run?.summary?.sites ?? {};

  return (
    <div className="screen">
      <header className="screen-head">
        <h1 className="screen-title">Settings</h1>
      </header>

      <h2 className="group-title">Notifications</h2>
      <div className="group">
        <div className="group-row">
          <BellSimpleRinging size={22} />
          <div className="grow">
            <div className="title">Deal alerts</div>
            <div className="sub" style={{ whiteSpace: "normal" }}>
              {push === "on" && "On for this iPhone"}
              {push === "off" && "Off. Turn on to hear about great deals."}
              {push === "denied" && "Blocked. Allow them in iPhone Settings › Notifications › Snag."}
              {push === "needs-install" && "Add Snag to your Home Screen first (Share › Add to Home Screen), then open it from there."}
              {push === "unsupported" && "This browser can't receive notifications."}
              {push === null && "Checking…"}
            </div>
          </div>
        </div>
        {push === "off" && (
          <div className="group-row">
            <button className="btn btn-primary btn-block" onClick={onEnable} disabled={pushBusy}>
              Enable notifications
            </button>
          </div>
        )}
        {push === "on" && (
          <div className="group-row" style={{ gap: 8 }}>
            <button className="btn" style={{ flex: 1 }} onClick={onTest} disabled={pushBusy}>
              Send a test
            </button>
            <button className="btn" style={{ flex: 1 }} onClick={onDisable} disabled={pushBusy}>
              Turn off
            </button>
          </div>
        )}
      </div>

      <h2 className="group-title">Alerts</h2>
      <div className="group">
        <div className="group-row" style={{ display: "grid", gap: 8 }}>
          <label htmlFor="thr" style={{ display: "flex", justifyContent: "space-between" }}>
            <span className="title">Alert me at a deal score of</span>
            <span className="num" style={{ fontSize: 23 }}>{st.alert_threshold}</span>
          </label>
          <input
            id="thr"
            type="range"
            min={50}
            max={95}
            step={5}
            value={st.alert_threshold}
            onChange={(e) => update({ alert_threshold: Number(e.target.value) })}
            style={{ width: "100%", accentColor: "var(--ink)", minHeight: 44 }}
          />
          <span className="sub" style={{ whiteSpace: "normal" }}>
            {recent && recent.length > 0 ? (
              <>
                {(() => {
                  const n = recent.filter((r) => r.deal_score >= st.alert_threshold && !r.signals.some((x) => x.startsWith("ai_"))).length;
                  return (
                    <strong style={{ color: "var(--ink)", fontWeight: 600 }}>
                      {n === 0 ? "No alerts" : n === 1 ? "1 alert" : n + " alerts"} from the past week's {recent.length} deals.{" "}
                    </strong>
                  );
                })()}
                Lower means more. Everything still lands in Deals.
              </>
            ) : (
              "Lower means more alerts. Everything else still lands in Deals."
            )}
          </span>
        </div>
        <div className="group-row">
          <div className="grow">
            <div className="title">Quiet hours</div>
            <div className="sub">No alerts overnight</div>
          </div>
          <label className="switch">
            <input
              type="checkbox"
              aria-label="Quiet hours"
              checked={Boolean(quiet)}
              onChange={(e) => update({ quiet_hours: e.target.checked ? { start: "22:00", end: "07:00" } : null }, true)}
            />
            <span />
          </label>
        </div>
        {quiet && (
          <div className="group-row form-2">
            <div className="field">
              <label htmlFor="qs">From</label>
              <input id="qs" className="input" type="time" value={quiet.start} onChange={(e) => update({ quiet_hours: { ...quiet, start: e.target.value } })} />
            </div>
            <div className="field">
              <label htmlFor="qe">Until</label>
              <input id="qe" className="input" type="time" value={quiet.end} onChange={(e) => update({ quiet_hours: { ...quiet, end: e.target.value } })} />
            </div>
          </div>
        )}
      </div>

      <h2 className="group-title">Where you resell</h2>
      <div className="group">
        <div className="group-row form-2">
          <div className="field">
            <label htmlFor="plat">Platform</label>
            <select
              id="plat"
              className="input"
              value={st.resale_platform}
              onChange={(e) => {
                const p = PLATFORMS.find((x) => x.id === e.target.value);
                update({ resale_platform: e.target.value, fee_pct: p?.fee ?? st.fee_pct }, true);
              }}
            >
              {PLATFORMS.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.label}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="fee">Fees</label>
            <div className="input-money">
              <NumberInput id="fee" className="input" value={st.fee_pct} onChange={(n) => n != null && n <= 50 && update({ fee_pct: n })} style={{ paddingLeft: 12, paddingRight: 28 }} />
              <span style={{ left: "auto", right: 12 }}>%</span>
            </div>
          </div>
        </div>
      </div>

      <h2 className="group-title">Shipping estimates</h2>
      <div className="group">
        {(Object.keys(CATEGORY_NAME) as Category[]).map((c) => (
          <div className="group-row" key={c}>
            <label className="grow title" htmlFor={"ship-" + c}>
              {CATEGORY_NAME[c]}
            </label>
            <div className="input-money" style={{ width: 96 }}>
              <span>$</span>
              <NumberInput
                id={"ship-" + c}
                className="input"
                value={st.shipping_estimates[c] ?? 0}
                onChange={(n) => n != null && update({ shipping_estimates: { ...st.shipping_estimates, [c]: n } })}
              />
            </div>
          </div>
        ))}
      </div>
      <p className="group-note">
        {BUYER_PAYS.includes(st.resale_platform)
          ? "Used when a listing doesn't say what shipping costs. Selling on " +
            (PLATFORMS.find((x) => x.id === st.resale_platform)?.label ?? "there") +
            ", your buyer pays for the label, so nothing is taken off for sending it on."
          : "Used when a listing doesn't say what shipping costs, and for sending it on to your buyer."}
      </p>

      <h2 className="group-title">Scanning</h2>
      <div className="group">
        {((st.uk_buying ? ["ebay_uk", "ebay", "poshmark", "depop"] : ["ebay", "poshmark", "depop"]) as Site[]).map((site) => {
          const v = sites[site];
          const ok = v && v.ok > 0;
          const text =
            site === "depop"
              ? "Not scanned. Depop blocks automatic access."
              : !v
                ? "Waiting for the first scan"
                : !ok && !v.failed && !v.error
                  ? "Not part of the last scan"
                  : ok
                  ? v.fetched + " listings checked " + ago(run?.finished_at)
                  : v.error?.includes("EBAY_CLIENT")
                    ? "Waiting for eBay to approve the app"
                    : "Didn't answer last time, retrying hourly";
          return (
            <div className="group-row" key={site}>
              {ok ? <CheckCircle size={22} className="gain" /> : <WarningCircle size={22} className="muted" />}
              <div className="grow">
                <div className="title">{SITE_NAME[site]}</div>
                <div className="sub" style={{ whiteSpace: "normal" }}>{text}</div>
              </div>
            </div>
          );
        })}
      </div>

      <h2 className="group-title">Account</h2>
      <div className="group">
        <div className="group-row">
          <div className="grow">
            <div className="title">Signed in as</div>
            <div className="sub">{app.email}</div>
          </div>
        </div>
        <button className="group-row" onClick={() => setPwOpen(true)}>
          <span className="grow title">Change password</span>
        </button>
        <button className="group-row" onClick={() => {
            for (const k of Object.keys(localStorage)) if (k.startsWith("snag-feed:")) localStorage.removeItem(k);
            supabase.auth.signOut();
          }}>
          <span className="grow title loss">Sign out</span>
        </button>
      </div>

      {pwOpen && <PasswordSheet onClose={() => setPwOpen(false)} />}
    </div>
  );
}

function PasswordSheet({ onClose }: { onClose: () => void }) {
  const app = useApp();
  const [pw, setPw] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (pw.length < 8) return setError("Use at least 8 characters.");
    setBusy(true);
    const { error } = await supabase.auth.updateUser({ password: pw });
    setBusy(false);
    if (error) return setError(error.message);
    app.toast("Password changed");
    onClose();
  };
  return (
    <Sheet title="Change password" onClose={onClose}>
      <form className="form" onSubmit={submit}>
        <div className="field">
          <label htmlFor="npw">New password</label>
          <input id="npw" className="input" type="password" autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} />
          <span className="hint">At least 8 characters. Your iPhone can suggest a strong one.</span>
        </div>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <button className="btn btn-primary btn-block" disabled={busy}>
          Change password
        </button>
      </form>
    </Sheet>
  );
}
