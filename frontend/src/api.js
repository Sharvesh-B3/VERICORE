import { USE_MOCK_DATA, API_BASE } from './config.js';
import { SAMPLES, BASE, toOk, FALLBACK_BENCHMARK, LIVE_SAMPLE_IDS } from './samples.js';

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const clone = (o) => JSON.parse(JSON.stringify(o));

export class ApiError extends Error {
  constructor(errors, http) { super(errors?.[0]?.message || 'Request failed'); this.errors = errors; this.http = http; }
}

const MOCK_ERRORS = {
  INPUT_INVALID: [{ kind: 'INPUT_INVALID', stage: 'input', message: '.dat record width 348 does not match parsed 01 record width 350', detail: 'Every line in the .dat must be right-padded to the full record width.', line: null }, 400],
  COBOL_COMPILE_ERROR: [{ kind: 'COBOL_COMPILE_ERROR', stage: 'compile', message: 'cobc failed with exit code 1', detail: "CBACT04C.cbl:26: error: 'ACCT-BALL' is not defined", line: 26 }, 422],
  PYTHON_RUNTIME_ERROR: [{ kind: 'PYTHON_RUNTIME_ERROR', stage: 'python', message: 'generated script crashed', detail: "Traceback (most recent call last):\n  File \"main.py\", line 16\nKeyError: 'bal'", line: null }, 422],
  TIMEOUT: [{ kind: 'TIMEOUT', stage: 'python', message: 'process exceeded the 10 s time budget', detail: '', line: null }, 422],
  HTTP_429_RATE_LIMITED: [{ kind: 'HTTP_429_RATE_LIMITED', stage: 'gemini', message: 'Gemini rate limit hit after 3 retries', detail: '', line: null }, 429],
};

async function readErrors(res) {
  const body = await res.json().catch(() => ({}));
  const d = body.detail;
  const errs = body.errors || d?.errors || (Array.isArray(d) ? d : null)
    || [{ kind: d?.kind || body.kind || `HTTP_${res.status}`, stage: d?.stage, message: d?.message || (typeof d === 'string' ? d : res.statusText), detail: d?.detail || '', line: d?.line ?? null }];
  return new ApiError(errs, res.status);
}

// Bounded retry on 429; onRetry({attempt, max, waitSec}) drives the retry banner.
async function call(path, opts, onRetry) {
  const max = 3;
  for (let attempt = 0; attempt <= max; attempt++) {
    let res;
    try {
      res = await fetch(`${API_BASE}${path}`, opts);
    } catch (e) {
      throw new ApiError([{ kind: 'NETWORK_ERROR', stage: 'network', message: `Cannot reach the VERICORE API at ${API_BASE}`, detail: String(e?.message || e), line: null }], 0);
    }
    if (res.status === 429 && attempt < max) {
      const waitSec = Number(res.headers.get('retry-after')) || 2 ** (attempt + 1);
      onRetry?.({ attempt: attempt + 1, max, waitSec });
      await sleep(waitSec * 1000);
      continue;
    }
    if (!res.ok) throw await readErrors(res);
    return res.json().catch(() => {
      throw new ApiError([{ kind: 'BAD_RESPONSE', stage: 'network', message: 'The API returned a non-JSON response', detail: '', line: null }], res.status);
    });
  }
  throw new ApiError([{ kind: 'HTTP_429_RATE_LIMITED', message: 'Rate limited after retries' }], 429);
}

export async function modernize({ cbl, dat, sampleId, simulate, onRetry }) {
  if (USE_MOCK_DATA) {
    if (simulate === 'HTTP_429_RATE_LIMITED') {
      for (let i = 1; i <= 3; i++) { onRetry?.({ attempt: i, max: 3, waitSec: 1 }); await sleep(900); }
    } else await sleep(800);
    if (simulate && MOCK_ERRORS[simulate]) { const [e, http] = MOCK_ERRORS[simulate]; throw new ApiError([e], http); }
    const sample = SAMPLES.find((s) => s.id === sampleId) || SAMPLES[1];
    const out = sample.make();
    if (cbl) { out.cobol_source = await cbl.text(); out.layout.source_file = cbl.name; }
    return out;
  }
  const fd = new FormData();
  if (cbl) fd.append('cobol_file', cbl);
  if (dat) fd.append('dat_file', dat);
  if (sampleId && !cbl) fd.append('sample_id', LIVE_SAMPLE_IDS[sampleId] || sampleId);
  return call('/api/modernize', { method: 'POST', body: fd }, onRetry);
}

