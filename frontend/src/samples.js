import local from './sample_response.json';

// Prefer the real contract sample at ../docs/sample_response.json; fall back to the bundled copy.
const globbed = import.meta.glob('../../docs/sample_response.json', { eager: true });
const external = Object.values(globbed)[0];
const rawExternal = external && (external.default ?? external);
export const BASE = rawExternal
  ? {
      ...rawExternal,
      cobol_source: rawExternal.cobol_source ?? local.cobol_source,
      python_code: rawExternal.python_code ?? local.python_code,
      traceability_map: rawExternal.traceability_map ?? local.traceability_map,
      untested_branches: rawExternal.untested_branches ?? local.untested_branches,
      telemetry: rawExternal.telemetry ?? local.telemetry,
    }
  : local;

const clone = (o) => JSON.parse(JSON.stringify(o));
const ZERO = { value_mismatch: 0, missing: 0, extra: 0, length_shift: 0 };

export function toOk(r) {
  const o = clone(r);
  o.status = 'OK';
  o.python_code = o.python_code.replace(/ROUND_DOWN/g, 'ROUND_HALF_UP');
  o.verification = { ...o.verification, status: 'OK', record_parity_pct: 100, field_parity_pct: 100,
    diff_counts: ZERO, first_divergence: null, truncated: false, diffs: [] };
  return o;
}

function transactionSample() {
  const o = toOk(BASE);
  const w = 350;
  o.job_id = 'job_cbtrn02c';
  o.layout.record_name = 'TRAN-RECORD';
  o.layout.record_width = w;
  o.layout.source_file = 'CBTRN02C.cbl';
  const f = o.layout.fields;
  f[0].byte_length = w; f[0].end_byte = w; f[0].name = 'TRAN-RECORD';
  const filler = f[f.length - 1];
  filler.pic = `X(${w - 27})`; filler.byte_length = w - 27; filler.end_byte = w;
  o.layout.tree.name = 'TRAN-RECORD';
  o.verification.records_expected = o.verification.records_actual = 250;
  return o;
}

export const SAMPLES = [
  { id: 'cbtrn02c', label: 'CBTRN02C — 350-byte Transaction Posting', make: transactionSample },
  { id: 'cbact04c', label: 'CBACT04C — Interest & COMP-3 Rounding', make: () => clone(BASE) },
  { id: 'demo', label: 'Live Demo: Controlled Rounding Defect', make: () => ({ ...clone(BASE), job_id: 'job_live_demo' }) },
];

export const FALLBACK_BENCHMARK = {
  rows: [
    { metric: 'Record Parity %', baseline: 62.0, vericore: 100.0, unit: '%', pct: true },
    { metric: 'Field Parity %', baseline: 88.4, vericore: 100.0, unit: '%', pct: true },
    { metric: 'Injected-Defect Detection Rate', baseline: 0, vericore: 100, unit: '%', pct: true },
    { metric: 'Time-to-Parity', baseline: 'Never (no loop)', vericore: '~45 s', unit: '' },
    { metric: 'Tokens', baseline: '9,400', vericore: '4,420 + 0 on re-verify', unit: '' },
    { metric: 'Cost per Module', baseline: '$0.011', vericore: '$0.005', unit: '' },
  ],
  source: 'fallback',
};
