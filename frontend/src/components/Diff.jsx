import React from 'react';
import { Pill } from './Header.jsx';

const statusTone = { OK: 'emerald', BYTE_DRIFT: 'amber', LENGTH_SHIFT: 'amber' };
const pct = (v) => `${Number(v).toFixed(2).replace(/\.?0+$/, '')}%`;

export function ParityStrip({ v, onJump }) {
  if (!v) return null;
  const fd = v.first_divergence;
  const c = v.diff_counts || {};
  return (
    <section className="rounded-lg border border-zinc-800 bg-zinc-900/60 p-4" aria-label="Parity summary">
      <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
        <Pill label="Status" value={v.status} t={statusTone[v.status] || 'rose'} />
        <div><p className="text-xs text-zinc-500">Record parity</p><p className={`font-mono text-xl ${v.record_parity_pct >= 100 ? 'text-emerald-300' : 'text-amber-300'}`}>{pct(v.record_parity_pct)}</p></div>
        <div><p className="text-xs text-zinc-500">Field parity</p><p className={`font-mono text-xl ${v.field_parity_pct >= 100 ? 'text-emerald-300' : 'text-amber-300'}`}>{pct(v.field_parity_pct)}</p></div>
        <div><p className="text-xs text-zinc-500">Records expected / actual</p><p className="font-mono text-xl text-zinc-200">{v.records_expected} / {v.records_actual}</p></div>
        <div className="flex flex-wrap gap-2">
          {['value_mismatch', 'missing', 'extra', 'length_shift'].map((k) => <Pill key={k} label={k} value={c[k] ?? 0} t={c[k] ? 'rose' : 'zinc'} />)}
        </div>
        {fd && (
          <button onClick={onJump} className="ml-auto rounded border border-rose-500/50 bg-rose-500/10 px-3 py-1.5 text-sm text-rose-200 hover:bg-rose-500/20">
            Jump to First Divergence <span className="font-mono text-xs">Record #{fd.record_index}, Byte {fd.byte_start} — {fd.field_name}</span>
          </button>
        )}
      </div>
    </section>
  );
}

const KIND = { VALUE_MISMATCH: 'text-rose-300', MISSING_RECORD: 'text-amber-300', EXTRA_RECORD: 'text-amber-300', LENGTH_SHIFT: 'text-amber-300' };

export function DiffTable({ v, onSelect, activeKey }) {
  if (!v) return null;
  const total = Object.values(v.diff_counts || {}).reduce((a, b) => a + b, 0);
  return (
    <section aria-label="Byte-offset diffs">
      <h2 className="mb-2 text-sm font-semibold text-zinc-100">Byte-offset diffs <span className="font-normal text-zinc-500">deterministic, no AI</span></h2>
      {v.truncated && (
        <div role="status" className="mb-2 rounded border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-sm text-amber-200">
          Showing first {v.diffs.length.toLocaleString()} diffs of total mismatches ({total.toLocaleString()})
        </div>
      )}
      {v.diffs.length === 0 ? (
        <p className="rounded border border-emerald-500/30 bg-emerald-500/5 px-3 py-6 text-center text-sm text-emerald-300">No diffs. COBOL and Python outputs match byte for byte.</p>
      ) : (
        <div className="overflow-x-auto rounded border border-zinc-800">
          <table className="w-full text-left text-xs">
            <thead className="bg-zinc-900 text-zinc-500">
              <tr>{['Record #', 'Kind', 'Bytes', 'Field', 'COBOL Expected', 'Python Actual'].map((h) => <th key={h} className="px-3 py-2 font-medium">{h}</th>)}</tr>
            </thead>
            <tbody className="font-mono">
              {v.diffs.map((d, i) => {
                const key = `${d.record_index}:${d.field_path}`;
                return (
                  <tr key={i} tabIndex={0} onClick={() => onSelect(d)} onKeyDown={(e) => e.key === 'Enter' && onSelect(d)}
                    className={`cursor-pointer border-t border-zinc-800 hover:bg-zinc-800/60 ${activeKey === key ? 'bg-rose-500/10' : ''}`}>
                    <td className="px-3 py-2 text-zinc-200">#{d.record_index}</td>
                    <td className={`px-3 py-2 ${KIND[d.kind] || 'text-rose-300'}`}>{d.kind}</td>
                    <td className="px-3 py-2 text-emerald-300">{d.byte_start}–{d.byte_end}</td>
                    <td className="px-3 py-2 text-zinc-300">{d.field_path}</td>
                    <td className="px-3 py-2"><span className="text-emerald-300">{d.expected_value}</span><br /><span className="text-zinc-500">{d.expected_raw}</span></td>
                    <td className="px-3 py-2"><span className="text-rose-300">{d.actual_value}</span><br /><span className="text-zinc-500">{d.actual_raw}</span></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
