import React, { useState } from 'react';

const STAGES = [
  ['01', 'PARSE', 'Maps 01 record PIC clauses to 1-based byte spans. Rejects mismatched .dat widths.', 'input'],
  ['02', 'SYNTHESIS', 'Translates paragraphs to Python decimal.Decimal with ROUND_HALF_UP.', 'gemini'],
  ['03', 'DUAL EXEC', 'Runs GnuCOBOL and Python against identical input.dat records.', 'python'],
  ['04', 'BYTE COMPARE', 'Compares output.dat byte for byte with deterministic field attribution.', 'verify'],
];

const GUARANTEES = [
  ['Fixed-width PIC boundaries', 'Every leaf field gets a 1-based inclusive byte span.'],
  ['Decimal rounding parity', 'Python Decimal quantization matches COBOL ROUNDED output.'],
  ['Untested branch detection', 'Paragraphs never exercised by input.dat are surfaced explicitly.'],
  ['Mandatory human sign-off', 'Artifact export stays locked until flagged blocks are approved.'],
];

const DOT = {
  pending: 'bg-ink2/35',
  running: 'bg-teal animate-pulse ring-4 ring-teal/20',
  completed: 'bg-ok',
  warning: 'bg-warn',
  failed: 'bg-err',
};

const LABEL_CLS = {
  pending: 'text-ink2',
  running: 'text-teal',
  completed: 'text-ok',
  warning: 'text-warn',
  failed: 'text-err',
};

// Stage that an error belongs to (0-based); used for the failure marker and the run animation.
export function failStageIndex(errors) {
  const st = errors?.[0]?.stage;
  if (st === 'input' || st === 'network') return 0;
  if (st === 'gemini') return 1;
  if (st === 'compile' || st === 'python' || st === 'reference') return 2;
  return 3;
}

// `activeStage` (0-3) is driven by App while a run is in flight.
export default function Pipeline({ running, activeStage = -1, failed, errors, result }) {
  const [showGuarantees, setShowGuarantees] = useState(false);
  const active = activeStage;
  const failIndex = failed ? failStageIndex(errors) : -1;
  const vStatus = result?.verification?.status;

  const getStageState = (i) => {
    if (running) return i === active ? 'running' : i < active ? 'completed' : 'pending';
    if (failed) return i < failIndex ? 'completed' : i === failIndex ? 'failed' : 'pending';
    if (result) {
      if (i === 3 && vStatus && vStatus !== 'OK') return 'warning';
      return 'completed';
    }
    return 'pending';
  };

  return (
    <section className="card overflow-hidden" aria-label="Verification pipeline">
      <div className="flex flex-wrap items-center gap-2 px-3 py-2">
        <div className="grid flex-1 grid-cols-1 gap-2 md:grid-cols-4 md:gap-0">
          {STAGES.map(([num, name, desc, _stage], i) => {
            const st = getStageState(i);
            const stLabel =
              st === 'running' ? 'Running'
              : st === 'completed' ? 'Passed'
              : st === 'warning' ? vStatus || 'Drift'
              : st === 'failed' ? 'Failed'
              : 'Pending';

            return (
              <div key={num} className="relative flex items-center" title={desc}>
                <div
                  className={`tx flex w-full items-center gap-2.5 rounded-md px-2.5 py-1.5 ${
                    st === 'running' ? 'bg-teal/10 ring-1 ring-teal/30' : 'hover:bg-surface2/60'
                  }`}
                >
                  <span className={`h-2 w-2 shrink-0 rounded-full ${DOT[st]}`} aria-hidden="true" />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5">
                      <span className="font-mono text-[10px] font-semibold text-ink2">{num}</span>
                      <span className="truncate text-[11px] font-semibold tracking-[0.04em] text-ink1">{name}</span>
                    </div>
                  </div>
                  <span className={`shrink-0 font-mono text-[10px] font-medium ${LABEL_CLS[st]}`}>{stLabel}</span>
                </div>

                {i < STAGES.length - 1 && (
                  <div className="hidden items-center px-1 text-ink2/50 md:flex" aria-hidden="true">
                    <span className={`h-px w-3 ${st === 'completed' ? 'bg-ok/50' : 'bg-edge'}`} />
                    <span className="text-[10px]">›</span>
                  </div>
                )}
              </div>
            );
          })}
        </div>

        <button
          type="button"
          onClick={() => setShowGuarantees((s) => !s)}
          aria-expanded={showGuarantees}
          className="tx ml-auto inline-flex shrink-0 items-center gap-1.5 rounded-md border border-edge bg-surface2 px-2.5 py-1 text-[11px] font-medium text-ink2 hover:text-ink1"
        >
          <span className="h-1.5 w-1.5 rounded-full bg-signal" aria-hidden="true" />
          <span>Technical Guarantees</span>
          <span className="font-mono text-[10px]">{showGuarantees ? '▴' : '▾'}</span>
        </button>
      </div>

      <div className="h-0.5 bg-edge/60" aria-hidden="true">
        <div
          className="h-full bg-teal transition-[width] duration-500 ease-out"
          style={{ width: running ? `${(Math.max(active, 0) + 1) * 25}%` : result && !failed ? '100%' : '0%' }}
        />
      </div>

      {showGuarantees && (
        <dl className="grid gap-px border-t border-edge bg-edge sm:grid-cols-2 xl:grid-cols-4">
          {GUARANTEES.map(([title, detail]) => (
            <div key={title} className="bg-surface2/60 px-3 py-2">
              <dt className="font-mono text-[11px] font-semibold text-ink1">{title}</dt>
              <dd className="mt-0.5 text-[11px] text-ink2">{detail}</dd>
            </div>
          ))}
        </dl>
      )}
    </section>
  );
}
