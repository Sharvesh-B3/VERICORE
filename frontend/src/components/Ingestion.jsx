import React, { useRef, useState } from 'react';
import { SAMPLES } from '../samples.js';
import { USE_MOCK_DATA } from '../config.js';

const SCENARIO_PILLS = {
  cbtrn02c: { name: 'CBTRN02C', tag: '350B Posting', title: '350-byte Daily Transaction Posting (AWS CardDemo)' },
  cbact04c: { name: 'CBACT04C', tag: '80B Interest', title: '80-byte Account Interest with COBOL ROUNDED (AWS CardDemo)' },
  demo: { name: 'Rounding Defect Demo', tag: '1¢ Drift · 80B', title: '1-cent ROUND_HALF_UP drift injection & repair loop' },
};

const SIM = [
  ['', 'Sim: None', 'Run the full pipeline normally.'],
  ['INPUT_INVALID', 'Sim: INPUT_INVALID', 'HTTP 400. The .dat width differs from the parsed 01 record width.'],
  ['COBOL_COMPILE_ERROR', 'Sim: COBOL_COMPILE_ERROR', 'HTTP 422. cobc fails; the failing source line is highlighted.'],
  ['PYTHON_RUNTIME_ERROR', 'Sim: PYTHON_RUNTIME_ERROR', 'HTTP 422. The generated script crashes with a traceback.'],
  ['TIMEOUT', 'Sim: TIMEOUT', 'HTTP 422. A process exceeds the time budget.'],
  ['HTTP_429_RATE_LIMITED', 'Sim: HTTP_429', 'Gemini rate limit; shows the bounded retry banner.'],
];

const formatBytes = (n) => (n < 1024 ? `${n} B` : `${(n / 1024).toFixed(1)} KB`);

function FilePill({ label, ext, file, onFile }) {
  const ref = useRef(null);
  const [over, setOver] = useState(false);

  const take = (f) => {
    if (!f) return;
    onFile(f);
  };

  return (
    <div
      onDragOver={(e) => { e.preventDefault(); setOver(true); }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); take(e.dataTransfer.files[0]); }}
      className={`tx inline-flex h-9 items-center gap-2 rounded-md border px-2.5 text-[12px] ${
        over
          ? 'border-signal bg-signal/10 text-ink1'
          : file
            ? 'border-teal/50 bg-teal/10 text-ink1'
            : 'border-dashed border-edge bg-surface2/70 text-ink2 hover:border-ink2/50 hover:text-ink1'
      }`}
    >
      <input
        ref={ref}
        type="file"
        accept={ext}
        className="sr-only"
        onChange={(e) => take(e.target.files[0])}
        aria-label={label}
      />
      {file ? (
        <>
          <span className="h-1.5 w-1.5 rounded-full bg-teal" aria-hidden="true" />
          <button
            type="button"
            onClick={() => ref.current.click()}
            title={`${file.name} (${formatBytes(file.size)}) — click to replace`}
            className="max-w-[140px] truncate font-mono text-[11px] font-medium text-ink1 hover:underline"
          >
            {file.name}
          </button>
          <span className="tnum font-mono text-[10px] text-ink2">{formatBytes(file.size)}</span>
          <button
            type="button"
            onClick={() => { onFile(null); ref.current.value = ''; }}
            aria-label={`Remove ${label}`}
            title={`Remove ${file.name}`}
            className="grid h-4 w-4 place-items-center rounded text-[12px] leading-none text-ink2 hover:bg-err/15 hover:text-err"
          >
            ×
          </button>
        </>
      ) : (
        <button
          type="button"
          onClick={() => ref.current.click()}
          className="inline-flex items-center gap-1.5 text-[11px] font-medium text-ink2 hover:text-ink1"
          title={`Drop or upload ${label} (${ext})`}
        >
          <span className="font-mono text-[11px] text-signal">+</span>
          <span>{label}</span>
        </button>
      )}
    </div>
  );
}

function Spinner() {
  return (
    <span
      className="inline-block h-3.5 w-3.5 animate-[spin_.7s_linear_infinite] rounded-full border-2 border-wellHead/30 border-t-wellHead"
      aria-hidden="true"
    />
  );
}

