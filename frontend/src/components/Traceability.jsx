import React from 'react';

const rng = (r) => (r ? `${r[0]}–${r[1]}` : '—');
export const isFlagged = (b) => !!b.risk_flag && b.risk_flag !== 'NONE';

const STATUS_BADGE = {
  APPROVED: 'border-ok/40 bg-ok/10 text-ok',
  REJECTED: 'border-err/40 bg-err/10 text-err',
  PENDING: 'border-edge bg-surface2 text-ink2',
};

export function TraceDrawer({ blocks = [], reviews = {}, activeId, onSelect, onReview, ready = false }) {
  const flagged = blocks.filter(isFlagged);
  const done = flagged.filter((b) => (reviews[b.block_id] || b.review_status) === 'APPROVED').length;

  return (
    <div className="flex h-full min-h-0 flex-col bg-surface">
      <div className="flex items-center justify-between border-b border-edge bg-surface2/70 px-3 py-2">
        <div>
          <h2 className="text-[12px] font-semibold text-ink1">Traceability & Human Review</h2>
        </div>
        <span
          className={`tnum rounded-full border px-2 py-0.5 font-mono text-[10px] font-semibold ${
            flagged.length > 0 && done === flagged.length
              ? 'border-ok/40 bg-ok/10 text-ok'
              : flagged.length > 0
                ? 'border-warn/40 bg-warn/10 text-warn'
                : 'border-edge bg-surface text-ink2'
          }`}
        >
          {done}/{flagged.length} flagged approved
        </span>
      </div>

      <div className="min-h-0 flex-1 space-y-2 overflow-auto bg-canvas/50 p-2.5">
        {blocks.length === 0 && (
          <div className="rounded-md border border-edge bg-surface p-3 text-[12px] text-ink2">
            {ready
              ? 'Ready — traceability blocks and human-review controls appear after the pipeline runs.'
              : 'No traceability blocks returned for this run.'}
          </div>
        )}

        {blocks.map((b) => {
          const st = reviews[b.block_id] || b.review_status || 'PENDING';
          const on = activeId === b.block_id;
          const flaggedBlock = isFlagged(b);

          return (
            <div
              key={b.block_id}
              role="button"
              tabIndex={0}
              onClick={() => onSelect(b)}
              onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && onSelect(b)}
              className={`tx cursor-pointer rounded-md border p-3 ${
                on
                  ? 'border-signal bg-surface shadow-[inset_3px_0_0_#4285D4,0_1px_3px_rgba(24,37,45,0.08)]'
                  : 'border-edge bg-surface hover:border-signal/50 hover:bg-surface2/40'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="truncate font-mono text-[12px] font-semibold text-ink1">{b.cobol_paragraph}</span>
                <span className="rounded bg-surface2 px-1.5 py-0.5 font-mono text-[10px] font-medium text-ink2">
                  {b.block_id}
                </span>
              </div>

              <p className="tnum mt-1 inline-flex items-center rounded bg-signal/10 px-1.5 py-0.5 font-mono text-[10px] font-medium text-signal">
                COBOL L{rng(b.cobol_lines)} → Python L{rng(b.python_lines)}
              </p>

              <p className="mt-1.5 text-[11px] leading-relaxed text-ink2">{b.business_rule}</p>

              <div className="mt-2.5 flex flex-wrap items-center gap-1.5 border-t border-edge/70 pt-2">
                <span
                  className={`rounded border px-1.5 py-0.5 font-mono text-[10px] font-medium ${
                    flaggedBlock
                      ? 'border-warn/50 bg-warn/10 text-warn'
                      : 'border-edge bg-surface2 text-ink2'
                  }`}
                >
                  {b.risk_flag || 'NONE'}
                </span>
                <span className={`rounded border px-1.5 py-0.5 font-mono text-[10px] font-medium ${STATUS_BADGE[st]}`}>
                  {st}
                </span>

                <span className="ml-auto flex gap-1">
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      onReview(b.block_id, 'APPROVED');
                    }}
                    aria-pressed={st === 'APPROVED'}
                    className={`tx rounded border px-2 py-0.5 text-[11px] font-medium ${
                      st === 'APPROVED'
                        ? 'border-ok bg-ok text-white'
                        : 'border-edge bg-surface text-ink2 hover:border-ok/60 hover:text-ok'
                    }`}
                  >
                    Approve
                  </button>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      onReview(b.block_id, 'REJECTED');
                    }}
                    aria-pressed={st === 'REJECTED'}
                    className={`tx rounded border px-2 py-0.5 text-[11px] font-medium ${
                      st === 'REJECTED'
                        ? 'border-err bg-err text-white'
                        : 'border-edge bg-surface text-ink2 hover:border-err/60 hover:text-err'
                    }`}
                  >
                    Reject
                  </button>
                </span>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

// Dark terminal-style log strip for untested_branches, layout.warnings, and errors[]
export function WarningsStrip({ untested, warnings, errors }) {
  const rows = [
    ...(untested || []).map((u) => [
      'UNTESTED',
      'BR',
      `${u.cobol_paragraph}${u.cobol_lines ? ` (L${rng(u.cobol_lines)})` : ''}${u.reason ? `: ${u.reason}` : ''}`,
    ]),
    ...(warnings || []).map((w) => ['LAYOUT', 'LY', w]),
    ...(errors || []).map((e) => ['ERROR', 'ER', `${e.kind}: ${e.message}`]),
  ];

  if (!rows.length) return null;

  return (
    <section
      className="overflow-hidden rounded-lg border border-wellEdge bg-wellHead font-mono text-[11px] shadow-card"
      role="alert"
      aria-label="Execution and branch logs"
    >
      <div className="flex items-center justify-between border-b border-wellEdge bg-wellHead px-3 py-1.5">
        <span className="text-[10px] font-semibold uppercase tracking-[0.08em] text-wellT2">
          Execution &amp; Branch Warnings Log
        </span>
        <span className="tnum text-[10px] text-warn">{rows.length} entries</span>
      </div>
      <div className="space-y-1 bg-well px-3 py-2">
        {rows.map(([kind, code, msg], i) => {
          const isErr = kind === 'ERROR';
          return (
            <div key={i} className="flex items-baseline gap-3 leading-relaxed">
              <span className={`w-16 shrink-0 font-semibold ${isErr ? 'text-err' : 'text-warn'}`}>
                {isErr ? 'ERR' : `WARN ${code}`}
              </span>
              <span className="w-20 shrink-0 text-wellT2">{kind}</span>
              <span className="text-wellT1">{msg}</span>
            </div>
          );
        })}
      </div>
    </section>
  );
}
