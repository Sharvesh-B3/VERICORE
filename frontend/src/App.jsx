import React, { useState } from 'react';
import Header from './components/Header.jsx';
import Ingestion from './components/Ingestion.jsx';
import Pipeline, { failStageIndex } from './components/Pipeline.jsx';
import ErrorBanner, { RetryBanner } from './components/ErrorBanner.jsx';
import ByteRuler from './components/ByteRuler.jsx';
import { FieldTable, TreeView } from './components/LayoutInspector.jsx';
import { CobolPane, PythonPane } from './components/Panes.jsx';
import { TraceDrawer, WarningsStrip } from './components/Traceability.jsx';
import { StatusBar, DiffTable } from './components/Diff.jsx';
import SignOff from './components/SignOff.jsx';
import Benchmark from './components/Benchmark.jsx';
import * as api from './api.js';
import { SAMPLES } from './samples.js';

const STEP_MS = 700; // visible dwell per pipeline stage
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function initialReviews(sample) {
  return Object.fromEntries(
    (sample?.traceability_map || []).map((b) => [b.block_id, b.review_status || 'PENDING'])
  );
}

const makePreview = (id) => (SAMPLES.find((s) => s.id === id) || SAMPLES[1]).preview();

export default function App() {
  const [scenario, setScenario] = useState('cbact04c');
  const [preview, setPreview] = useState(() => makePreview('cbact04c')); // READY-state source + layout
  const [tab, setTab] = useState('Workbench');
  const [leftTab, setLeftTab] = useState('Source');
  const [result, setResult] = useState(null);
  const [code, setCode] = useState('');
  const [reviews, setReviews] = useState({});
  const [busy, setBusy] = useState(null);
  const [stage, setStage] = useState(-1);
  const [errors, setErrors] = useState([]);
  const [retry, setRetry] = useState(null);
  const [focus, setFocus] = useState(null);
  const [justVerified, setJustVerified] = useState(false);

  const blocks = result?.traceability_map || [];
  const v = result?.verification;
  const dirty = !!result && code !== (result.python_code || '');
  const compileErr = errors.find((e) => e.kind === 'COBOL_COMPILE_ERROR');
  const runState = busy === 'run' ? 'running' : errors.length && !result ? 'error' : result ? 'success' : 'idle';
  const layoutSource = result?.layout_source ?? result?.layout?.layout_source ?? preview.layout_source;

  // What the left column shows: the run result when present, else the READY-state preview.
  const view = {
    cobol_source: result?.cobol_source || preview.cobol_source,
    layout: result?.layout || preview.layout,
  };

  const fail = (e) => setErrors(e.errors || [{ kind: 'ERROR', message: e.message }]);

  function resetRun() {
    setResult(null);
    setCode('');
    setReviews({});
    setErrors([]);
    setRetry(null);
    setFocus(null);
    setLeftTab('Source');
    setJustVerified(false);
  }

  function selectScenario(id) {
    if (busy) return;
    setScenario(id);
    setPreview(makePreview(id));
    resetRun();
  }

  function previewFile(file) {
    if (busy) return;
    resetRun();
    if (!file) return setPreview(makePreview(scenario));
    file.text().then((t) => setPreview({ cobol_source: t, layout: null, layout_source: null }));
  }

  async function run(args) {
    resetRun();
    setBusy('run');
    setStage(0);
    const t0 = Date.now();
    const ticker = setInterval(() => setStage((s) => Math.min(s + 1, 3)), STEP_MS);
    try {
      // Hold at least one full pass over the 4 stages so the animation is always visible.
      const [raw] = await Promise.all([api.modernize({ ...args, onRetry: setRetry }), sleep(STEP_MS * 4)]);
      const r = api.normalizeResult(raw);
      setResult(r);
      setCode(r.python_code || '');
      setReviews(initialReviews(r));
    } catch (e) {
      const errs = e.errors || [{ kind: 'ERROR', message: e.message }];
      await sleep(Math.max(0, failStageIndex(errs) * STEP_MS + 350 - (Date.now() - t0)));
      setErrors(errs);
    } finally {
      clearInterval(ticker);
      setBusy(null);
      setRetry(null);
      setStage(-1);
    }
  }

  async function reverify() {
    setBusy('reverify');
    setErrors([]);
    setRetry(null);
    setJustVerified(false);
    try {
      const r = await api.reverify(result, code, setRetry);
      setResult((prev) => api.normalizeResult({ ...prev, ...r }));
      setCode(r?.python_code ?? code);
      setJustVerified(true);
      setTimeout(() => setJustVerified(false), 4000);
    } catch (e) {
      fail(e);
    } finally {
      setBusy(null);
      setRetry(null);
    }
  }

  async function review(blockId, status) {
    const prev = reviews;
    setReviews({ ...reviews, [blockId]: status });
    try {
      await api.review(result?.job_id, blockId, status);
    } catch (e) {
      setReviews(prev);
      fail(e);
    }
  }

  const blockFor = (d) =>
    blocks.find((b) => b.fields?.includes(d.field_name)) ||
    blocks.find((b) => `${b.business_rule} ${b.cobol_paragraph}`.includes(d.field_name)) ||
    blocks.find((b) => b.risk_flag && b.risk_flag !== 'NONE') ||
    blocks[0];

  const selectBlock = (b) => {
    setLeftTab('Source');
    setFocus({
      blockId: b.block_id,
      range: b.cobol_lines,
      py: b.python_lines,
      nonce: Date.now(),
      field: null,
      diffKey: null,
      bytes: null,
    });
  };

  const selectDiff = (d) => {
    const b = blockFor(d);
    setLeftTab('Source');
    setFocus({
      blockId: b?.block_id,
      range: b?.cobol_lines,
      py: b?.python_lines,
      nonce: Date.now(),
      field: d.field_name,
      diffKey: `${d.record_index}:${d.field_path}`,
      bytes: [d.byte_start, d.byte_end],
    });
  };

  const jumpFirst = () => {
    const fd = v?.first_divergence;
    const list = v?.diffs || [];
    if (!fd) return;
    const d = list.find((x) => x.record_index === fd.record_index && x.field_name === fd.field_name) || list[0];
    if (d) selectDiff(d);
  };

  const ready = !result;
  const running = busy === 'run';

  return (
    <div className="min-h-screen bg-canvas pb-28 text-ink1">
      <Header result={result} tab={tab} setTab={setTab} />

      <main className="mx-auto max-w-[1920px] space-y-3 px-4 py-3">
        {tab === 'Baseline Benchmark' ? (
          <Benchmark />
        ) : (
          <>
            <Ingestion
              onRun={run}
              busy={running}
              runState={runState}
              scenario={scenario}
              onScenario={selectScenario}
              onCbl={previewFile}
            />
            <Pipeline running={running} activeStage={stage} failed={errors.length > 0} errors={errors} result={result} />
            <RetryBanner retry={retry} />
            <ErrorBanner errors={errors} onDismiss={() => setErrors([])} />

            <StatusBar result={result} onJump={jumpFirst} running={running} failed={errors.length > 0 && !result} />

            <div className="grid gap-3 xl:grid-cols-[minmax(0,1fr)_350px_minmax(0,1fr)]">
              {/* Left Column — Dark Technical Well: Legacy COBOL & Byte Structure */}
              <section
                className="well-card flex h-[590px] min-h-0 flex-col overflow-hidden"
                aria-label="Legacy COBOL and byte layout"
              >
                <div className="flex flex-wrap items-center gap-2 border-b border-wellEdge bg-wellHead px-3 py-2">
                  <h2 className="text-[12px] font-semibold text-wellT1">Legacy COBOL</h2>
                  {view.layout?.source_file && (
                    <span className="truncate rounded border border-wellEdge bg-wellElev px-1.5 py-0.5 font-mono text-[10px] text-wellT2">
                      {view.layout.source_file}
                    </span>
                  )}
                  {layoutSource === 'input_fallback' && (
                    <span className="rounded border border-warn/50 bg-warn/15 px-1.5 py-0.5 font-mono text-[10px] font-medium text-warn">
                      Mapped via input layout
                    </span>
                  )}

                  <div className="ml-auto inline-flex rounded border border-wellEdge bg-well p-0.5 text-[11px]" role="tablist">
                    {['Source', 'Fields', 'Tree'].map((t) => {
                      const label = t === 'Fields' ? 'Field Inspector' : t === 'Tree' ? 'Record Tree' : 'Source Code';
                      const active = leftTab === t;
                      return (
                        <button
                          key={t}
                          type="button"
                          role="tab"
                          aria-selected={active}
                          onClick={() => setLeftTab(t)}
                          className={`tx rounded px-2.5 py-0.5 text-[11px] font-medium ${
                            active ? 'bg-wellElev text-wellT1 shadow-sm ring-1 ring-signal/40' : 'text-wellT2 hover:text-wellT1'
                          }`}
                        >
                          {label}
                        </button>
                      );
                    })}
                  </div>
                </div>

                {/* Interactive Fixed-Width Byte Ruler (record layout preview in READY state) */}
                {view.layout && (
                  <div className="border-b border-wellEdge bg-wellHead/60 px-3 py-2.5">
                    <div className="mb-1.5 flex items-baseline justify-between gap-2 font-mono text-[11px]">
                      <span className="font-semibold text-wellT1">{view.layout.record_name}</span>
                      <span className="tnum text-signal">{view.layout.record_width} bytes (1-based)</span>
                    </div>
                    <ByteRuler layout={view.layout} activeField={focus?.field} bytes={focus?.bytes} />
                  </div>
                )}

                {leftTab === 'Source' && <CobolPane source={view.cobol_source} hl={focus} errLine={compileErr?.line} />}
                {leftTab === 'Fields' && (
                  <div className="well-scroll min-h-0 flex-1 overflow-auto bg-well">
                    <FieldTable layout={view.layout} activeField={focus?.field} />
                  </div>
                )}
                {leftTab === 'Tree' && (
                  <div className="well-scroll min-h-0 flex-1 overflow-auto bg-well">
                    <TreeView tree={view.layout?.tree} />
                  </div>
                )}
              </section>

              {/* Middle Column — Light Studio Drawer: Traceability & Human Review */}
              <section className="card h-[590px] min-h-0 overflow-hidden" aria-label="Traceability and review">
                <TraceDrawer
                  blocks={blocks}
                  reviews={reviews}
                  activeId={focus?.blockId}
                  onSelect={selectBlock}
                  onReview={review}
                  ready={ready}
                />
              </section>

              {/* Right Column — Dark Technical Well: Modernized Python (Editable) */}
              <section className="well-card h-[590px] min-h-0 overflow-hidden" aria-label="Modernized Python">
                <PythonPane
                  code={code}
                  setCode={setCode}
                  hl={focus}
                  onReverify={reverify}
                  busy={busy === 'reverify'}
                  dirty={dirty}
                  justVerified={justVerified}
                  ready={ready}
                />
              </section>
            </div>

            <DiffTable v={v} onSelect={selectDiff} activeKey={focus?.diffKey} running={running} failed={errors.length > 0 && !result} />
            {result && (
              <WarningsStrip untested={result.untested_branches} warnings={result.layout?.warnings} errors={result.errors} />
            )}
          </>
        )}
      </main>

      {tab === 'Workbench' && <SignOff result={result} code={code} reviews={reviews} />}
    </div>
  );
}
