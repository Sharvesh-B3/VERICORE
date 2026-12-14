// Pure helpers (no Vite-only imports) that build contract-shaped scenario payloads
// from the real repo sources in samples/. Layouts are PARSED from the COBOL FD so
// layout.record_width always equals the width declared in the bundled source.

const clone = (o) => JSON.parse(JSON.stringify(o));
const ZERO = { value_mismatch: 0, missing: 0, extra: 0, length_shift: 0 };

// ---- PIC / FD parsing -------------------------------------------------------
function picInfo(pic, usage) {
  let digits = 0;
  let decimals = 0;
  let chars = 0;
  let afterV = false;
  const re = /([9XASV])(?:\((\d+)\))?/g;
  let m;
  while ((m = re.exec(pic.toUpperCase()))) {
    const n = m[2] ? Number(m[2]) : 1;
    if (m[1] === 'V') afterV = true;
    else if (m[1] === 'S') continue;
    else if (m[1] === '9') {
      digits += n;
      if (afterV) decimals += n;
    } else chars += n; // X / A
  }
  const packed = usage === 'COMP-3';
  const byteLength = packed ? Math.floor(digits / 2) + 1 : digits + chars;
  return { byteLength, decimals, sign: /^S/i.test(pic), isNumeric: digits > 0 };
}

export function layoutFromSource(source, recordName, sourceFile) {
  const lines = source.split(/\r?\n/);
  const start = lines.findIndex((l) => new RegExp(`^\\s*01\\s+${recordName}\\b`).test(l));
  if (start < 0) throw new Error(`01 ${recordName} not found in ${sourceFile}`);

  const leaves = [];
  for (let i = start + 1; i < lines.length; i++) {
    const l = lines[i];
    if (/^\s*(01|FD|WORKING-STORAGE|PROCEDURE)\b/.test(l)) break;
    const m = /^\s*(\d\d)\s+([A-Z0-9-]+)\s+PIC\s+(\S+?)(?:\s+(COMP-3))?\s*\.\s*$/.exec(l);
    if (m) leaves.push({ level: Number(m[1]), name: m[2], pic: m[3], usage: m[4] || 'DISPLAY' });
  }

  let pos = 1;
  const flat = leaves.map((f) => {
    const info = picInfo(f.pic, f.usage);
    const node = {
      level: f.level,
      name: f.name,
      path: `${recordName}.${f.name}`,
      pic: f.pic,
      usage: f.usage,
      start_byte: pos,
      byte_length: info.byteLength,
      end_byte: pos + info.byteLength - 1,
      decimal_places: info.decimals,
      sign: info.sign,
      is_group: false,
      flags: [],
    };
    pos += info.byteLength;
    return node;
  });
  const width = pos - 1;
  const root = {
    level: 1, name: recordName, path: recordName, pic: null, usage: 'DISPLAY',
    start_byte: 1, byte_length: width, end_byte: width, decimal_places: 0, sign: false,
    is_group: true, flags: [],
  };
  return {
    record_name: recordName,
    record_width: width,
    source_file: sourceFile,
    warnings: [],
    fields: [root, ...flat],
    tree: { ...root, children: flat.map((f) => ({ ...f, children: [] })) },
  };
}

// ---- line-range helpers -----------------------------------------------------
export function lineRange(text, startNeedle, endNeedle = startNeedle) {
  const lines = text.split(/\r?\n/);
  const s = lines.findIndex((l) => l.includes(startNeedle));
  if (s < 0) return null;
  let e = -1;
  for (let i = s; i < lines.length; i++) {
    if (lines[i].includes(endNeedle)) { e = i; break; }
  }
  return [s + 1, (e < 0 ? s : e) + 1];
}

const block = (id, para, rule, risk, cobol, py, fields = []) => ({
  block_id: id,
  cobol_paragraph: para,
  cobol_lines: cobol,
  python_lines: py,
  business_rule: rule,
  risk_flag: risk,
  review_status: 'PENDING',
  fields,
});

// ---- verification -----------------------------------------------------------
export const okVerification = (records, id) => ({
  status: 'OK',
  record_parity_pct: 100,
  field_parity_pct: 100,
  records_expected: records,
  records_actual: records,
  diff_counts: { ...ZERO },
  first_divergence: null,
  truncated: false,
  diffs: [],
  artifacts: artifacts(id),
});

