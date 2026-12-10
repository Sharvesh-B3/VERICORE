import React, { useEffect, useRef } from 'react';

export const LH = 20;
const PAD = 10;
const mono = {
  fontFamily: '"JetBrains Mono", "Fira Code", ui-monospace, monospace',
  fontSize: 12,
  lineHeight: `${LH}px`,
};
const scrollTo = (el, line) => el && line && el.scrollTo({ top: Math.max(0, PAD + (line - 1) * LH - 80), behavior: 'smooth' });
const num = (n) => String(n).padStart(4, '0');

export function CobolPane({ source, hl, errLine }) {
  const ref = useRef(null);
  useEffect(() => {
    if (hl?.range) scrollTo(ref.current, hl.range[0]);
  }, [hl?.nonce]);
  useEffect(() => {
    if (errLine) scrollTo(ref.current, errLine);
  }, [errLine]);

  if (!source || typeof source !== 'string') {
    return (
      <div className="flex min-h-0 flex-1 items-center justify-center bg-well p-6 text-center text-[12px] text-wellT2">
        No COBOL source text returned for this payload.
      </div>
    );
  }

  const lines = source.split('\n');
  const inR = (n, r) => r && n >= r[0] && n <= r[1];

  return (
    <div ref={ref} className="well-scroll min-h-0 flex-1 overflow-auto bg-well py-2.5" style={mono} tabIndex={0} aria-label="COBOL source">
      {lines.map((l, i) => {
        const ln = i + 1;
        const isErr = errLine === ln;
        const isHi = inR(ln, hl?.range);
        return (
          <div
            key={i}
            style={{ height: LH }}
            className={`tx flex whitespace-pre ${
              isErr
                ? 'bg-err/25 shadow-[inset_3px_0_0_#D65B61]'
                : isHi
                  ? 'bg-signal/15 shadow-[inset_3px_0_0_#4285D4]'
                  : 'hover:bg-wellElev/50'
            }`}
          >
            <span className="tnum w-12 shrink-0 select-none border-r border-wellEdge/60 pr-3 text-right text-wellT2/55">
              {num(ln)}
            </span>
            <span className="pl-3 text-wellT1">{l}</span>
          </div>
        );
      })}
    </div>
  );
}

export function PythonPane({ code = '', setCode, hl, onReverify, busy, dirty, justVerified, ready = false }) {
  const ref = useRef(null);
  useEffect(() => {
    if (hl?.py) scrollTo(ref.current, hl.py[0]);
  }, [hl?.nonce]);

  const lines = (code || '').split('\n');
  const height = Math.max(lines.length, 16) * LH + PAD * 2;
  const longest = Math.max(...lines.map((l) => l.length), 48);

  return (
    <div className="flex h-full min-h-0 flex-col bg-well">
      {/* Dark Technical Header */}
      <div className="flex flex-wrap items-center gap-2 border-b border-wellEdge bg-wellHead px-3 py-2">
        <div className="flex items-center gap-2">
          <h2 className="text-[12px] font-semibold text-wellT1">Modernized Python</h2>
          <span className="rounded border border-wellEdge bg-wellElev px-1.5 py-0.5 font-mono text-[10px] text-wellT2">
            Editable · Decimal
          </span>
        </div>

        <div className="ml-auto flex items-center gap-2.5">
          {dirty && <span className="font-mono text-[10px] font-medium text-warn">● Unsaved edits</span>}
          {justVerified && !dirty && <span className="font-mono text-[10px] font-medium text-teal">✓ Re-verified</span>}
          <button
            type="button"
            onClick={onReverify}
            disabled={busy || !code || ready}
            className="tx inline-flex items-center gap-1.5 rounded-md border border-teal/50 bg-teal/15 px-2.5 py-1 text-[11px] font-semibold text-teal hover:bg-teal/25 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {busy && (
              <span className="inline-block h-3 w-3 animate-[spin_.7s_linear_infinite] rounded-full border-2 border-teal/30 border-t-teal" />
            )}
            {busy ? 'Re-verifying…' : 'Re-Verify Changes (0 Tokens)'}
          </button>
        </div>
      </div>

      {ready && (
        <div className="flex min-h-0 flex-1 items-center justify-center bg-well p-6 text-center text-[12px] text-wellT2">
          Ready — the modernized Python appears here after you run the pipeline.
        </div>
      )}

      {/* Deep Code Surface */}
      <div ref={ref} hidden={ready} className="well-scroll min-h-0 flex-1 overflow-auto bg-well">
        <div className="relative" style={{ height, minWidth: 60 + longest * 7.4 + 24 }}>
          <div
            className="tnum absolute left-0 top-0 w-12 select-none border-r border-wellEdge/60 text-right text-wellT2/55"
            style={{ ...mono, paddingTop: PAD, paddingBottom: PAD, paddingRight: 12 }}
            aria-hidden="true"
          >
            {lines.map((_, i) => (
              <div key={i} style={{ height: LH }}>
                {num(i + 1)}
              </div>
            ))}
          </div>

          {hl?.py && (
            <div
              className="pointer-events-none absolute right-0 bg-signal/15 shadow-[inset_3px_0_0_#4285D4]"
              style={{ left: 48, top: PAD + (hl.py[0] - 1) * LH, height: (hl.py[1] - hl.py[0] + 1) * LH }}
            />
          )}

          <textarea
            value={code}
            placeholder="# No Python source was returned for this run. Paste a candidate here and click Re-Verify."
            onChange={(e) => setCode(e.target.value)}
            spellCheck={false}
            wrap="off"
            aria-label="Generated Python (editable)"
            className="absolute top-0 resize-none overflow-hidden whitespace-pre bg-transparent text-wellT1 outline-none"
            style={{ ...mono, left: 48, right: 0, height, padding: `${PAD}px 12px` }}
          />
        </div>
      </div>
    </div>
  );
}
