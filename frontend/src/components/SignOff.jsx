import React from 'react';
import { isFlagged } from './Traceability.jsx';
import { USE_MOCK_DATA } from '../config.js';
import { artifactUrl } from '../api.js';

function download(name, text, type) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = Object.assign(document.createElement('a'), { href: url, download: name });
  a.click();
  URL.revokeObjectURL(url);
}

// Live mode downloads the full receipts the verifier wrote, not the truncated
// copy in the JSON payload. If the sandbox is gone (404), fall back to the
// client-side receipt so the button still works on stage.
async function downloadArtifact(jobId, filename, fallback) {
  try {
    const res = await fetch(artifactUrl(jobId, filename));
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = Object.assign(document.createElement('a'), {
      href: url,
      download: `${jobId}_${filename}`,
    });
    a.click();
    URL.revokeObjectURL(url);
  } catch {
    fallback();
  }
}

const csvCell = (x) => `"${String(x ?? '').replace(/"/g, '""')}"`;

export default function SignOff({ result, code, reviews = {} }) {
  const v = result?.verification || null;

  const flagged = (result?.traceability_map || []).filter(isFlagged);
  const pending = flagged.filter((b) => (reviews[b.block_id] || b.review_status) !== 'APPROVED');
  const diffs = v?.diffs || [];
  const mismatches = Object.values(v?.diff_counts || {}).reduce((a, b) => a + b, 0);
  // Strict gate: 100% parity (status OK, zero diffs) AND every flagged block approved. No bypass.
  const parityOk = !!v && v.status === 'OK' && mismatches === 0 && diffs.length === 0;
  const unlocked = parityOk && pending.length === 0;

  const parts = [];
  if (!v) parts.push('run the parity check');
  else if (!parityOk) {
    parts.push(
      mismatches > 0
        ? `resolve ${mismatches} byte ${mismatches === 1 ? 'mismatch' : 'mismatches'}`
        : `reach 100% parity (status ${v.status})`
    );
  }
  if (pending.length) parts.push(`approve ${pending.length} flagged ${pending.length === 1 ? 'block' : 'blocks'}`);
  const label = parts.length ? `Blocked: ${parts.join(' & ').replace(/^./, (c) => c.toUpperCase())}` : '';
  const detail = pending.length ? `${label}. Pending: ${pending.map((b) => b.cobol_paragraph).join(', ')}` : label;

  const exportAll = async () => {
    if (!unlocked || !v) return;
    const base = result.job_id || 'vericore';
    const receiptJson = () =>
      download(
        `${base}_diff.json`,
        JSON.stringify(
          {
            job_id: base,
            status: v.status,
            record_parity_pct: v.record_parity_pct,
            field_parity_pct: v.field_parity_pct,
            diff_counts: v.diff_counts,
            diffs,
            reviews,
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
    const receiptCsv = () =>
      download(
        `${base}_diff.csv`,
        [cols.join(','), ...diffs.map((d) => cols.map((c) => csvCell(d[c])).join(','))].join('\n'),
        'text/csv'
      );

    download(`${base}_verified.py`, code, 'text/x-python');
    if (!USE_MOCK_DATA && result.job_id) {
      await Promise.all([
        downloadArtifact(result.job_id, 'diff.json', receiptJson),
        downloadArtifact(result.job_id, 'diff.csv', receiptCsv),
      ]);
    } else {
      receiptJson();
      receiptCsv();
    }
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

        {!unlocked && (
          <span
            className="inline-flex min-w-0 max-w-full basis-[260px] flex-wrap items-center gap-1.5 rounded-md border border-warn/40 bg-warn/10 px-2.5 py-1 text-[11px] font-medium leading-snug text-warn"
            title={detail}
            role="status"
          >
            <span aria-hidden="true">🔒</span>
            <span className="min-w-0 break-words">{label}</span>
          </span>
        )}

        <span
          className="ml-auto shrink-0"
          title={unlocked ? 'Download verified Python and parity receipts' : `Locked. ${detail}`}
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
