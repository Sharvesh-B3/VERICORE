import React from 'react';

const rng = (r) => (r ? `${r[0]}–${r[1]}` : '—');
const riskTone = (r) => (!r || r === 'NONE' ? 'text-zinc-400 border-zinc-700' : 'text-amber-300 border-amber-500/40 bg-amber-500/10');
const stTone = { APPROVED: 'text-emerald-300', REJECTED: 'text-rose-300', PENDING: 'text-zinc-400' };

export const isFlagged = (b) => !!b.risk_flag && b.risk_flag !== 'NONE';

export function UntestedBranches({ items }) {
  if (!items?.length) return null;
  return (
    <section className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-4" role="alert" aria-label="Untested branches">
      <h2 className="text-sm font-semibold text-amber-300">{items.length} untested COBOL {items.length === 1 ? 'branch' : 'branches'}</h2>
      <ul className="mt-2 space-y-1 text-sm text-amber-100">
        {items.map((u, i) => (
          <li key={i}><span className="font-mono">{u.cobol_paragraph}</span>
            {u.cobol_lines && <span className="font-mono text-amber-300/70"> (lines {rng(u.cobol_lines)})</span>}
            {u.reason && <span className="text-amber-200/80">: {u.reason}</span>}</li>
        ))}
      </ul>
    </section>
  );
}

export default function Traceability({ blocks, reviews, activeId, onSelect, onReview }) {
  if (!blocks?.length) return null;
  return (
    <section aria-label="Traceability map">
      <h2 className="mb-2 text-sm font-semibold text-zinc-100">Traceability</h2>
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
        {blocks.map((b) => {
          const st = reviews[b.block_id] || b.review_status || 'PENDING';
          return (
            <div key={b.block_id} role="button" tabIndex={0} onClick={() => onSelect(b)} onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && onSelect(b)}
              className={`cursor-pointer rounded-lg border bg-zinc-900/60 p-3 text-left hover:border-zinc-600 ${activeId === b.block_id ? 'border-amber-400/70' : 'border-zinc-800'}`}>
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-sm text-zinc-100">{b.cobol_paragraph}</span>
                <span className="font-mono text-[11px] text-zinc-500">{b.block_id}</span>
              </div>
              <p className="mt-1 font-mono text-[11px] text-zinc-500">COBOL {rng(b.cobol_lines)} → Python {rng(b.python_lines)}</p>
              <p className="mt-2 text-xs text-zinc-300">{b.business_rule}</p>
              <div className="mt-2 flex items-center gap-2">
                <span className={`rounded border px-1.5 py-0.5 font-mono text-[11px] ${riskTone(b.risk_flag)}`}>{b.risk_flag || 'NONE'}</span>
                <span className={`text-xs ${stTone[st]}`}>{st}</span>
              </div>
              <div className="mt-3 flex gap-2">
                <button onClick={(e) => { e.stopPropagation(); onReview(b.block_id, 'APPROVED'); }} aria-pressed={st === 'APPROVED'}
                  className={`flex-1 rounded border px-2 py-1 text-xs ${st === 'APPROVED' ? 'border-emerald-500 bg-emerald-500/20 text-emerald-200' : 'border-zinc-700 text-zinc-300 hover:border-emerald-500/60'}`}>Approve</button>
                <button onClick={(e) => { e.stopPropagation(); onReview(b.block_id, 'REJECTED'); }} aria-pressed={st === 'REJECTED'}
                  className={`flex-1 rounded border px-2 py-1 text-xs ${st === 'REJECTED' ? 'border-rose-500 bg-rose-500/20 text-rose-200' : 'border-zinc-700 text-zinc-300 hover:border-rose-500/60'}`}>Reject</button>
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
