import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { LANG, setLang, t, type Lang } from "./i18n";

const PATHS = {
  today: "M12 3a9 9 0 1 0 9 9M12 7a5 5 0 1 0 5 5M12 3v4M21 12h-4",
  trend: "M4 19h16M4 15l5-5 4 3 7-7M15 6h5v5",
  coach: "M21 11.5a8.4 8.4 0 0 1-12.2 7.6L3.5 20.5l1.4-5.1A8.5 8.5 0 1 1 21 11.5Z",
  train: "M6.5 7v10M17.5 7v10M3 9.5v5M21 9.5v5M6.5 12h11",
  target: "M12 21a9 9 0 1 0-9-9 9 9 0 0 0 9 9ZM12 16.5a4.5 4.5 0 1 0-4.5-4.5 4.5 4.5 0 0 0 4.5 4.5ZM12 12h.01",
  gear: "M4 7h10M18 7h2M4 17h2M10 17h10M16 4.5v5M8 14.5v5",
  sync: "M20 11a8 8 0 0 0-14.3-4.5M4 5v4h4M4 13a8 8 0 0 0 14.3 4.5M20 19v-4h-4",
  plus: "M12 5v14M5 12h14",
  minus: "M5 12h14",
  camera: "M4 8h3l2-3h6l2 3h3v11H4ZM12 16a3.3 3.3 0 1 0 0-6.6 3.3 3.3 0 0 0 0 6.6Z",
  send: "M12 19V5M6 11l6-6 6 6",
  check: "M5 12.5l4.5 4.5L19 7.5",
  close: "M6 6l12 12M18 6 6 18",
  chevron: "M9 5l7 7-7 7",
  back: "M15 5l-7 7 7 7",
  up: "M6 15l6-6 6 6",
  down: "M6 9l6 6 6-6",
  edit: "M4 20h4l11-11-4-4L4 16ZM13.5 6.5l4 4",
  search: "M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14ZM20 20l-4-4",
  walk: "M13 5.5a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3ZM9 21l2.5-6M15 21l-1-5-3-3 1-5-4 2-1 3M12 8l2 3 3 1",
  bike: "M5.5 20a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7ZM18.5 20a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7ZM5.5 16.5 9 9h6l3.5 7.5M9 9l3.5 7.5L15 9M8 6h3",
  moon: "M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5Z",
  play: "M8 5.5v13l11-6.5Z",
  pause: "M9 5v14M15 5v14",
  archive: "M4 5h16v4H4ZM6 9v10h12V9M10 13h4",
  timer: "M12 21a8 8 0 1 0 0-16 8 8 0 0 0 0 16ZM12 9v4l2.5 1.5M9 2h6",
  heart: "M12 20s-8-4.6-8-10.5A4.5 4.5 0 0 1 12 6.7a4.500 4.500 0 0 1 8 2.8C20 15.4 12 20 12 20Z",
  trash: "M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3",
  list: "M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01",
  scale: "M6 4h12a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2ZM8 10.5a5.5 5.5 0 0 1 8 0M12 12l1.5-3",
  meal: "M7 3v6a2.5 2.5 0 0 0 5 0V3M9.5 11.5V21M9.5 3v5M18 21V3c-2 1.2-3 3.8-3 7v4h3",
  info: "M12 11v6M12 7.5v.01M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z",
  warn: "M12 9.5v4M12 17v.01M10.3 4.3 2.7 18a2 2 0 0 0 1.7 3h15.2a2 2 0 0 0 1.7-3L13.7 4.3a2 2 0 0 0-3.4 0Z",
} as const;
export type IconName = keyof typeof PATHS;
export const Icon = ({ name, size = 22 }: { name: IconName; size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d={PATHS[name]} /></svg>
);

/** Fetch on mount; keeps old data while reloading. */
export function useLoad<T>(fn: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const seq = useRef(0);
  const reload = useCallback(() => {
    const mine = ++seq.current;
    setError(null);
    return fn().then(
      (d) => { if (mine === seq.current) setData(d); },
      (e: Error) => { if (mine === seq.current) setError(e.message); },
    );
  }, deps); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { void reload(); }, [reload]);
  return { data, error, reload };
}

export const errorText = (e: unknown) => (e instanceof Error ? e.message : t("Coś poszło nie tak"));

export const Card = ({ title, action, children, className = "", style }: {
  title?: React.ReactNode; action?: React.ReactNode; children: React.ReactNode; className?: string; style?: React.CSSProperties;
}) => (
  <section className={`card ${className}`} style={style}>
    {(title || action) && <header className="card-head">{title && <h2>{title}</h2>}{action}</header>}
    {children}
  </section>
);