export async function reverify(current, pythonCode, onRetry) {
  if (USE_MOCK_DATA) {
    await sleep(500);
    const fixed = /rounding\s*=\s*ROUND_HALF_UP\b/.test(pythonCode) && !/rounding\s*=\s*ROUND_(DOWN|HALF_EVEN|UP|FLOOR|CEILING)\b/.test(pythonCode);
    const base = fixed ? toOk({ ...clone(current), python_code: pythonCode }) : clone(current);
    base.python_code = pythonCode;
    base.job_id = current.job_id;
    return base;
  }
  return call(`/api/jobs/${current.job_id}/reverify`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ python_code: pythonCode }),
  }, onRetry);
}

export async function review(jobId, blockId, status) {
  if (USE_MOCK_DATA) { await sleep(120); return { block_id: blockId, review_status: status }; }
  try {
    return await call(`/api/jobs/${jobId}/review`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ block_id: blockId, review_status: status }),
    });
  } catch (e) {
    // Optional endpoint: keep the approval client-side if the backend has not implemented it.
    if ([404, 405, 501].includes(e?.http)) return { block_id: blockId, review_status: status, local: true };
    throw e;
  }
}

export async function benchmark() {
  if (USE_MOCK_DATA) return FALLBACK_BENCHMARK;
  try {
    const data = await call('/api/benchmark', {});
    const rows = Array.isArray(data) ? data : data?.rows;
    // results.json missing/unreadable: the API answers 200 with no rows, which
    // must read as fallback rather than an empty "live" table.
    if (!Array.isArray(rows) || rows.length === 0 || data?.available === false) {
      return { ...FALLBACK_BENCHMARK, source: 'fallback' };
    }
    return data;
  } catch {
    return { ...FALLBACK_BENCHMARK, source: 'fallback' };
  }
}

// Raw verifier receipts served by the backend; only these two names exist.
export function artifactUrl(jobId, filename) {
  return `${API_BASE}/api/jobs/${encodeURIComponent(jobId)}/artifacts/${filename}`;
}

// Live payloads from pipeline.py carry only {status, layout, verification, reference, candidate, errors}
// (+ ids). Every optional key the UI reads is defaulted here so missing keys render empty states.
const arr = (x) => (Array.isArray(x) ? x : []);
export function normalizeResult(r) {
  if (!r || typeof r !== 'object') return r;
  const o = { ...r };
  o.errors = arr(r.errors);
  o.telemetry = r.telemetry && typeof r.telemetry === 'object' ? r.telemetry : null;
  o.python_code = typeof r.python_code === 'string' ? r.python_code : '';
  o.cobol_source = typeof r.cobol_source === 'string' ? r.cobol_source : '';
  o.untested_branches = arr(r.untested_branches);
  o.traceability_map = arr(r.traceability_map).map((b, i) => ({
    cobol_lines: null, python_lines: null, fields: [], risk_flag: 'NONE', review_status: 'PENDING',
    cobol_paragraph: `BLOCK-${i + 1}`, business_rule: '', ...b, block_id: b?.block_id ?? `B${i + 1}`,
  }));
  if (r.layout && typeof r.layout === 'object') {
    o.layout = { ...r.layout, fields: arr(r.layout.fields), warnings: arr(r.layout.warnings) };
  }
  if (r.verification && typeof r.verification === 'object') {
    const v = r.verification;
    o.verification = {
      ...v,
      diffs: arr(v.diffs),
      diff_counts: { value_mismatch: 0, missing: 0, extra: 0, length_shift: 0, ...(v.diff_counts || {}) },
      first_divergence: v.first_divergence ?? null,
      truncated: !!v.truncated,
    };
  }
  return o;
}

export { BASE };
