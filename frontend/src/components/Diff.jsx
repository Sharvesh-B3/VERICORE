import React from 'react';

const STATUS_STYLE = {
  OK: 'border-ok/40 bg-ok/10 text-ok',
  BYTE_DRIFT: 'border-warn/50 bg-warn/10 text-warn',
  LENGTH_SHIFT: 'border-err/50 bg-err/10 text-err',
};

const pct = (v) => (v == null || Number.isNaN(Number(v)) ? '—' : `${Number(v).toFixed(2).replace(/\.?0+$/, '')}%`);
const pctCls = (v) => (v == null ? 'text-ink2' : v >= 100 ? 'text-ok' : v >= 95 ? 'text-warn' : 'text-err');

function KpiStat({ label, children }) {
  return (
    <div className="leading-tight">
      <div className="text-[10px] font-medium uppercase tracking-[0.06em] text-ink2">{label}</div>
      <div className="tnum mt-0.5 font-sans text-[16px] font-bold text-ink1">{children}</div>
    </div>
  );
}

export function StatusBar({ result, onJump, failed = false, running = false }) {
  const v = result?.verification;
  if (!v) {
    const label = running ? 'RUNNING' : failed ? 'FAILED' : 'READY';
    const tone = failed ? 'border-err/50 bg-err/10 text-err' : running ? 'border-teal/40 bg-teal/10 text-teal' : 'border-edge bg-surface2 text-ink2';
    return (
      <section className="card flex flex-wrap items-center gap-x-6 gap-y-2.5 px-4 py-2.5" aria-label="Execution summary (pending)">
        <span className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 font-mono text-[11px] font-semibold ${tone}`}>
          <span className={`h-1.5 w-1.5 rounded-full ${failed ? 'bg-err' : running ? 'animate-pulse bg-teal' : 'bg-ink2/50'}`} />
          {label}
        </span>
        <div className="h-6 w-px bg-edge hidden sm:block" aria-hidden="true" />
        <KpiStat label="Record Parity"><span className="text-ink2">—</span></KpiStat>
        <KpiStat label="Field Parity"><span className="text-ink2">—</span></KpiStat>
        <KpiStat label="Records Exp / Act"><span className="text-ink2">— / —</span></KpiStat>
        <div className="flex flex-wrap items-center gap-1.5">
          {['value_mismatch', 'missing', 'extra', 'length_shift'].map((k) => (
            <span key={k} className="tnum rounded border border-edge bg-surface2 px-2 py-0.5 font-mono text-[10px] font-medium text-ink2">{k}: —</span>
          ))}
        </div>
      </section>
    );
  }
  const fd = v.first_divergence;
  const c = v.diff_counts || {};

  return (
    <section
      className="card flex flex-wrap items-center gap-x-6 gap-y-2.5 px-4 py-2.5"
      aria-label="Execution summary and divergence"
    >
      <div className="flex items-center gap-2.5">
        <span
          className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 font-mono text-[11px] font-semibold ${
            STATUS_STYLE[v.status] || 'border-err/50 bg-err/10 text-err'
          }`}
        >
          <span
            className={`h-1.5 w-1.5 rounded-full ${
              v.status === 'OK' ? 'bg-ok' : v.status === 'BYTE_DRIFT' ? 'bg-warn' : 'bg-err'
            }`}
          />
          {v.status}
        </span>
      </div>

      <div className="h-6 w-px bg-edge hidden sm:block" aria-hidden="true" />

      <KpiStat label="Record Parity">
        <span className={pctCls(v.record_parity_pct)}>{pct(v.record_parity_pct)}</span>
      </KpiStat>

      <KpiStat label="Field Parity">
        <span className={pctCls(v.field_parity_pct)}>{pct(v.field_parity_pct)}</span>
      </KpiStat>

      <KpiStat label="Records Exp / Act">
        <span>
          {v.records_expected} /{' '}
          <span className={v.records_expected === v.records_actual ? 'text-ink1' : 'text-warn'}>
            {v.records_actual}
          </span>
        </span>
      </KpiStat>

      <div className="flex flex-wrap items-center gap-1.5">
        {['value_mismatch', 'missing', 'extra', 'length_shift'].map((k) => {
          const count = c[k] ?? 0;
          return (
            <span
              key={k}
              className={`tnum rounded border px-2 py-0.5 font-mono text-[10px] font-medium ${
                count > 0
                  ? 'border-err/40 bg-err/10 text-err'
                  : 'border-edge bg-surface2 text-ink2'
              }`}
            >
              {k}: {count}
            </span>
          );
        })}
      </div>

      {fd && (
        <button
          type="button"
          onClick={onJump}
          className="tx ml-auto inline-flex items-center gap-2 rounded-md border border-err/50 bg-err/10 px-3 py-1.5 text-[12px] font-semibold text-err hover:bg-err/15"
        >
          <span>Jump to First Divergence</span>
          <span className="tnum rounded bg-surface px-1.5 py-0.5 font-mono text-[10px] font-medium text-ink1">
            Rec #{fd.record_index} · B{fd.byte_start} · {fd.field_name}
          </span>
        </button>
      )}
    </section>
  );
}

