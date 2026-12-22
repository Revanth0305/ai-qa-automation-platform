import { useEffect, useState } from 'react';
import { Camera, CheckCircle2, ChevronDown, ChevronRight, Clock, Terminal, XCircle } from 'lucide-react';
import { api, resolveAssetUrl } from '../api';
import type { TestRun } from '../types';

interface RunsViewProps {
  runs: TestRun[];
  selectedRunId: number | null;
  onSelectRun: (id: number) => void;
  onZoomScreenshot: (url: string, caption: string) => void;
  onRunsUpdated: () => void;
}

export function RunsView({ runs, selectedRunId, onSelectRun, onZoomScreenshot, onRunsUpdated }: RunsViewProps) {
  const [detail, setDetail] = useState<TestRun | null>(null);
  const [expanded, setExpanded] = useState<Record<number, boolean>>({});
  const activeId = selectedRunId ?? runs[0]?.id ?? null;

  useEffect(() => {
    if (!activeId) {
      setDetail(null);
      return;
    }
    let alive = true;
    let timer: ReturnType<typeof setTimeout> | null = null;

    const load = async () => {
      try {
        const res = await api.run(activeId);
        if (!alive) return;
        setDetail(res);
        // Auto-expand failed tests so screenshots appear immediately!
        setExpanded((prev) => {
          const next = { ...prev };
          (res.results || []).forEach((r) => {
            if (r.status !== 'passed' && next[r.id] === undefined) {
              next[r.id] = true;
            }
          });
          return next;
        });
        if (res.status === 'queued' || res.status === 'running') {
          timer = setTimeout(load, 850);
        } else {
          onRunsUpdated();
        }
      } catch {
        // ignore transient errors
      }
    };
    load();
    return () => {
      alive = false;
      if (timer) clearTimeout(timer);
    };
  }, [activeId]);

  const statusBadge = (status: string) => {
    if (status === 'passed') return 'badge-pass';
    if (status === 'running' || status === 'queued') return 'badge-info';
    return 'badge-fail';
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Live Run Console</h1>
          <p className="page-subtitle">
            Step-by-step Playwright &amp; API execution timeline, console errors, request/response diffs, and failure screenshots.
          </p>
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '290px 1fr', gap: 16, alignItems: 'start' }}>
        <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 8, maxHeight: '76vh', overflowY: 'auto' }}>
          <div className="section-title" style={{ marginBottom: 4 }}>Run History ({runs.length})</div>
          {runs.map((r) => (
            <button
              key={r.id}
              type="button"
              onClick={() => onSelectRun(r.id)}
              style={{
                textAlign: 'left',
                padding: '10px 12px',
                borderRadius: 10,
                border: `1px solid ${r.id === activeId ? 'rgba(6,182,212,0.5)' : 'var(--border)'}`,
                background: r.id === activeId ? 'var(--accent-soft)' : 'rgba(10,18,33,0.55)',
                cursor: 'pointer',
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 }}>
                <span className="mono" style={{ fontWeight: 700, fontSize: 12.5 }}>Run #{r.id}</span>
                <span className={`badge ${statusBadge(r.status)}`}>{r.status}</span>
              </div>
              <div style={{ fontSize: 12.5, fontWeight: 600, marginBottom: 4 }}>{r.suite_name}</div>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11.5, color: 'var(--text-secondary)' }}>
                <span className="mono">
                  <span style={{ color: '#34d399' }}>{r.passed_tests}P</span> /{' '}
                  <span style={{ color: '#fb7185' }}>{r.failed_tests + r.error_tests}F</span>
                </span>
                <span className={`badge ${r.target_mode === 'faulted' ? 'badge-fail' : 'badge-pass'}`} style={{ fontSize: 9.5 }}>
                  {r.target_mode}
                </span>
              </div>
            </button>
          ))}
        </div>

        <div className="card">
          {!detail ? (
            <p style={{ color: 'var(--text-secondary)' }}>No runs yet. Trigger a suite from Dashboard or Test Suites.</p>
          ) : (
            <>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10, marginBottom: 16 }}>
                <div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                    <h2 style={{ fontSize: 20, fontWeight: 800 }}>
                      Run #{detail.id}: {detail.suite_name}
                    </h2>
                    <span className={`badge ${statusBadge(detail.status)}`}>{detail.status}</span>
                    <span className={`badge ${detail.target_mode === 'faulted' ? 'badge-fail' : 'badge-pass'}`}>
                      {detail.target_mode} mode
                    </span>
                  </div>
                  <div style={{ fontSize: 12.5, color: 'var(--text-secondary)', marginTop: 4, display: 'flex', gap: 14 }}>
                    <span className="mono">Pass rate: {detail.pass_rate}%</span>
                    <span className="mono"><Clock size={12} style={{ verticalAlign: 'middle' }} /> {Math.round(detail.duration_ms)} ms</span>
                    <span>Total: {detail.total_tests}</span>
                  </div>
                </div>
              </div>

              {(detail.status === 'queued' || detail.status === 'running') && (
                <div className="panel" style={{ marginBottom: 14, borderColor: 'rgba(6,182,212,0.4)', fontSize: 13 }}>
                  Executing live tests ({detail.passed_tests + detail.failed_tests + detail.error_tests} / {detail.total_tests} complete)... polling automatically.
                </div>
              )}

              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                {(detail.results || []).map((res) => {
                  const isOpen = Boolean(expanded[res.id]);
                  const shotUrl = resolveAssetUrl(res.screenshot_url);
                  return (
                    <div
                      key={res.id}
                      className="panel"
                      style={{
                        borderColor: res.status === 'passed' ? 'var(--border)' : 'rgba(244,63,94,0.45)',
                      }}
                    >
                      <button
                        type="button"
                        onClick={() => setExpanded((p) => ({ ...p, [res.id]: !p[res.id] }))}
                        style={{
                          width: '100%',
                          background: 'transparent',
                          border: 'none',
                          cursor: 'pointer',
                          display: 'flex',
                          justifyContent: 'space-between',
                          alignItems: 'center',
                          gap: 10,
                          textAlign: 'left',
                        }}
                      >
                        <div style={{ display: 'flex', alignItems: 'center', gap: 9, flexWrap: 'wrap' }}>
                          {isOpen ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
                          {res.status === 'passed' ? (
                            <CheckCircle2 size={16} color="#10b981" />
                          ) : (
                            <XCircle size={16} color="#f43f5e" />
                          )}
                          <span style={{ fontWeight: 700, fontSize: 14 }}>{res.test_name}</span>
                          <span className="badge badge-muted">{res.test_type}</span>
                          <span className="badge badge-info">{res.priority}</span>
                          {shotUrl && (
                            <span className="badge badge-fail">
                              <Camera size={11} /> Screenshot
                            </span>
                          )}
                        </div>
                        <span className="mono" style={{ fontSize: 12, color: 'var(--text-secondary)' }}>
                          {Math.round(res.duration_ms)} ms
                        </span>
                      </button>

                      {isOpen && (
                        <div style={{ marginTop: 14, display: 'flex', flexDirection: 'column', gap: 12 }}>
                          {res.error_message && (
                            <div
                              style={{
                                background: 'rgba(244,63,94,0.12)',
                                border: '1px solid rgba(244,63,94,0.35)',
                                color: '#fda4af',
                                borderRadius: 8,
                                padding: '10px 12px',
                                fontSize: 12.5,
                              }}
                              className="mono"
                            >
                              {res.error_message}
                            </div>
                          )}

                          <div style={{ display: 'grid', gridTemplateColumns: shotUrl ? '1.3fr 1fr' : '1fr', gap: 14, alignItems: 'start' }}>
                            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                              <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase' }}>
                                Step Timeline
                              </div>
                              {(res.steps || []).map((st, i) => (
                                <div key={i} className={`step-row ${st.status === 'failed' ? 'failed' : ''}`}>
                                  <div>
                                    <span className={`badge ${st.status === 'passed' ? 'badge-pass' : 'badge-fail'}`} style={{ marginRight: 8 }}>
                                      {st.action}
                                    </span>
                                    <span className="mono" style={{ fontSize: 12, color: '#cbd5e1' }}>
                                      {st.target}
                                    </span>
                                    <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 3 }}>
                                      {st.detail}
                                    </div>
                                  </div>
                                  <span className="mono" style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                                    {Math.round(st.duration_ms || 0)}ms
                                  </span>
                                </div>
                              ))}
                            </div>

                            {shotUrl && (
                              <div>
                                <div style={{ fontSize: 11, fontWeight: 700, color: '#fb7185', textTransform: 'uppercase', marginBottom: 6 }}>
                                  Playwright Failure Screenshot (click to zoom)
                                </div>
                                <img
                                  src={shotUrl}
                                  alt={`Failure screenshot for ${res.test_name}`}
                                  className="screenshot-thumb"
                                  onClick={() => onZoomScreenshot(shotUrl, `${res.test_name} — ${res.error_message}`)}
                                />
                              </div>
                            )}
                          </div>

                          {res.console_errors?.length > 0 && (
                            <div>
                              <div style={{ fontSize: 11, fontWeight: 700, color: '#fbbf24', textTransform: 'uppercase', marginBottom: 4 }}>
                                <Terminal size={12} style={{ verticalAlign: 'middle' }} /> Browser Console Errors
                              </div>
                              <pre className="code-block" style={{ color: '#fde68a' }}>
                                {res.console_errors.join('\n')}
                              </pre>
                            </div>
                          )}

                          {res.assertions_result?.length > 0 && (
                            <div>
                              <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', marginBottom: 4 }}>
                                Assertion Diff
                              </div>
                              <table className="table">
                                <thead>
                                  <tr>
                                    <th>Check</th>
                                    <th>Expected</th>
                                    <th>Actual</th>
                                    <th>Result</th>
                                  </tr>
                                </thead>
                                <tbody>
                                  {res.assertions_result.map((a) => (
                                    <tr key={a.index}>
                                      <td className="mono">{a.type}{a.target ? `(${a.target})` : ''}</td>
                                      <td className="mono">{JSON.stringify(a.expected)}</td>
                                      <td className="mono" style={{ color: a.passed ? '#34d399' : '#fb7185' }}>
                                        {JSON.stringify(a.actual)}
                                      </td>
                                      <td>
                                        <span className={`badge ${a.passed ? 'badge-pass' : 'badge-fail'}`}>
                                          {a.passed ? 'PASS' : 'FAIL'}
                                        </span>
                                      </td>
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            </div>
                          )}

                          {res.request_snapshot && (
                            <div className="grid-2">
                              <div>
                                <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--text-muted)', marginBottom: 4 }}>
                                  REQUEST
                                </div>
                                <pre className="code-block" style={{ maxHeight: 180 }}>
                                  {JSON.stringify(res.request_snapshot, null, 2)}
                                </pre>
                              </div>
                              <div>
                                <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--text-muted)', marginBottom: 4 }}>
                                  RESPONSE
                                </div>
                                <pre className="code-block" style={{ maxHeight: 180 }}>
                                  {JSON.stringify(res.response_snapshot, null, 2)}
                                </pre>
                              </div>
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
