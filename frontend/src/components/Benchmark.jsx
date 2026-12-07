import React, { useEffect, useState } from 'react';
import { benchmark } from '../api.js';

export default function Benchmark() {
  const [data, setData] = useState(null);
  useEffect(() => { benchmark().then(setData); }, []);
  if (!data) return <p className="text-sm text-zinc-500">Loading benchmark…</p>;
  const rows = Array.isArray(data) ? data : data.rows;
  const bars = rows.filter((r) => r.pct);
  return (
    <div className="space-y-6">
      {data.source === 'fallback' && (
        <p className="rounded border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-sm text-amber-200">Showing built-in fallback numbers until evaluate.py results are served by /api/benchmark.</p>
      )}
      <div className="overflow-x-auto rounded border border-zinc-800">
        <table className="w-full text-left text-sm">
          <thead className="bg-zinc-900 text-xs text-zinc-500"><tr><th className="px-4 py-2 font-medium">Metric</th><th className="px-4 py-2 font-medium">Direct Gemini Baseline (single-shot)</th><th className="px-4 py-2 font-medium">VERICORE Workbench</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.metric} className="border-t border-zinc-800">
                <td className="px-4 py-2 text-zinc-300">{r.metric}</td>
                <td className="px-4 py-2 font-mono text-rose-300">{r.pct ? `${r.baseline}%` : r.baseline}</td>
                <td className="px-4 py-2 font-mono text-emerald-300">{r.pct ? `${r.vericore}%` : r.vericore}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <figure className="rounded border border-zinc-800 bg-zinc-900/60 p-4">
        <figcaption className="mb-3 flex gap-4 text-xs text-zinc-400">
          <span><i className="mr-1 inline-block h-2 w-2 bg-rose-400" />Direct Gemini Baseline</span>
          <span><i className="mr-1 inline-block h-2 w-2 bg-emerald-400" />VERICORE Workbench</span>
        </figcaption>
        <div className="grid gap-6 sm:grid-cols-3">
          {bars.map((r) => (
            <div key={r.metric}>
              <div className="flex h-40 items-end gap-3 border-b border-zinc-700 px-4" role="img" aria-label={`${r.metric}: baseline ${r.baseline}%, VERICORE ${r.vericore}%`}>
                {[['baseline', 'bg-rose-400'], ['vericore', 'bg-emerald-400']].map(([k, c]) => (
                  <div key={k} className="flex flex-1 flex-col items-center justify-end">
                    <span className="mb-1 font-mono text-xs text-zinc-300">{r[k]}%</span>
                    <div className={`w-full ${c}`} style={{ height: `${Math.max(r[k], 1) * 1.2}px` }} />
                  </div>
                ))}
              </div>
              <p className="mt-2 text-center text-xs text-zinc-400">{r.metric}</p>
            </div>
          ))}
        </div>
      </figure>
    </div>
  );
}
