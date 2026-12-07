import React from 'react';
import { isFlagged } from './Traceability.jsx';

function download(name, text, type) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = Object.assign(document.createElement('a'), { href: url, download: name });
  a.click();
  URL.revokeObjectURL(url);
}
const csvCell = (x) => `"${String(x ?? '').replace(/"/g, '""')}"`;

export default function SignOff({ result, code, reviews, ack, setAck }) {
  const v = result.verification;
  const flagged = (result.traceability_map || []).filter(isFlagged);
  const pending = flagged.filter((b) => (reviews[b.block_id] || b.review_status) !== 'APPROVED');
  const parityOk = v.status === 'OK' || ack;
  const unlocked = parityOk && pending.length === 0;
  const reasons = [];
  if (!parityOk) reasons.push(`Verification status is ${v.status}. Fix the Python or acknowledge the mismatches.`);
  if (pending.length) reasons.push(`${pending.length} flagged ${pending.length === 1 ? 'block needs' : 'blocks need'} approval: ${pending.map((b) => b.cobol_paragraph).join(', ')}.`);

  const exportAll = () => {
    const base = result.job_id;
    download(`${base}_verified.py`, code, 'text/x-python');
    download(`${base}_diff.json`, JSON.stringify({ job_id: base, status: v.status, record_parity_pct: v.record_parity_pct, field_parity_pct: v.field_parity_pct, diff_counts: v.diff_counts, diffs: v.diffs, reviews, acknowledged_mismatches: !!ack && v.status !== 'OK' }, null, 2), 'application/json');
    const cols = ['record_index', 'kind', 'byte_start', 'byte_end', 'field_path', 'expected_raw', 'actual_raw', 'expected_value', 'actual_value'];
    download(`${base}_diff.csv`, [cols.join(','), ...v.diffs.map((d) => cols.map((c) => csvCell(d[c])).join(','))].join('\n'), 'text/csv');
  };

  return (
    <section className="rounded-lg border border-zinc-800 bg-zinc-900/60 p-4" aria-label="Human sign-off">
      <h2 className="text-sm font-semibold text-zinc-100">Human sign-off</h2>
      {v.status !== 'OK' && (
        <label className="mt-2 flex items-center gap-2 text-sm text-zinc-300">
          <input type="checkbox" checked={!!ack} onChange={(e) => setAck(e.target.checked)} className="accent-amber-400" />
          Acknowledge remaining mismatches ({Object.values(v.diff_counts).reduce((a, b) => a + b, 0)})
        </label>
      )}
      <div className="mt-3 flex flex-wrap items-center gap-4">
        <span title={unlocked ? 'Download verified Python and parity receipts' : reasons.join(' ')}>
          <button disabled={!unlocked} onClick={exportAll} aria-disabled={!unlocked}
            className="rounded bg-emerald-500 px-4 py-2 text-sm font-semibold text-zinc-950 hover:bg-emerald-400 disabled:cursor-not-allowed disabled:bg-zinc-800 disabled:text-zinc-500">
            {unlocked ? '' : 'Locked: '}Export Verified Python & Parity Receipts
          </button>
        </span>
        {unlocked && <span className="text-xs text-zinc-500">Downloads .py, diff.json, diff.csv</span>}
      </div>
      {!unlocked && <ul className="mt-2 list-disc pl-5 text-xs text-amber-300">{reasons.map((r) => <li key={r}>{r}</li>)}</ul>}
      {v.artifacts && (
        <dl className="mt-3 grid gap-x-4 gap-y-1 font-mono text-[11px] text-zinc-600 sm:grid-cols-2">
          {Object.entries(v.artifacts).map(([k, p]) => <div key={k} className="truncate"><dt className="inline text-zinc-500">{k}: </dt><dd className="inline">{p}</dd></div>)}
        </dl>
      )}
    </section>
  );
}