// Character-level raw comparison inside a dark monospace well pill. side: 'expected' | 'actual'
function RawBytes({ a = '', b = '', side }) {
  const s = side === 'expected' ? a : b;
  const o = side === 'expected' ? b : a;
  const hi = side === 'expected' ? 'bg-teal/30 text-teal font-semibold rounded-sm' : 'bg-err/30 text-err font-semibold rounded-sm';
  return (
    <span className="mt-1 inline-block rounded border border-wellEdge bg-well px-2 py-0.5 font-mono text-[11px]">
      {[...s].map((ch, i) => (
        <span key={i} className={ch !== o[i] ? hi : 'text-wellT2'}>
          {ch}
        </span>
      ))}
    </span>
  );
}

const KIND_STYLE = {
  VALUE_MISMATCH: 'border-err/40 bg-err/10 text-err',
  MISSING_RECORD: 'border-warn/40 bg-warn/10 text-warn',
  EXTRA_RECORD: 'border-warn/40 bg-warn/10 text-warn',
  LENGTH_SHIFT: 'border-warn/40 bg-warn/10 text-warn',
};

export function DiffTable({ v, onSelect, activeKey, failed = false, running = false }) {
  if (!v) {
    return (
      <section className="card overflow-hidden" aria-label="Byte-offset diffs (pending)">
        <div className="flex items-center gap-3 border-b border-edge bg-surface2/70 px-4 py-2">
          <h2 className="text-[12px] font-semibold text-ink1">Field-Level Byte Diff Inspector</h2>
          <span className="rounded bg-surface px-2 py-0.5 text-[10px] font-medium text-ink2 ring-1 ring-edge">Deterministic · Zero AI</span>
          <span className="tnum ml-auto font-mono text-[11px] text-ink2">— rows</span>
        </div>
        <div className="px-4 py-6 text-center text-[12px] font-medium text-ink2">
          {failed
            ? 'Run failed — no byte comparison available. Fix the error above and run again.'
            : running
              ? 'Running — executing GnuCOBOL vs. Python…'
              : 'Ready — click Run Modernization & Parity Check to execute GnuCOBOL vs. Python'}
        </div>
      </section>
    );
  }
  const diffs = v.diffs || [];
  const total = Object.values(v.diff_counts || {}).reduce((a, b) => a + b, 0);

  return (
    <section className="card overflow-hidden" aria-label="Byte-offset diffs">
      <div className="flex items-center gap-3 border-b border-edge bg-surface2/70 px-4 py-2">
        <h2 className="text-[12px] font-semibold text-ink1">Field-Level Byte Diff Inspector</h2>
        <span className="rounded bg-surface px-2 py-0.5 text-[10px] font-medium text-ink2 ring-1 ring-edge">
          Deterministic · Zero AI
        </span>
        <span className="tnum ml-auto font-mono text-[11px] text-ink2">{diffs.length} rows</span>
      </div>

      {v.truncated && (
        <div role="status" className="border-b border-warn/40 bg-warn/10 px-4 py-2 text-[12px] text-ink1">
          Showing first {diffs.length.toLocaleString()} diffs of total mismatches ({total.toLocaleString()}).
        </div>
      )}

      {diffs.length === 0 ? (
        <div className="flex items-center justify-center gap-2 px-4 py-6 text-[12px] font-medium text-ok">
          <span className="h-2 w-2 rounded-full bg-ok" />
          <span>No diffs. COBOL and Python outputs match byte for byte.</span>
        </div>
      ) : (
        <div className="max-h-[280px] overflow-auto">
          <table className="w-full text-left text-[12px]">
            <thead className="sticky top-0 z-10 border-b border-edge bg-surface2 text-[11px] text-ink2">
              <tr>
                {['Record #', 'Kind', 'Bytes', 'Field Path', 'COBOL Expected', 'Python Actual'].map((h) => (
                  <th key={h} className="px-4 py-2 font-semibold">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {diffs.map((d, i) => {
                const key = `${d.record_index}:${d.field_path}`;
                const active = activeKey === key;
                return (
                  <tr
                    key={i}
                    tabIndex={0}
                    onClick={() => onSelect(d)}
                    onKeyDown={(e) => e.key === 'Enter' && onSelect(d)}
                    className={`tx cursor-pointer border-t border-edge hover:bg-surface2/60 ${
                      active ? 'bg-err/5 shadow-[inset_3px_0_0_#D65B61]' : ''
                    }`}
                  >
                    <td className="tnum px-4 py-2.5 align-top font-mono text-[12px] font-semibold text-ink1">
                      #{d.record_index}
                    </td>
                    <td className="px-4 py-2.5 align-top">
                      <span
                        className={`inline-block rounded border px-1.5 py-0.5 font-mono text-[10px] font-medium ${
                          KIND_STYLE[d.kind] || 'border-err/40 bg-err/10 text-err'
                        }`}
                      >
                        {d.kind}
                      </span>
                    </td>
                    <td className="tnum px-4 py-2.5 align-top font-mono text-[11px] font-medium text-signal">
                      {d.byte_start}–{d.byte_end}
                    </td>
                    <td className="px-4 py-2.5 align-top font-mono text-[11px] font-medium text-ink1">
                      {d.field_path}
                    </td>
                    <td className="px-4 py-2.5 align-top">
                      <div className="tnum font-mono text-[12px] font-semibold text-ok">{d.expected_value}</div>
                      <RawBytes a={d.expected_raw} b={d.actual_raw} side="expected" />
                    </td>
                    <td className="px-4 py-2.5 align-top">
                      <div className="tnum font-mono text-[12px] font-semibold text-err">{d.actual_value}</div>
                      <RawBytes a={d.expected_raw} b={d.actual_raw} side="actual" />
                    </td>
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