export default function Ingestion({ onRun, busy, runState, scenario = 'cbact04c', onScenario, onCbl }) {
  const [cbl, setCbl] = useState(null);
  const [dat, setDat] = useState(null);
  const sampleId = scenario;
  const pickCbl = (f) => {
    setCbl(f);
    onCbl?.(f);
  };
  const [simulate, setSimulate] = useState('');
  const sim = SIM.find((s) => s[0] === simulate) || SIM[0];

  const btnCls = {
    idle: 'bg-teal text-wellHead hover:brightness-105',
    running: 'bg-teal/70 text-wellHead cursor-wait',
    success: 'bg-teal text-wellHead hover:brightness-105',
    error: 'bg-err text-white hover:brightness-105',
  }[runState] || 'bg-teal text-wellHead';

  return (
    <section
      className="card flex flex-wrap items-center justify-between gap-2.5 px-3 py-2"
      aria-label="Engineering control bar"
    >
      {/* 1. Scenario Segmented Selector */}
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="mr-1 text-[10px] font-semibold uppercase tracking-[0.08em] text-ink2">Scenario</span>
        <div className="inline-flex flex-wrap items-center gap-1 rounded-md border border-edge bg-surface2 p-0.5">
          {SAMPLES.map((s) => {
            const meta = SCENARIO_PILLS[s.id] || { name: s.label, tag: '', title: s.label };
            const active = sampleId === s.id && !cbl;
            return (
              <button
                key={s.id}
                type="button"
                disabled={busy}
                title={meta.title}
                aria-pressed={active}
                onClick={() => {
                  setCbl(null);
                  setDat(null);
                  onScenario?.(s.id);
                }}
                className={`tx inline-flex items-center gap-1.5 rounded px-2.5 py-1 text-[11px] font-medium ${
                  active
                    ? 'border border-signal/60 bg-surface text-ink1 shadow-sm ring-1 ring-teal/30'
                    : 'border border-transparent text-ink2 hover:bg-surface/60 hover:text-ink1'
                }`}
              >
                <span className={active ? 'font-semibold text-ink1' : ''}>{meta.name}</span>
                {meta.tag && (
                  <span
                    className={`rounded px-1 py-0.2 font-mono text-[10px] ${
                      active ? 'bg-signal/10 text-signal' : 'bg-edge/60 text-ink2'
                    }`}
                  >
                    {meta.tag}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      </div>

      {/* 2. Source Upload Pills + 3. Failure Simulation + 4. Primary CTA */}
      <div className="flex flex-wrap items-center gap-2">
        <FilePill label=".cbl Source" ext=".cbl,.cob,.cobol" file={cbl} onFile={pickCbl} />
        <FilePill label=".dat Input Records" ext=".dat" file={dat} onFile={setDat} />

        <div className="h-5 w-px bg-edge hidden sm:block" aria-hidden="true" />

        {USE_MOCK_DATA ? (
          <div className="inline-flex items-center gap-1.5">
            <select
              value={simulate}
              onChange={(e) => setSimulate(e.target.value)}
              aria-label="Simulate failure"
              title={sim[2]}
              className={`h-9 rounded-md border px-2.5 font-mono text-[11px] outline-none ${
                simulate
                  ? 'border-warn/60 bg-warn/10 text-ink1'
                  : 'border-edge bg-surface2/70 text-ink2 hover:text-ink1'
              }`}
            >
              {SIM.map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </select>
            {simulate && (
              <span
                className="hidden max-w-[220px] truncate rounded border border-warn/40 bg-warn/10 px-2 py-1 text-[10px] font-medium text-ink1 2xl:inline-block"
                title={sim[2]}
              >
                {sim[2]}
              </span>
            )}
          </div>
        ) : (
          <span className="rounded-md border border-edge bg-surface2 px-2 py-1 text-[11px] text-ink2">
            Live API
          </span>
        )}

        <button
          type="button"
          disabled={busy}
          onClick={() => onRun({ cbl, dat, sampleId: cbl ? null : sampleId, simulate })}
          className={`tx inline-flex h-9 items-center justify-center gap-2 rounded-md px-3.5 text-[12px] font-semibold shadow-sm disabled:cursor-wait ${btnCls}`}
        >
          {runState === 'running' && <Spinner />}
          {runState === 'running'
            ? 'Running…'
            : runState === 'error'
              ? 'Failed · Run Again'
              : runState === 'success'
                ? 'Run Modernization & Parity Check'
                : 'Run Modernization & Parity Check'}
        </button>
      </div>
    </section>
  );
}
