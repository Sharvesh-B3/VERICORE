import React, { useState } from 'react';
import { SAMPLES } from '../samples.js';
import { USE_MOCK_DATA } from '../config.js';

const SIM = ['', 'INPUT_INVALID', 'COBOL_COMPILE_ERROR', 'PYTHON_RUNTIME_ERROR', 'TIMEOUT', 'HTTP_429_RATE_LIMITED'];

export default function Ingestion({ onRun, busy }) {
  const [cbl, setCbl] = useState(null);
  const [dat, setDat] = useState(null);
  const [sampleId, setSampleId] = useState('cbact04c');
  const [simulate, setSimulate] = useState('');
  const file = 'block w-full text-xs text-zinc-400 file:mr-3 file:rounded file:border file:border-zinc-700 file:bg-zinc-800 file:px-3 file:py-1.5 file:text-zinc-200 hover:file:bg-zinc-700';
  return (
    <section className="rounded-lg border border-zinc-800 bg-zinc-900/60 p-4" aria-label="Ingestion">
      <div className="flex flex-wrap items-end gap-4">
        <label className="min-w-[200px] flex-1 text-xs text-zinc-500">COBOL source (.cbl)
          <input type="file" accept=".cbl,.cob,.cobol" className={file} onChange={(e) => setCbl(e.target.files[0] || null)} /></label>
        <label className="min-w-[200px] flex-1 text-xs text-zinc-500">Input records (.dat)
          <input type="file" accept=".dat" className={file} onChange={(e) => setDat(e.target.files[0] || null)} /></label>
        {USE_MOCK_DATA && (
          <label className="text-xs text-zinc-500">Simulate failure
            <select value={simulate} onChange={(e) => setSimulate(e.target.value)} className="mt-1 block rounded border border-zinc-700 bg-zinc-800 px-2 py-1.5 text-xs text-zinc-200">
              {SIM.map((s) => <option key={s} value={s}>{s || 'none'}</option>)}
            </select></label>
        )}
        <button disabled={busy} onClick={() => onRun({ cbl, dat, sampleId: cbl ? null : sampleId, simulate })}
          className="rounded bg-emerald-500 px-4 py-2 text-sm font-semibold text-zinc-950 hover:bg-emerald-400 disabled:cursor-wait disabled:opacity-50">
          {busy ? 'Running…' : 'Run Modernization & Parity Check'}
        </button>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <span className="text-xs text-zinc-500">Samples</span>
        {SAMPLES.map((s) => (
          <button key={s.id} disabled={busy} onClick={() => { setSampleId(s.id); setCbl(null); onRun({ sampleId: s.id, simulate }); }}
            className={`rounded border px-3 py-1 text-xs ${sampleId === s.id && !cbl ? 'border-emerald-500/60 text-emerald-300' : 'border-zinc-700 text-zinc-300 hover:border-zinc-500'}`}>
            {s.label}
          </button>
        ))}
      </div>
    </section>
  );
}