/** A card that shows only its title until asked: detail stays one tap away. */
export const Fold = ({ title, meta, children }: { title: React.ReactNode; meta?: React.ReactNode; children: React.ReactNode }) => (
  <details className="card fold">
    <summary><h2>{title}</h2>{meta != null && <span className="muted">{meta}</span>}<Icon name="down" size={16} /></summary>
    <div>{children}</div>
  </details>
);

export const Loading = ({ error, retry }: { error: string | null; retry: () => void }) =>
  error ? (
    <div className="card state"><p>{error}</p><button type="button" className="btn" onClick={() => retry()}>{t("Spróbuj ponownie")}</button></div>
  ) : (
    <div className="skeletons" aria-label={t("Wczytywanie")}><div /><div /><div /></div>
  );

/** Compact empty state: icon, one line, optional action. */
export const Empty = ({ icon, children, action }: { icon: IconName; children: React.ReactNode; action?: React.ReactNode }) => (
  <div className="empty"><span className="empty-icon"><Icon name={icon} size={20} /></span><p>{children}</p>{action}</div>
);

export function Segmented<T extends string | number>({ value, options, onChange, label, className = "" }: {
  value: T; options: { value: T; label: string; disabled?: boolean }[]; onChange: (v: T) => void; label: string; className?: string;
}) {
  const index = options.findIndex((o) => o.value === value);
  return (
    <div className={`segmented ${className}`} role="radiogroup" aria-label={label} style={{ "--n": options.length, "--i": Math.max(0, index) } as React.CSSProperties}>
      {index >= 0 && <span className="seg-thumb" aria-hidden />}
      {options.map((o) => (
        <button key={o.value} type="button" role="radio" aria-checked={o.value === value} disabled={o.disabled} onClick={() => onChange(o.value)}>{o.label}</button>
      ))}
    </div>
  );
}

/** PL / EN. The names stay in their own language; switching reloads the page. */
export const LangSwitch = () => (
  <Segmented<Lang> label="Język / Language" className="lang" value={LANG} onChange={setLang} options={[{ value: "pl", label: "PL" }, { value: "en", label: "EN" }]} />
);

export function Sheet({ title, onClose, children }: { title: string; onClose: () => void; children: React.ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current!;
    if (d.open) return;
    d.showModal();
    // focus the sheet itself, not its close button, so nothing is ringed on open
    if (!d.querySelector("[autofocus]")) d.querySelector<HTMLElement>(".sheet-body")!.focus();
  }, []);
  return createPortal(
    <dialog ref={ref} className="sheet" aria-label={title} onCancel={(e) => { e.preventDefault(); e.stopPropagation(); onClose(); }} onClick={(e) => { e.stopPropagation(); if (e.target === ref.current) onClose(); }}>
      <div className="sheet-body" tabIndex={-1}>
        <span className="grabber" aria-hidden />
        <header><h2>{title}</h2><button type="button" className="icon-btn small" onClick={onClose} aria-label={t("Zamknij")}><Icon name="close" size={16} /></button></header>
        {children}
      </div>
    </dialog>,
    document.body,
  );
}

export const Field = ({ label, children }: { label: string; children: React.ReactNode }) => (
  <label className="field"><span>{label}</span>{children}</label>
);

/** Big +/- control for small numbers (sets, frequency, weight). */
export function Stepper({ label, value, onChange, step = 1, min = 0, max = 999, format = String }: {
  label: string; value: number; onChange: (v: number) => void; step?: number; min?: number; max?: number; format?: (v: number) => string;
}) {
  const clamp = (v: number) => Math.round(Math.max(min, Math.min(max, v)) * 100) / 100;
  return (
    <div className="stepper" role="group" aria-label={label}>
      <span>{label}</span>
      <div>
        <button type="button" aria-label={t("{label}: mniej", { label })} disabled={value <= min} onClick={() => onChange(clamp(value - step))}><Icon name="minus" size={18} /></button>
        <output>{format(value)}</output>
        <button type="button" aria-label={t("{label}: więcej", { label })} disabled={value >= max} onClick={() => onChange(clamp(value + step))}><Icon name="plus" size={18} /></button>
      </div>
    </div>
  );
}

/** Two-tap destructive button, no browser confirm dialogs. */
export function ConfirmButton({ onConfirm, label, confirm = t("Na pewno?"), className = "btn quiet" }: { onConfirm: () => void; label: React.ReactNode; confirm?: string; className?: string }) {
  const [armed, setArmed] = useState(false);
  useEffect(() => {
    if (!armed) return;
    const t = setTimeout(() => setArmed(false), 3000);
    return () => clearTimeout(t);
  }, [armed]);
  return (
    <button type="button" className={`${className} ${armed ? "armed" : ""}`} onClick={() => (armed ? (setArmed(false), onConfirm()) : setArmed(true))}>
      {armed ? confirm : label}
    </button>
  );
}
