import React from 'react';
import { MODEL_LABEL, USE_MOCK_DATA } from '../config.js';

const tone = { emerald: 'text-emerald-300 border-emerald-500/40 bg-emerald-500/10', amber: 'text-amber-300 border-amber-500/40 bg-amber-500/10', rose: 'text-rose-300 border-rose-500/40 bg-rose-500/10', zinc: 'text-zinc-300 border-zinc-700 bg-zinc-800/60' };
export const Pill = ({ label, value, t = 'zinc' }) => (
  <span className={`inline-flex items-baseline gap-1.5 rounded border px-2 py-0.5 text-xs font-mono ${tone[t]}`}>
    <span className="text-zinc-500">{label}</span><span>{value}</span>
  </span>
);

const pctTone = (v) => (v == null ? 'zinc' : v >= 100 ? 'emerald' : v >= 95 ? 'amber' : 'rose');
const fmt = (v) => (v == null ? '—' : `${Number(v).toFixed(2).replace(/\.00$/, '.0')}%`);

export default function Header({ result, tab, setTab }) {
  const t = result?.telemetry;
  const v = result?.verification;
  const tokens = t ? (t.tokens ?? (t.tokens_in ?? 0) + (t.tokens_out ?? 0)) : null;
  return (
    <header className="sticky top-0 z-30 border-b border-zinc-800 bg-zinc-950/95 backdrop-blur">
      <div className="mx-auto flex max-w-[1600px] flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
        <h1 className="text-lg font-semibold tracking-tight text-zinc-100">
          VERICORE <span className="font-normal text-zinc-500">Modernize With Proof</span>
        </h1>
        <div className="flex flex-wrap items-center gap-2" aria-label="Live telemetry">
          <Pill label="Model" value={t?.model || MODEL_LABEL} />
          <Pill label="Latency" value={t?.latency_ms != null ? `${(t.latency_ms / 1000).toFixed(1)}s` : '—'} />
          <Pill label="Tokens" value={tokens != null ? tokens.toLocaleString() : '—'} />
          <Pill label="Record Parity" value={fmt(v?.record_parity_pct)} t={pctTone(v?.record_parity_pct)} />
          <Pill label="Field Parity" value={fmt(v?.field_parity_pct)} t={pctTone(v?.field_parity_pct)} />
          {USE_MOCK_DATA && <Pill label="Data" value="mock" t="amber" />}
        </div>
        <nav className="ml-auto flex rounded-md border border-zinc-800 p-0.5" role="tablist">
          {['Workbench', 'Baseline Benchmark'].map((n) => (
            <button key={n} role="tab" aria-selected={tab === n} onClick={() => setTab(n)}
              className={`rounded px-3 py-1 text-sm ${tab === n ? 'bg-zinc-800 text-zinc-100' : 'text-zinc-400 hover:text-zinc-200'}`}>{n}</button>
          ))}
        </nav>
      </div>
    </header>
  );
}
