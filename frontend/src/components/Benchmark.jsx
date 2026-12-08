import React, { useEffect, useState } from 'react';
import { benchmark } from '../api.js';

const show = (r, k) => (r.pct ? `${r[k]}%` : r[k]);
const secs = (s) => {
  const m = /(\d+(?:\.\d+)?)\s*s/i.exec(String(s));
  return m ? Number(m[1]) : null;
};

function ComparisonBar({ label, value, cls, width, hatch }) {
  return (
    <div className="flex items-center gap-3">
      <span className="w-20 shrink-0 text-[11px] font-medium text-ink2">{label}</span>
      <div className="h-5 flex-1 overflow-hidden rounded bg-surface2 ring-1 ring-inset ring-edge">
        <div
          className={`h-full rounded-sm ${hatch ? 'hatch-err border border-err/50' : cls}`}
          style={{ width: `${Math.max(width, 2)}%` }}
        />
      </div>
      <span className="tnum w-32 shrink-0 truncate text-right font-mono text-[11px] font-semibold text-ink1">
        {value}
      </span>
    </div>
  );
}

function KpiCard({ row }) {
  const baselineText = show(row, 'baseline');
  const vericoreText = show(row, 'vericore');
  const delta =
    row.pct && typeof row.vericore === 'number' && typeof row.baseline === 'number'
      ? `+${(row.vericore - row.baseline).toFixed(1).replace(/\.0$/, '')}%`
      : null;

  return (
    <div className="card flex flex-col justify-between p-4">
      <div className="flex items-start justify-between gap-2">
        <span className="text-[11px] font-semibold uppercase tracking-[0.06em] text-ink2">{row.metric}</span>
        {delta && (
          <span className="tnum rounded-full border border-ok/30 bg-ok/10 px-2 py-0.5 font-mono text-[10px] font-semibold text-ok">
            {delta}
          </span>
        )}
      </div>
      <div className="mt-3 flex items-baseline justify-between gap-3">
        <div>
          <div className="text-[10px] font-medium text-ink2">VERICORE</div>
          <div className="tnum text-[22px] font-bold tracking-tight text-ok">{vericoreText}</div>
        </div>
        <div className="text-right">
          <div className="text-[10px] font-medium text-ink2">Direct Baseline</div>
          <div className="tnum font-mono text-[13px] font-semibold text-err">{baselineText}</div>
        </div>
      </div>
    </div>
  );
}

