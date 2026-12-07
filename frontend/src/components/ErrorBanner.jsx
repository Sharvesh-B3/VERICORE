import React from 'react';

const META = {
  INPUT_INVALID: ['Input rejected (HTTP 400)', 'Pad each .dat record to the full 01 record width, then run again.'],
  COBOL_COMPILE_ERROR: ['COBOL compile error (HTTP 422)', 'Fix the highlighted COBOL line.'],
  COBOL_RUNTIME_ERROR: ['COBOL reference run crashed (HTTP 422)', 'Check the input file against the record layout.'],
  PYTHON_RUNTIME_ERROR: ['Generated Python crashed (HTTP 422)', 'Edit the Python pane and re-verify. No Gemini tokens are spent.'],
  TIMEOUT: ['Process timed out (HTTP 422)', 'Look for an unbounded loop, then re-verify.'],
  OUTPUT_MISSING: ['No output.dat written (HTTP 500)', 'The process exited cleanly but wrote nothing. Check the output file name.'],
  HTTP_429_RATE_LIMITED: ['Rate limited (HTTP 429)', 'Retries are exhausted. Wait a minute and run again.'],
};

export function RetryBanner({ retry }) {
  if (!retry) return null;
  return (
    <div role="status" className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-sm text-amber-200">
      Rate limited (HTTP 429). Retry {retry.attempt} of {retry.max}, waiting {retry.waitSec}s.
    </div>
  );
}

export default function ErrorBanner({ errors, onDismiss }) {
  if (!errors?.length) return null;
  return (
    <div className="space-y-2" role="alert">
      {errors.map((e, i) => {
        const [title, hint] = META[e.kind] || [e.kind, ''];
        return (
          <div key={i} className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3">
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="text-sm font-semibold text-rose-300">{title}{e.line != null && <span className="ml-2 font-mono text-rose-200">line {e.line}</span>}</p>
                <p className="mt-0.5 text-sm text-zinc-300">{e.message}</p>
                {hint && <p className="mt-0.5 text-xs text-zinc-500">{hint}</p>}
              </div>
              {onDismiss && <button onClick={onDismiss} className="text-xs text-zinc-500 hover:text-zinc-300" aria-label="Dismiss">Dismiss</button>}
            </div>
            {e.detail && <pre className="mt-2 overflow-x-auto rounded bg-zinc-950 p-2 font-mono text-xs text-rose-200">{e.detail}</pre>}
          </div>
        );
      })}
    </div>
  );
}