const artifacts = (id) => ({
  cobol_output: `/tmp/vericore_${id}/cobol/output.dat`,
  python_output: `/tmp/vericore_${id}/python/output.dat`,
  diff_json: `/tmp/vericore_${id}/artifacts/diff.json`,
  diff_csv: `/tmp/vericore_${id}/artifacts/diff.csv`,
});

const stage = (name, id) => ({
  stage: name, ok: true, status: 'OK', exit_code: 0, stdout: '', stderr: '',
  output_path: `/tmp/vericore_${id}/${name === 'reference' ? 'cobol' : 'python'}/output.dat`,
  error_line: null,
});

function assemble({ id, jobId, source, python, layout, verification, trace, untested, telemetry }) {
  return {
    job_id: jobId,
    status: verification.status,
    cobol_source: source,
    python_code: python,
    layout: clone(layout),
    input_layout: clone(layout),
    layout_source: 'input_fallback', // output FD is a single PIC X(n) blob (CardDemo style)
    verification,
    reference: stage('reference', id),
    candidate: stage('candidate', id),
    errors: [],
    telemetry,
    traceability_map: trace,
    untested_branches: untested,
  };
}

// ---- scenario factories -----------------------------------------------------
export function buildScenarios(a) {
  const cbactLayout = layoutFromSource(a.cbact04c, 'ACCT-IN-RECORD', 'CBACT04C.cbl');
  const cbtrnLayout = layoutFromSource(a.cbtrn02c, 'DALYTRAN-RECORD', 'CBTRN02C.cbl');

  const cbactTrace = (py) => [
    block('B1', '0000-MAIN-PARA', 'Open files and loop over 80-byte account records until end of file.', 'NONE',
      lineRange(a.cbact04c, '0000-MAIN-PARA.', 'STOP RUN.'), lineRange(py, 'def compute_interest', 'as fin')),
    block('B2', '1000-READ-ACCT', 'Read one fixed-width account record; set the EOF flag at end of file.', 'NONE',
      lineRange(a.cbact04c, '1000-READ-ACCT.', 'END-READ.'), lineRange(py, 'for line in fin:', 'filler = line')),
    block('B3', '2000-COMPUTE-INTEREST · ROUNDED',
      'Interest = balance x rate x cycle days / 36000, ROUNDED half-up; zero balance or rate yields ZERO status.', 'ROUNDING',
      lineRange(a.cbact04c, 'IF ACCT-CURR-BAL = 0', 'END-IF'), lineRange(py, 'if curr_bal == 0', 'status = "INTP"'),
      ['ACCT-CALC-INT', 'ACCT-NEW-BAL']),
    block('B4', '2000-COMPUTE-INTEREST · WRITE',
      'Overlay interest and new balance into the 80-byte image and write it (bytes 32-51).', 'FIXED_WIDTH_MOVE',
      lineRange(a.cbact04c, 'MOVE WS-COMPUTED-INT TO ACCT-CALC-INT', 'WRITE ACCT-OUT-RECORD.'),
      lineRange(py, 'int_str =', 'fout.write'), ['ACCT-CALC-INT', 'ACCT-NEW-BAL']),
  ];

  const tel = (latency, tin, tout) => ({ model: 'gemini-3.8-flash', latency_ms: latency, tokens_in: tin, tokens_out: tout });

  const cbact = assemble({
    id: 'cbact04c', jobId: 'job_cbact04c', source: a.cbact04c, python: a.cbact04cPy, layout: cbactLayout,
    verification: okVerification(3, 'cbact04c'), trace: cbactTrace(a.cbact04cPy), untested: [],
    telemetry: tel(3870, 2410, 960),
  });

  const trnPy = a.cbtrn02cPy;
  const cbtrn = assemble({
    id: 'cbtrn02c', jobId: 'job_cbtrn02c', source: a.cbtrn02c, python: trnPy, layout: cbtrnLayout,
    verification: okVerification(3, 'cbtrn02c'),
    trace: [
      block('B1', '0000-MAIN-PARA', 'Open files and loop over 350-byte transaction records until end of file.', 'NONE',
        lineRange(a.cbtrn02c, '0000-MAIN-PARA.', 'STOP RUN.'), lineRange(trnPy, 'def main', 'for line in fin:')),
      block('B2', '1000-READ-NEXT', 'Read one fixed-width transaction record.', 'NONE',
        lineRange(a.cbtrn02c, '1000-READ-NEXT.', 'END-READ.'), lineRange(trnPy, 'rec = line.rstrip', 'rec = rec.ljust')),
      block('B3', '2000-VALIDATE-AND-POST · REJECT',
        'Blank card number rejects with RJ01; zero amount rejects with RJ02 (status at bytes 331-334).', 'REJECT_ROUTING',
        lineRange(a.cbtrn02c, 'MOVE DALYTRAN-RECORD TO OUTTRAN-RECORD', 'MOVE "RJ02"'),
        lineRange(trnPy, 'amt = Decimal', 'status = "RJ02"'), ['DALYTRAN-CARD-NUM', 'DALYTRAN-AMT', 'DALYTRAN-STATUS']),
      block('B4', '2000-VALIDATE-AND-POST · APPROVE',
        'Approved rows stamp the batch timestamp at bytes 305-330 and APPR at bytes 331-334.', 'REF_MOD_OFFSET',
        lineRange(a.cbtrn02c, 'MOVE WS-BATCH-TS', 'MOVE "APPR"'), lineRange(trnPy, 'rec = rec[:304]', 'status = "APPR"'),
        ['DALYTRAN-PROC-TS', 'DALYTRAN-STATUS']),
      block('B5', '2000-VALIDATE-AND-POST · WRITE', 'Emit one 350-byte line-sequential record.', 'NONE',
        lineRange(a.cbtrn02c, 'WRITE OUTTRAN-RECORD.'), lineRange(trnPy, 'fout.write')),
    ],
    untested: [
      { cobol_paragraph: '2000-VALIDATE-AND-POST (RJ01)', cobol_lines: lineRange(a.cbtrn02c, 'MOVE "RJ01"'),
        reason: 'clean_input.dat has no blank card number; the RJ01 branch is not exercised.' },
      { cobol_paragraph: '2000-VALIDATE-AND-POST (RJ02)', cobol_lines: lineRange(a.cbtrn02c, 'MOVE "RJ02"'),
        reason: 'clean_input.dat has no zero amount; the RJ02 branch is not exercised.' },
    ],
    telemetry: tel(5120, 3340, 1480),
  });

  // Rounding Defect Demo: same CBACT04C.cbl (80 B), half-cent tie data, banker's-rounding candidate.
  const rec = (i, f, lo, hi, exp, act, name) => ({
    record_index: i, kind: 'VALUE_MISMATCH', byte_start: lo, byte_length: hi - lo + 1, byte_end: hi,
    field_name: name, field_path: `ACCT-IN-RECORD.${name}`, expected_raw: exp, actual_raw: act,
    expected_value: f(exp), actual_value: f(act),
  });
  const cents = (s) => (Number(s) / 100).toFixed(2);
  const diffs = [
    rec(1, cents, 32, 40, '000000003', '000000002', 'ACCT-CALC-INT'),
    rec(1, cents, 41, 51, '00000001003', '00000001002', 'ACCT-NEW-BAL'),
    rec(2, cents, 32, 40, '000000063', '000000062', 'ACCT-CALC-INT'),
    rec(2, cents, 41, 51, '00000025063', '00000025062', 'ACCT-NEW-BAL'),
  ];
  const demo = assemble({
    id: 'demo', jobId: 'job_rounding_demo', source: a.cbact04c, python: a.demoPy, layout: cbactLayout,
    verification: {
      status: 'BYTE_DRIFT', record_parity_pct: 33.33, field_parity_pct: 83.33,
      records_expected: 3, records_actual: 3,
      diff_counts: { ...ZERO, value_mismatch: diffs.length },
      first_divergence: { record_index: 1, byte_start: 32, field_name: 'ACCT-CALC-INT' },
      truncated: false, diffs, artifacts: artifacts('demo'),
    },
    trace: cbactTrace(a.demoPy),
    untested: [{ cobol_paragraph: '2000-COMPUTE-INTEREST (ZERO)', cobol_lines: lineRange(a.cbact04c, 'MOVE "ZERO"'),
      reason: 'Demo input has no zero-balance record; the ZERO branch is not exercised.' }],
    telemetry: tel(4210, 2410, 1010),
  });
  // In the demo the flagged rounding block is the one that owns the drift.

  return { cbact04c: cbact, cbtrn02c: cbtrn, demo };
}

export const SCENARIO_META = {
  cbtrn02c: { width: 350, input: 'samples/data/cbtrn02c/clean_input.dat' },
  cbact04c: { width: 80, input: 'samples/data/cbact04c/clean_input.dat' },
  demo: { width: 80, input: 'samples/data/rounding_defect_demo/input.dat' },
};
