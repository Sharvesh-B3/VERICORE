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
  if (!v) return null;

  const flagged = (result.traceability_map || []).filter(isFlagged);
  const pending = flagged.filter((b) => (reviews[b.block_id] || b.review_status) !== 'APPROVED');
  const mismatches = Object.values(v.diff_counts || {}).reduce((a, b) => a + b, 0);
  const parityOk = v.status === 'OK' || ack;
  const unlocked = parityOk && pending.length === 0;

  const reasons = [];
  if (!parityOk) reasons.push(`Status is ${v.status}: fix Python or acknowledge remaining mismatches`);
  if (pending.length) {
    reasons.push(
      `${pending.length} flagged ${pending.length === 1 ? 'block needs' : 'blocks need'} approval (${pending
        .map((b) => b.cobol_paragraph)
        .join(', ')})`
    );
  }

  const exportAll = () => {
    const base = result.job_id || 'vericore';
    download(`${base}_verified.py`, code, 'text/x-python');
    download(
      `${base}_diff.json`,
      JSON.stringify(
        {
          job_id: base,
          status: v.status,
          record_parity_pct: v.record_parity_pct,
          field_parity_pct: v.field_parity_pct,
          diff_counts: v.diff_counts,
          diffs: v.diffs,
          reviews,
          acknowledged_mismatches: !!ack && v.status !== 'OK',
        },
        null,
        2
      ),
      'application/json'
    );
    const cols = [
      'record_index',
      'kind',
      'byte_start',
      'byte_end',
      'field_path',
      'expected_raw',
      'actual_raw',
      'expected_value',
      'actual_value',
    ];
    download(
      `${base}_diff.csv`,
      [cols.join(','), ...v.diffs.map((d) => cols.map((c) => csvCell(d[c])).join(','))].join('\n'),
      'text/csv'
    );
  };

  return (
    <footer
      className="fixed inset-x-0 bottom-0 z-20 border-t border-edge bg-surface shadow-dock"
      aria-label="Human sign-off"
    >
      <div className="mx-auto flex max-w-[1920px] flex-wrap items-center gap-x-5 gap-y-2 px-4 py-2.5">
        <div className="flex items-center gap-2.5">
          <span className="text-[11px] font-semibold uppercase tracking-[0.08em] text-ink2">Human Sign-Off</span>
          <span
            className={`tnum rounded-full border px-2 py-0.5 font-mono text-[11px] font-semibold ${
              pending.length ? 'border-warn/40 bg-warn/10 text-warn' : 'border-ok/40 bg-ok/10 text-ok'
            }`}
          >
            {flagged.length - pending.length}/{flagged.length} flagged approved
          </span>
        </div>

        {v.status !== 'OK' && (
          <label className="flex cursor-pointer items-center gap-2 rounded-md border border-edge bg-surface2/70 px-2.5 py-1 text-[12px] text-ink1">
            <input
              type="checkbox"
              checked={!!ack}
              onChange={(e) => setAck(e.target.checked)}
              className="accent-[#D99B35]"
            />
            <span>
              Acknowledge {mismatches} remaining {mismatches === 1 ? 'mismatch' : 'mismatches'}
            </span>
          </label>
        )}

        {!unlocked && (
          <span className="min-w-0 flex-1 truncate text-[11px] font-medium text-warn" title={reasons.join('. ')}>
            {reasons.join(' · ')}
          </span>
        )}

        <span
          className="ml-auto"
          title={unlocked ? 'Download verified Python and parity receipts' : `Locked. ${reasons.join('. ')}`}
        >
          <button
            type="button"
            disabled={!unlocked}
            onClick={exportAll}
            aria-disabled={!unlocked}
            className="tx inline-flex items-center gap-2 rounded-md bg-teal px-4 py-2 text-[12px] font-semibold text-wellHead shadow-sm hover:brightness-105 disabled:cursor-not-allowed disabled:border disabled:border-edge disabled:bg-surface2 disabled:text-ink2 disabled:shadow-none"
          >
            {!unlocked && <span aria-hidden="true">🔒</span>}
            <span>Export Verified Python &amp; Parity Receipts</span>
            <span className="font-mono text-[11px] font-normal opacity-80">(.py, diff.json, diff.csv)</span>
          </button>
        </span>
      </div>
    </footer>
  );
}
