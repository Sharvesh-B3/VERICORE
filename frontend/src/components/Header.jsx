import React from 'react';
import { MODEL_LABEL, USE_MOCK_DATA } from '../config.js';

const pctTone = (v) => (v == null ? 'text-ink2' : v >= 100 ? 'text-ok' : v >= 95 ? 'text-warn' : 'text-err');
const fmt = (v) => (v == null ? '—' : `${Number(v).toFixed(2).replace(/\.?0+$/, '')}%`);

function BrandMark() {
  return (
    <div className="grid h-8 w-8 shrink-0 place-items-center rounded-md border border-wellEdge bg-wellHead text-teal shadow-sm" aria-hidden="true">
      <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
        <path d="M2.5 3.5L6.5 12.5L10.5 3.5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
        <path d="M10.5 12.5H14" stroke="#4285D4" strokeWidth="1.8" strokeLinecap="round" />
        <circle cx="12.5" cy="5" r="1.4" fill="currentColor" />
      </svg>
    </div>
  );
}

function TelemetryMetric({ label, value, cls = 'text-ink1' }) {
  return (
    <div className="leading-tight">
      <div className="text-[10px] font-medium uppercase tracking-[0.06em] text-ink2">{label}</div>
      <div className={`tnum text-[13px] font-semibold ${cls}`}>{value}</div>
    </div>
  );
}

export default function Header({ result, tab, setTab }) {
  const t = result?.telemetry;
  const v = result?.verification;
  const tokens = t ? (t.tokens ?? (t.tokens_in ?? 0) + (t.tokens_out ?? 0)) : null;

  return (
    <header className="sticky top-0 z-30 h-14 border-b border-edge bg-surface">
      <div className="mx-auto flex h-full max-w-[1920px] items-center justify-between gap-4 px-4">
        {/* Left: Brand Group */}
        <div className="flex items-center gap-2.5">
          <BrandMark />
          <div className="leading-none">
            <div className="flex items-center gap-2">
              <h1 className="text-[14px] font-bold tracking-[0.08em] text-ink1">VERICORE</h1>
            </div>
            <p className="mt-0.5 text-[9px] font-semibold uppercase tracking-[0.16em] text-ink2">MODERNIZE WITH PROOF</p>
          </div>
        </div>

        {/* Center: Primary Navigation */}
        <nav className="inline-flex items-center rounded-lg border border-edge bg-surface2 p-0.5" role="tablist" aria-label="Primary views">
          {['Workbench', 'Baseline Benchmark'].map((n) => {
            const active = tab === n;
            return (
              <button
                key={n}
                role="tab"
                aria-selected={active}
                onClick={() => setTab(n)}
                className={`tx rounded-md px-3.5 py-1 text-[12px] font-medium ${
                  active
                    ? 'bg-surface text-ink1 shadow-card ring-1 ring-edge/80'
                    : 'text-ink2 hover:text-ink1'
                }`}
              >
                {n}
              </button>
            );
          })}
        </nav>

        {/* Right: Persistent Environment Badges vs Live Run Telemetry */}
        <div className="flex items-center gap-4">
          <div className="hidden items-center gap-2 border-r border-edge pr-4 md:flex">
            <span className="inline-flex items-center gap-1.5 rounded-md border border-edge bg-surface2 px-2 py-1 text-[11px] font-medium text-ink2">
              Model
              <span className="font-mono text-[11px] font-medium text-signal">{t?.model || MODEL_LABEL}</span>
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-md border border-edge bg-surface2 px-2 py-1 text-[11px] font-medium text-ink2">
              Mode
              <span className={`font-mono text-[11px] font-semibold ${USE_MOCK_DATA ? 'text-warn' : 'text-ok'}`}>
                {USE_MOCK_DATA ? 'MOCK' : 'LIVE'}
              </span>
            </span>
          </div>

          <div className="flex items-center gap-4">
            <TelemetryMetric label="Latency" value={t?.latency_ms != null ? `${(t.latency_ms / 1000).toFixed(1)}s` : '—'} />
            <TelemetryMetric label="Tokens" value={tokens != null ? tokens.toLocaleString() : '—'} />
            <TelemetryMetric label="Record Parity" value={fmt(v?.record_parity_pct)} cls={pctTone(v?.record_parity_pct)} />
            <TelemetryMetric label="Field Parity" value={fmt(v?.field_parity_pct)} cls={pctTone(v?.field_parity_pct)} />
          </div>
        </div>
      </div>
    </header>
  );
}
