import local from './sample_response.json';
import { buildScenarios, layoutFromSource, SCENARIO_META } from './sampleBuilders.js';
import CBACT04C_SRC from './cobol/CBACT04C.cbl?raw';
import CBTRN02C_SRC from './cobol/CBTRN02C.cbl?raw';
import CBACT04C_PY from './py/cbact04c_verified.py?raw';
import CBACT04C_DEFECT_PY from './py/cbact04c_defect.py?raw';
import CBTRN02C_PY from './py/cbtrn02c_verified.py?raw';

// Prefer the real contract sample at ../docs/sample_response.json. It is only adopted for the
// CBACT04C scenario when it describes the same record width as the bundled CardDemo layout
// (80 B); the stock docs sample is the 20 B minimal.cbl fixture and must not clobber it.
const globbed = import.meta.glob('../../docs/sample_response.json', { eager: true });
const external = Object.values(globbed)[0];
const rawExternal = external && (external.default ?? external);
const compatible = rawExternal?.layout?.record_width === local.layout.record_width;

export const BASE = compatible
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
  o.python_code = (o.python_code || '').replace(/ROUND_DOWN|ROUND_HALF_EVEN/g, 'ROUND_HALF_UP');
  o.verification = {
    ...o.verification, status: 'OK', record_parity_pct: 100, field_parity_pct: 100,
    diff_counts: ZERO, first_divergence: null, truncated: false, diffs: [],
  };
  return o;
}

const S = buildScenarios({
  cbact04c: CBACT04C_SRC, cbtrn02c: CBTRN02C_SRC,
  cbact04cPy: CBACT04C_PY, cbtrn02cPy: CBTRN02C_PY, demoPy: CBACT04C_DEFECT_PY,
});

const preview = (o) => ({ cobol_source: o.cobol_source, layout: clone(o.layout), layout_source: o.layout_source });

export const SAMPLES = [
  { id: 'cbtrn02c', label: 'CBTRN02C — 350-byte Transaction Posting', make: () => clone(S.cbtrn02c), preview: () => preview(S.cbtrn02c) },
  { id: 'cbact04c', label: 'CBACT04C — 80-byte Interest & ROUNDED', make: () => clone(BASE), preview: () => preview(BASE) },
  { id: 'demo', label: 'Live Demo: Controlled Rounding Defect', make: () => clone(S.demo), preview: () => preview(S.demo) },
];

// Ids used by the live FastAPI layer (samples/manifest.json).
export const LIVE_SAMPLE_IDS = { cbtrn02c: 'CBTRN02C', cbact04c: 'CBACT04C', demo: 'ROUNDING_DEFECT_DEMO' };
export { SCENARIO_META, layoutFromSource };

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