export default function Benchmark() {
  const [data, setData] = useState(null);
  useEffect(() => {
    benchmark().then(setData);
  }, []);

  if (!data) {
    return (
      <div className="card p-8 text-center text-[12px] text-ink2">
        Loading benchmark metrics…
      </div>
    );
  }

  const rows = Array.isArray(data) ? data : data.rows || [];
  const kpiRows = rows.slice(0, 4);
  const bars = rows.filter((r) => r.pct);
  const time = rows.find((r) => /time/i.test(r.metric));
  const tb = time && secs(time.baseline);
  const tv = time && secs(time.vericore);

  return (
    <div className="space-y-4">
      {/* Title row: pill lives in the same flex row as the title, so nothing overlaps the subtitle */}
      <header className="space-y-1">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-[18px] font-bold tracking-tight text-ink1">Baseline Benchmark</h2>
          <span className="inline-flex max-w-full shrink-0 items-center gap-1.5 whitespace-nowrap rounded-md border border-edge bg-surface px-2.5 py-1 font-mono text-[11px] text-ink2 shadow-card">
            <span className={`h-2 w-2 rounded-full ${data.source === 'fallback' ? 'bg-warn' : 'bg-ok'}`} />
            Source: {data.source === 'fallback' ? 'Built-in reference fallback' : 'Live evaluate.py'}
          </span>
        </div>
        <p className="text-[12px] text-ink2">
          Compare direct Gemini output against VERICORE&apos;s modernization and verification workflow
        </p>
      </header>

      {data.source === 'fallback' && (
        <div
          role="status"
          className="flex items-center gap-2.5 rounded-lg border border-warn/50 bg-warn/10 px-4 py-2.5 text-[12px] text-ink1 shadow-card"
        >
          <span className="rounded bg-warn/20 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-warn">
            FALLBACK DATA
          </span>
          <span>
            Showing built-in fallback numbers until <code className="font-mono text-[11px]">evaluate.py</code> results are served by{' '}
            <code className="font-mono text-[11px]">/api/benchmark</code>.
          </span>
        </div>
      )}

      {/* Top 4-Card KPI Strip */}
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {kpiRows.map((row) => (
          <KpiCard key={row.metric} row={row} />
        ))}
      </div>

      {/* Side-by-Side Visual Comparison & Precision Metrics Table */}
      <div className="grid gap-4 xl:grid-cols-[1.05fr_1fr]">
        {/* Left: Visual Comparison Bars */}
        <section className="card overflow-hidden">
          <div className="flex items-center justify-between border-b border-edge bg-surface2/70 px-4 py-2.5">
            <h3 className="text-[12px] font-semibold text-ink1">Baseline vs. VERICORE Performance</h3>
            <div className="flex items-center gap-3 text-[11px] text-ink2">
              <span className="inline-flex items-center gap-1.5">
                <i className="inline-block h-2.5 w-2.5 rounded-sm bg-teal" />
                VERICORE
              </span>
              <span className="inline-flex items-center gap-1.5">
                <i className="inline-block h-2.5 w-2.5 rounded-sm bg-err" />
                Direct Gemini
              </span>
            </div>
          </div>

          <div className="space-y-5 p-4">
            {bars.map((r) => (
              <div
                key={r.metric}
                className="space-y-1.5"
                role="img"
                aria-label={`${r.metric}: baseline ${r.baseline}%, VERICORE ${r.vericore}%`}
              >
                <p className="text-[12px] font-semibold text-ink1">{r.metric}</p>
                <ComparisonBar label="Baseline" value={`${r.baseline}%`} cls="bg-err" width={r.baseline} />
                <ComparisonBar label="VERICORE" value={`${r.vericore}%`} cls="bg-teal" width={r.vericore} />
              </div>
            ))}

            {time && (
              <div
                className="space-y-1.5 border-t border-edge pt-4"
                role="img"
                aria-label={`Time-to-Parity: baseline ${time.baseline}, VERICORE ${time.vericore}`}
              >
                <p className="text-[12px] font-semibold text-ink1">Time-to-Parity</p>
                <ComparisonBar
                  label="Baseline"
                  value={String(time.baseline)}
                  cls="bg-err"
                  width={tb != null && tv != null ? 100 : 100}
                  hatch={tb == null}
                />
                <ComparisonBar
                  label="VERICORE"
                  value={String(time.vericore)}
                  cls="bg-teal"
                  width={tb != null && tv != null ? (tv / tb) * 100 : 24}
                />
                {(tb == null || tv == null) && (
                  <p className="text-[11px] text-ink2">
                    Hatched bar indicates unbounded non-convergence (no deterministic verification loop in baseline); lengths are not to scale.
                  </p>
                )}
              </div>
            )}
          </div>
        </section>

        {/* Right: Detailed Precision KPI Matrix */}
        <section className="card overflow-hidden">
          <div className="flex items-center justify-between border-b border-edge bg-surface2/70 px-4 py-2.5">
            <h3 className="text-[12px] font-semibold text-ink1">Detailed KPI Matrix</h3>
            <span className="font-mono text-[10px] text-ink2">AWS CardDemo Suite</span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-[12px]">
              <thead className="border-b border-edge bg-surface2/40 text-[11px] text-ink2">
                <tr>
                  <th className="px-4 py-2.5 font-semibold">Metric</th>
                  <th className="px-4 py-2.5 font-semibold">Direct Gemini Baseline</th>
                  <th className="px-4 py-2.5 font-semibold">VERICORE Workbench</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.metric} className="border-t border-edge hover:bg-surface2/40">
                    <td className="px-4 py-3 font-medium text-ink1">{r.metric}</td>
                    <td className="tnum px-4 py-3 font-mono text-[12px] font-medium text-err">
                      {show(r, 'baseline')}
                    </td>
                    <td className="tnum px-4 py-3 font-mono text-[12px] font-semibold text-ok">
                      {show(r, 'vericore')}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>

      {/* Methodology Card */}
      <section className="card border-edge bg-surface px-4 py-3.5" aria-label="Evaluation methodology">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-[12px] font-semibold text-ink1">Evaluation Methodology</h3>
          <span className="rounded border border-edge bg-surface2 px-2 py-0.5 font-mono text-[10px] text-ink2">
            CBTRN02C (350B) · CBACT04C (COMP-3)
          </span>
        </div>
        <p className="mt-1.5 text-[12px] leading-relaxed text-ink2">
          Both workflows are evaluated against AWS CardDemo batch programs (<code className="font-mono text-[11px] text-ink1">CBTRN02C</code> and{' '}
          <code className="font-mono text-[11px] text-ink1">CBACT04C</code>) using identical fixed-width <code className="font-mono text-[11px] text-ink1">input.dat</code>{' '}
          records. GnuCOBOL compiles and runs the authoritative reference binary, while VERICORE parses <code className="font-mono text-[11px] text-ink1">DATA DIVISION</code>{' '}
          byte offsets, synthesizes <code className="font-mono text-[11px] text-ink1">decimal.Decimal</code> Python, and runs a zero-AI byte comparator with a zero-token{' '}
          edit-and-reverify loop until 100% record and field parity is achieved.
        </p>
      </section>
    </div>
  );
}
