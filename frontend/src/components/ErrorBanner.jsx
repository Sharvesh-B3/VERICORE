import React from 'react';

const META = {
  INPUT_INVALID: ['Input rejected', 'HTTP 400', 'Pad each .dat record to the full 01 record width, then run again.'],
  COBOL_COMPILE_ERROR: ['COBOL compile error', 'HTTP 422', 'Fix the highlighted COBOL line.'],
  COBOL_RUNTIME_ERROR: ['COBOL reference run crashed', 'HTTP 422', 'Check the input file against the record layout.'],
  PYTHON_RUNTIME_ERROR: ['Generated Python crashed', 'HTTP 422', 'Edit the Python pane and re-verify. No Gemini tokens are spent.'],
  TIMEOUT: ['Process timed out', 'HTTP 422', 'Look for an unbounded loop, then re-verify.'],
  OUTPUT_MISSING: ['No output.dat written', 'HTTP 500', 'The process exited cleanly but wrote nothing. Check the output file name.'],
  HTTP_429_RATE_LIMITED: ['Rate limited', 'HTTP 429', 'Retries are exhausted. Wait a minute and run again.'],
};

export function RetryBanner({ retry }) {
  if (!retry) return null;
  return (
    <div
      role="status"
      className="flex items-center gap-3 rounded-lg border border-warn/50 bg-warn/10 px-3.5 py-2 text-[12px] text-ink1 shadow-card"
    >
      <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-warn" />
      <span className="rounded bg-warn/20 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-ink1">HTTP 429</span>
      <span>Rate limited. Retry {retry.attempt} of {retry.max}, waiting {retry.waitSec}s…</span>
    </div>
  );
}

export default function ErrorBanner({ errors, onDismiss }) {
  if (!errors?.length) return null;
  return (
    <div className="space-y-2" role="alert">
      {errors.map((e, i) => {
        const [title, http, hint] = META[e.kind] || [e.kind, '', ''];
        return (
          <div
            key={i}
            className="rounded-lg border border-err/40 bg-surface px-3.5 py-2.5 shadow-[inset_4px_0_0_#D65B61]"
          >
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="flex flex-wrap items-center gap-2 text-[12px] font-semibold text-err">
                  <span>{title}</span>
                  <span className="rounded bg-err/10 px-1.5 py-0.5 font-mono text-[10px] font-medium text-err">{e.kind}</span>
                  {http && <span className="font-mono text-[11px] font-normal text-ink2">{http}</span>}
                  {e.line != null && <span className="rounded bg-wellHead px-1.5 py-0.5 font-mono text-[10px] text-wellT1">line {e.line}</span>}
                </p>
                <p className="mt-1 text-[12px] text-ink1">{e.message}</p>
                {hint && <p className="mt-0.5 text-[11px] text-ink2">{hint}</p>}
              </div>
              {onDismiss && (
                <button
                  type="button"
                  onClick={onDismiss}
                  className="shrink-0 rounded border border-edge bg-surface2 px-2 py-0.5 text-[11px] font-medium text-ink2 hover:text-ink1"
                >
                  Dismiss
                </button>
              )}
            </div>
            {e.detail && (
              <pre className="well-scroll mt-2 overflow-x-auto rounded-md border border-wellEdge bg-well p-2.5 font-mono text-[11px] text-err">
                {e.detail}
              </pre>
            )}
          </div>
        );
      })}
    </div>
  );
}
