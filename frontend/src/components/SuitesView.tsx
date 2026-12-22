import { useEffect, useState } from 'react';
import { FolderPlus, Play, Plus, ShieldCheck, ShieldX, Trash2 } from 'lucide-react';
import { api } from '../api';
import type { Priority, TestCategory, TestSuite, TestType } from '../types';

interface SuitesViewProps {
  suites: TestSuite[];
  selectedSuiteId: number | null;
  onSelectSuite: (id: number) => void;
  onRefresh: () => Promise<void>;
  onRunSuite: (suiteId: number) => void;
  onRunSingle: (caseId: number) => void;
  onToast: (msg: string) => void;
}

export function SuitesView({
  suites,
  selectedSuiteId,
  onSelectSuite,
  onRefresh,
  onRunSuite,
  onRunSingle,
  onToast,
}: SuitesViewProps) {
  const [detail, setDetail] = useState<TestSuite | null>(null);
  const [showNewSuite, setShowNewSuite] = useState(false);
  const [newSuiteName, setNewSuiteName] = useState('');
  const [newSuiteDesc, setNewSuiteDesc] = useState('');
  const [newSuiteType, setNewSuiteType] = useState<'ui' | 'api' | 'mixed'>('mixed');

  const [showNewCase, setShowNewCase] = useState(false);
  const [caseName, setCaseName] = useState('');
  const [caseType, setCaseType] = useState<TestType>('api');
  const [caseCategory, setCaseCategory] = useState<TestCategory>('positive');
  const [casePriority, setCasePriority] = useState<Priority>('P1');
  const [apiMethod, setApiMethod] = useState('GET');
  const [apiUrl, setApiUrl] = useState('/shopflow/api/products');
  const [expectedStatus, setExpectedStatus] = useState('200');
  const [expectedSla, setExpectedSla] = useState('500');
  const [uiTargetUrl, setUiTargetUrl] = useState('/shopflow');
  const [uiAssertSelector, setUiAssertSelector] = useState('#products-grid');
  const [urlCheck, setUrlCheck] = useState<{ safe: boolean; reason: string } | null>(null);

  const activeId = selectedSuiteId ?? suites[0]?.id ?? null;

  useEffect(() => {
    if (!activeId) {
      setDetail(null);
      return;
    }
    api
      .suite(activeId)
      .then(setDetail)
      .catch(() => setDetail(null));
  }, [activeId, suites]);

  const handleCreateSuite = async () => {
    if (!newSuiteName.trim()) return;
    try {
      const s = await api.createSuite({
        name: newSuiteName.trim(),
        description: newSuiteDesc.trim(),
        suite_type: newSuiteType,
        tags: [newSuiteType],
      });
      setNewSuiteName('');
      setNewSuiteDesc('');
      setShowNewSuite(false);
      await onRefresh();
      onSelectSuite(s.id);
      onToast(`Created suite "${s.name}".`);
    } catch (err) {
      onToast((err as Error).message);
    }
  };

  const handleCheckUrl = async (target: string) => {
    try {
      const res = await api.checkUrl(target);
      setUrlCheck(res);
    } catch (err) {
      setUrlCheck({ safe: false, reason: (err as Error).message });
    }
  };

  const handleCreateCase = async () => {
    if (!activeId || !caseName.trim()) return;
    const config =
      caseType === 'api'
        ? {
            method: apiMethod,
            url: apiUrl.trim(),
            headers: {},
            assertions: [
              { type: 'status_code', operator: 'eq', expected: Number(expectedStatus) || 200 },
              { type: 'response_time_ms', operator: 'lte', expected: Number(expectedSla) || 500 },
            ],
          }
        : {
            steps: [
              { action: 'goto', target: uiTargetUrl.trim() },
              { action: 'assert_visible', target: uiAssertSelector.trim() },
            ],
          };
    try {
      await api.createTest({
        suite_id: activeId,
        name: caseName.trim(),
        description: '',
        test_type: caseType,
        category: caseCategory,
        priority: casePriority,
        config,
        source: 'manual',
        enabled: true,
      });
      setCaseName('');
      setShowNewCase(false);
      await onRefresh();
      onToast('Added new test case.');
    } catch (err) {
      onToast((err as Error).message);
    }
  };

  const handleDeleteCase = async (id: number) => {
    try {
      await api.deleteTest(id);
      await onRefresh();
      onToast('Test case deleted.');
    } catch (err) {
      onToast((err as Error).message);
    }
  };

  const handleToggleEnabled = async (id: number, enabled: boolean) => {
    await api.updateTest(id, { enabled: !enabled });
    await onRefresh();
  };

  const catBadge = (cat: string) => {
    if (cat === 'positive') return 'badge-pass';
    if (cat === 'negative') return 'badge-fail';
    if (cat === 'security') return 'badge-warn';
    return 'badge-violet';
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Test Suites &amp; Builder</h1>
          <p className="page-subtitle">Manage executable Playwright UI &amp; httpx API suites with SSRF-safe URL validation.</p>
        </div>
        <button type="button" className="btn btn-primary" onClick={() => setShowNewSuite((v) => !v)}>
          <FolderPlus size={15} /> New Suite
        </button>
      </div>

      {showNewSuite && (
        <div className="card" style={{ marginBottom: 16 }}>
          <div className="section-title">Create Test Suite</div>
          <div className="grid-3" style={{ marginBottom: 12 }}>
            <div>
              <label className="label">Suite Name</label>
              <input className="input" placeholder="Payments Regression" value={newSuiteName} onChange={(e) => setNewSuiteName(e.target.value)} />
            </div>
            <div>
              <label className="label">Description</label>
              <input className="input" placeholder="Optional summary" value={newSuiteDesc} onChange={(e) => setNewSuiteDesc(e.target.value)} />
            </div>
            <div>
              <label className="label">Suite Type</label>
              <select className="select" value={newSuiteType} onChange={(e) => setNewSuiteType(e.target.value as 'ui' | 'api' | 'mixed')}>
                <option value="mixed">Mixed (UI + API)</option>
                <option value="ui">Playwright UI</option>
                <option value="api">httpx API</option>
              </select>
            </div>
          </div>
          <div style={{ display: 'flex', gap: 8 }}>
            <button type="button" className="btn btn-primary btn-sm" onClick={handleCreateSuite}>Create Suite</button>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setShowNewSuite(false)}>Cancel</button>
          </div>
        </div>
      )}

      <div style={{ display: 'grid', gridTemplateColumns: '290px 1fr', gap: 16, alignItems: 'start' }}>
        <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          <div className="section-title" style={{ marginBottom: 4 }}>Suites ({suites.length})</div>
          {suites.map((s) => (
            <button
              key={s.id}
              type="button"
              onClick={() => onSelectSuite(s.id)}
              style={{
                textAlign: 'left',
                padding: '11px 12px',
                borderRadius: 10,
                border: `1px solid ${s.id === activeId ? 'rgba(6,182,212,0.5)' : 'var(--border)'}`,
                background: s.id === activeId ? 'var(--accent-soft)' : 'rgba(10,18,33,0.55)',
                cursor: 'pointer',
              }}
            >
              <div style={{ fontWeight: 700, fontSize: 13.5, marginBottom: 4 }}>{s.name}</div>
              <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', fontSize: 11, color: 'var(--text-secondary)' }}>
                <span className="badge badge-muted">{s.test_count} tests</span>
                {s.ui_count > 0 && <span className="badge badge-info">{s.ui_count} UI</span>}
                {s.api_count > 0 && <span className="badge badge-violet">{s.api_count} API</span>}
              </div>
            </button>
          ))}
        </div>

        <div className="card">
          {!detail ? (
            <p style={{ color: 'var(--text-secondary)' }}>Select a suite to inspect or execute its test cases.</p>
          ) : (
            <>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 12, marginBottom: 16 }}>
                <div>
                  <h2 style={{ fontSize: 19, fontWeight: 800 }}>{detail.name}</h2>
                  <p style={{ fontSize: 13, color: 'var(--text-secondary)', marginTop: 3 }}>{detail.description}</p>
                </div>
                <div style={{ display: 'flex', gap: 8 }}>
                  <button type="button" className="btn btn-ghost btn-sm" onClick={() => setShowNewCase((v) => !v)}>
                    <Plus size={14} /> Add Test
                  </button>
                  <button type="button" className="btn btn-primary btn-sm" onClick={() => onRunSuite(detail.id)}>
                    <Play size={14} /> Run Saved Suite
                  </button>
                </div>
              </div>

              {showNewCase && (
                <div className="panel" style={{ marginBottom: 16 }}>
                  <div className="section-title">New Executable Test Case</div>
                  <div className="grid-2" style={{ marginBottom: 10 }}>
                    <div>
                      <label className="label">Test Name</label>
                      <input className="input" value={caseName} onChange={(e) => setCaseName(e.target.value)} placeholder="Verify products endpoint SLA" />
                    </div>
                    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 8 }}>
                      <div>
                        <label className="label">Type</label>
                        <select className="select" value={caseType} onChange={(e) => setCaseType(e.target.value as TestType)}>
                          <option value="api">API</option>
                          <option value="ui">UI</option>
                        </select>
                      </div>
                      <div>
                        <label className="label">Category</label>
                        <select className="select" value={caseCategory} onChange={(e) => setCaseCategory(e.target.value as TestCategory)}>
                          <option value="positive">Positive</option>
                          <option value="negative">Negative</option>
                          <option value="boundary">Boundary</option>
                          <option value="security">Security</option>
                        </select>
                      </div>
                      <div>
                        <label className="label">Priority</label>
                        <select className="select" value={casePriority} onChange={(e) => setCasePriority(e.target.value as Priority)}>
                          <option value="P0">P0</option>
                          <option value="P1">P1</option>
                          <option value="P2">P2</option>
                        </select>
                      </div>
                    </div>
                  </div>

                  {caseType === 'api' ? (
                    <div style={{ display: 'grid', gridTemplateColumns: '100px 1fr 110px 110px auto', gap: 8, alignItems: 'end' }}>
                      <div>
                        <label className="label">Method</label>
                        <select className="select" value={apiMethod} onChange={(e) => setApiMethod(e.target.value)}>
                          <option>GET</option>
                          <option>POST</option>
                          <option>PUT</option>
                          <option>DELETE</option>
                        </select>
                      </div>
                      <div>
                        <label className="label">Target URL (SSRF-guarded)</label>
                        <input className="input mono" value={apiUrl} onChange={(e) => { setApiUrl(e.target.value); setUrlCheck(null); }} />
                      </div>
                      <div>
                        <label className="label">Status Code</label>
                        <input className="input mono" value={expectedStatus} onChange={(e) => setExpectedStatus(e.target.value)} />
                      </div>
                      <div>
                        <label className="label">Max SLA (ms)</label>
                        <input className="input mono" value={expectedSla} onChange={(e) => setExpectedSla(e.target.value)} />
                      </div>
                      <button type="button" className="btn btn-ghost btn-sm" onClick={() => handleCheckUrl(apiUrl)}>
                        Verify URL
                      </button>
                    </div>
                  ) : (
                    <div className="grid-2">
                      <div>
                        <label className="label">Start URL</label>
                        <input className="input mono" value={uiTargetUrl} onChange={(e) => setUiTargetUrl(e.target.value)} />
                      </div>
                      <div>
                        <label className="label">Assert Visible CSS Selector</label>
                        <input className="input mono" value={uiAssertSelector} onChange={(e) => setUiAssertSelector(e.target.value)} />
                      </div>
                    </div>
                  )}

                  {urlCheck && (
                    <div style={{ marginTop: 8, fontSize: 12, display: 'flex', alignItems: 'center', gap: 6, color: urlCheck.safe ? '#34d399' : '#fb7185' }}>
                      {urlCheck.safe ? <ShieldCheck size={14} /> : <ShieldX size={14} />}
                      {urlCheck.safe ? `Safe target (${urlCheck.reason})` : urlCheck.reason}
                    </div>
                  )}

                  <div style={{ display: 'flex', gap: 8, marginTop: 12 }}>
                    <button type="button" className="btn btn-primary btn-sm" onClick={handleCreateCase}>Save Test Case</button>
                    <button type="button" className="btn btn-ghost btn-sm" onClick={() => setShowNewCase(false)}>Cancel</button>
                  </div>
                </div>
              )}

              <table className="table">
                <thead>
                  <tr>
                    <th>On</th>
                    <th>Test Name</th>
                    <th>Type</th>
                    <th>Category</th>
                    <th>Prio</th>
                    <th>Source</th>
                    <th style={{ textAlign: 'right' }}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {(detail.test_cases || []).map((tc) => (
                    <tr key={tc.id}>
                      <td>
                        <input
                          type="checkbox"
                          checked={tc.enabled}
                          onChange={() => handleToggleEnabled(tc.id, tc.enabled)}
                        />
                      </td>
                      <td>
                        <div style={{ fontWeight: 600 }}>{tc.name}</div>
                        <div style={{ fontSize: 11.5, color: 'var(--text-muted)' }}>{tc.description}</div>
                      </td>
                      <td><span className={`badge ${tc.test_type === 'ui' ? 'badge-info' : 'badge-violet'}`}>{tc.test_type}</span></td>
                      <td><span className={`badge ${catBadge(tc.category)}`}>{tc.category}</span></td>
                      <td className="mono" style={{ fontWeight: 700 }}>{tc.priority}</td>
                      <td><span className="badge badge-muted">{tc.source}</span></td>
                      <td style={{ textAlign: 'right' }}>
                        <div style={{ display: 'inline-flex', gap: 6 }}>
                          <button type="button" className="btn btn-ghost btn-sm" onClick={() => onRunSingle(tc.id)} title="Run test">
                            <Play size={12} />
                          </button>
                          <button type="button" className="btn btn-danger btn-sm" onClick={() => handleDeleteCase(tc.id)} title="Delete test">
                            <Trash2 size={12} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
