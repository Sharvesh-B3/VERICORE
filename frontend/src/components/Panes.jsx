import React, { useEffect, useRef } from 'react';

export const LH = 20;
const PAD = 8;
const mono = { fontFamily: '"JetBrains Mono", ui-monospace, monospace', fontSize: 12, lineHeight: `${LH}px` };
const scrollTo = (el, line) => el && line && el.scrollTo({ top: Math.max(0, PAD + (line - 1) * LH - 80), behavior: 'smooth' });
const num = (n) => String(n).padStart(4, '0');

export function CobolPane({ source, hl, errLine }) {
  const ref = useRef(null);
  useEffect(() => { if (hl?.range) scrollTo(ref.current, hl.range[0]); }, [hl?.nonce]);
  useEffect(() => { if (errLine) scrollTo(ref.current, errLine); }, [errLine]);
  const lines = (source || '').split('\n');
  const inR = (n, r) => r && n >= r[0] && n <= r[1];
  return (
    <div ref={ref} className="h-[420px] overflow-auto rounded border border-zinc-800 bg-zinc-950 py-2" style={mono} tabIndex={0} aria-label="COBOL source">
      {lines.map((l, i) => (
        <div key={i} style={{ height: LH }} className={`flex whitespace-pre ${errLine === i + 1 ? 'bg-rose-500/25' : inR(i + 1, hl?.range) ? 'bg-amber-400/20' : ''}`}>
          <span className="w-12 shrink-0 select-none pr-3 text-right text-zinc-600">{num(i + 1)}</span>
          <span className="text-zinc-300">{l}</span>
        </div>
      ))}
    </div>
  );
}

export function PythonPane({ code, setCode, hl, onReverify, busy, dirty }) {
  const ref = useRef(null);
  useEffect(() => { if (hl?.py) scrollTo(ref.current, hl.py[0]); }, [hl?.nonce]);
  const lines = code.split('\n');
  const height = lines.length * LH + PAD * 2;
  const longest = Math.max(...lines.map((l) => l.length), 40);
  return (
    <div>
      <div className="mb-2 flex items-center gap-3">
        <button onClick={onReverify} disabled={busy}
          className="rounded border border-emerald-500/50 bg-emerald-500/10 px-3 py-1.5 text-sm font-medium text-emerald-300 hover:bg-emerald-500/20 disabled:opacity-50">
          {busy ? 'Re-verifying…' : 'Re-Run & Re-Verify (0 Gemini Tokens)'}
        </button>
        {dirty && <span className="text-xs text-amber-300">Edited, not yet verified</span>}
      </div>
      <div ref={ref} className="h-[420px] overflow-auto rounded border border-zinc-800 bg-zinc-950">
        <div className="relative" style={{ height, minWidth: 56 + longest * 7.3 + 24 }}>
          <div className="absolute left-0 top-0 w-12 select-none text-right text-zinc-600" style={{ ...mono, paddingTop: PAD, paddingRight: 12 }} aria-hidden>
            {lines.map((_, i) => <div key={i} style={{ height: LH }}>{num(i + 1)}</div>)}
          </div>
          {hl?.py && <div className="pointer-events-none absolute right-0 bg-amber-400/20" style={{ left: 48, top: PAD + (hl.py[0] - 1) * LH, height: (hl.py[1] - hl.py[0] + 1) * LH }} />}
          <textarea value={code} onChange={(e) => setCode(e.target.value)} spellCheck={false} wrap="off" aria-label="Generated Python (editable)"
            className="absolute top-0 resize-none overflow-hidden whitespace-pre bg-transparent text-zinc-200 outline-none"
            style={{ ...mono, left: 48, right: 0, height, padding: `${PAD}px 8px` }} />
        </div>
      </div>
    </div>
  );
}
