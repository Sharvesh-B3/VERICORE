import React, { useMemo, useState } from 'react';
import Header from './components/Header.jsx';
import Ingestion from './components/Ingestion.jsx';
import ErrorBanner, { RetryBanner } from './components/ErrorBanner.jsx';
import LayoutStrip from './components/LayoutStrip.jsx';
import { CobolPane, PythonPane } from './components/Panes.jsx';
import Traceability, { UntestedBranches } from './components/Traceability.jsx';
import { ParityStrip, DiffTable } from './components/Diff.jsx';
import SignOff from './components/SignOff.jsx';
import Benchmark from './components/Benchmark.jsx';
import * as api from './api.js';
import { SAMPLES } from './samples.js';
import { USE_MOCK_DATA } from './config.js';

export default function App() {
  const [tab, setTab] = useState('Workbench');
  const [result, setResult] = useState(null);
  const [code, setCode] = useState('');
  const [reviews, setReviews] = useState({});
  const [ack, setAck] = useState(false);
  const [busy, setBusy] = useState(null);
  const [errors, setErrors] = useState([]);
  const [retry, setRetry] = useState(null);
  const [focus, setFocus] = useState(null);
  const [errSource, setErrSource] = useState(null);

  const blocks = result?.traceability_map || [];
  const v = result?.verification;
  const dirty = result && code !== result.python_code;
  const compileErr = errors.find((e) => e.kind === 'COBOL_COMPILE_ERROR');

  const fail = (e) => setErrors(e.errors || [{ kind: 'ERROR', message: e.message }]);

  async function run(args) {
    setBusy('run'); setErrors([]); setRetry(null); setAck(false); setErrSource(null);
    try {
      const r = await api.modernize({ ...args, onRetry: setRetry });
      setResult(r); setCode(r.python_code || ''); setFocus(null);
      setReviews(Object.fromEntries((r.traceability_map || []).map((b) => [b.block_id, b.review_status || 'PENDING'])));
    } catch (e) {
      fail(e);
      if (args.cbl) args.cbl.text().then(setErrSource);
      else if (USE_MOCK_DATA) setErrSource((SAMPLES.find((s) => s.id === args.sampleId) || SAMPLES[1]).make().cobol_source);
    } finally { setBusy(null); setRetry(null); }
  }

  async function reverify() {
    setBusy('reverify'); setErrors([]); setRetry(null);
    try {
      const r = await api.reverify(result, code, setRetry);
      setResult((prev) => ({ ...prev, ...r })); setCode(r.python_code ?? code);
    } catch (e) { fail(e); } finally { setBusy(null); setRetry(null); }
  }

  async function review(blockId, status) {
    const prev = reviews;
    setReviews({ ...reviews, [blockId]: status });
    try { await api.review(result.job_id, blockId, status); } catch (e) { setReviews(prev); fail(e); }
  }

  const blockFor = (d) => blocks.find((b) => b.fields?.includes(d.field_name))
    || blocks.find((b) => `${b.business_rule} ${b.cobol_paragraph}`.includes(d.field_name))
    || blocks.find((b) => b.risk_flag && b.risk_flag !== 'NONE') || blocks[0];

  const selectBlock = (b) => setFocus({ blockId: b.block_id, range: b.cobol_lines, py: b.python_lines, nonce: Date.now(), field: null, diffKey: null });
  const selectDiff = (d) => {
    const b = blockFor(d);
    setFocus({ blockId: b?.block_id, range: b?.cobol_lines, py: b?.python_lines, nonce: Date.now(), field: d.field_name, diffKey: `${d.record_index}:${d.field_path}` });
  };
  const jumpFirst = () => {
    const fd = v.first_divergence;
    const d = v.diffs.find((x) => x.record_index === fd.record_index && x.field_name === fd.field_name) || v.diffs[0];
    if (d) selectDiff(d);
  };

  const hl = useMemo(() => focus, [focus]);

  return (
    <div className="min-h-screen">
      <Header result={result} tab={tab} setTab={setTab} />
      <main className="mx-auto max-w-[1600px] space-y-4 px-4 py-4">
        {tab === 'Baseline Benchmark' ? <Benchmark /> : (
          <>
            <Ingestion onRun={run} busy={busy === 'run'} />
            <RetryBanner retry={retry} />
            <ErrorBanner errors={errors} onDismiss={() => setErrors([])} />
            {!result && !compileErr && (
              <p className="rounded-lg border border-dashed border-zinc-800 px-4 py-16 text-center text-sm text-zinc-500">
                Pick a sample or upload a .cbl and .dat, then run the parity check.
              </p>
            )}
            {!result && compileErr && errSource && <CobolPane source={errSource} errLine={compileErr.line} />}
            {result && (
              <>
                <LayoutStrip layout={result.layout} activeField={focus?.field} />
                <ParityStrip v={v} onJump={jumpFirst} />
                <UntestedBranches items={result.untested_branches} />
                <div className="grid gap-4 lg:grid-cols-2">
                  <div>
                    <h2 className="mb-2 flex h-[34px] items-center text-sm font-semibold text-zinc-100">COBOL <span className="ml-2 font-mono text-xs font-normal text-zinc-500">{result.layout?.source_file}</span></h2>
                    <CobolPane source={result.cobol_source} hl={hl} errLine={compileErr?.line} />
                  </div>
                  <div>
                    <PythonPane code={code} setCode={setCode} hl={hl} onReverify={reverify} busy={busy === 'reverify'} dirty={dirty} />
                  </div>
                </div>
                <Traceability blocks={blocks} reviews={reviews} activeId={focus?.blockId} onSelect={selectBlock} onReview={review} />
                <DiffTable v={v} onSelect={selectDiff} activeKey={focus?.diffKey} />
                <SignOff result={result} code={code} reviews={reviews} ack={ack} setAck={setAck} />
              </>
            )}
          </>
        )}
      </main>
    </div>
  );
}
