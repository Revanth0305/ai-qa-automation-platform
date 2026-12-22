import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock,
  Layers,
  Play,
  ShieldAlert,
  Sparkles,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { resolveAssetUrl } from '../api';
import type { DashboardData, FaultState, TestSuite } from '../types';
import { FaultBar } from './FaultBar';

interface DashboardViewProps {
  data: DashboardData | null;
  suites: TestSuite[];
  faults: FaultState | null;
  onToggleFault: (k: keyof FaultState, v: boolean) => void;
  onResetFaults: () => void;
  onRunAll: () => void;
  onRunSuite: (suiteId: number) => void;
  onOpenGenerator: () => void;
  onZoomScreenshot: (url: string, caption: string) => void;
  busy?: boolean;
}

const TYPE_COLORS = ['#06b6d4', '#a78bfa'];

export function DashboardView({
  data,
  suites,
  faults,
  onToggleFault,
  onResetFaults,
  onRunAll,
  onRunSuite,
  onOpenGenerator,
  onZoomScreenshot,
  busy,
}: DashboardViewProps) {
  const kpis = data?.kpis;
  const uiSuite = suites.find((s) => s.suite_type === 'ui');

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">QA Control Center</h1>
          <p className="page-subtitle">
            Real-time test automation health, Playwright E2E screenshots, API SLA tracking, and fault-injection telemetry.
          </p>
        </div>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <button type="button" className="btn btn-ghost" onClick={onOpenGenerator}>
            <Sparkles size={15} /> Generate Tests
          </button>
          {uiSuite && (
            <button type="button" className="btn btn-ghost" onClick={() => onRunSuite(uiSuite.id)} disabled={busy}>
              <Play size={14} /> Run UI Suite
            </button>
          )}
          <button type="button" className="btn btn-primary" onClick={onRunAll} disabled={busy}>
            <Play size={14} /> Run All Suites
          </button>
        </div>
      </div>

      <FaultBar faults={faults} onToggle={onToggleFault} onReset={onResetFaults} busy={busy} />

      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-label">
            Total Runs <Activity size={14} color="#38bdf8" />
          </div>
          <div className="kpi-value tabular">{kpis?.total_runs ?? 0}</div>
          <div className="kpi-hint">{kpis?.total_cases ?? 0} total executable tests</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">
            Pass Rate <CheckCircle2 size={14} color="#10b981" />
          </div>
          <div
            className="kpi-value tabular"
            style={{ color: (kpis?.pass_rate ?? 0) >= 85 ? '#34d399' : '#fb7185' }}
          >
            {(kpis?.pass_rate ?? 0).toFixed(1)}%
          </div>
          <div className="kpi-hint">Across recent executions</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">
            Failed Today <ShieldAlert size={14} color="#f43f5e" />
          </div>
          <div className="kpi-value tabular" style={{ color: (kpis?.failed_today ?? 0) > 0 ? '#fb7185' : '#f1f5f9' }}>
            {kpis?.failed_today ?? 0}
          </div>
          <div className="kpi-hint">UI + API assertion failures</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">
            Avg Execution <Clock size={14} color="#38bdf8" />
          </div>
          <div className="kpi-value tabular">{Math.round(kpis?.avg_duration_ms ?? 0)} ms</div>
          <div className="kpi-hint">Per suite run duration</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">
            Flaky Tests <AlertTriangle size={14} color="#f59e0b" />
          </div>
          <div className="kpi-value tabular" style={{ color: (kpis?.flaky_count ?? 0) > 0 ? '#fbbf24' : '#f1f5f9' }}>
            {kpis?.flaky_count ?? 0}
          </div>
          <div className="kpi-hint">Passed &amp; failed in history</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">
            Coverage Mix <Layers size={14} color="#a78bfa" />
          </div>
          <div className="kpi-value tabular" style={{ fontSize: 22 }}>
            {kpis?.ui_cases ?? 0} UI · {kpis?.api_cases ?? 0} API
          </div>
          <div className="kpi-hint">Engine: {data?.llm_provider === 'rules' ? 'Rules Offline' : data?.llm_provider}</div>
        </div>
      </div>

      <div className="grid-2" style={{ marginBottom: 16 }}>
        <div className="card">
          <div className="section-title">
            <span>Pass / Fail Trend Across Runs</span>
            <span className="badge badge-info">Last 12 Runs</span>
          </div>
          <div style={{ width: '100%', height: 240 }}>
            <ResponsiveContainer>
              <BarChart data={data?.run_trend || []}>
                <CartesianGrid stroke="rgba(148,163,184,0.1)" strokeDasharray="3 3" />
                <XAxis dataKey="run" stroke="#94a3b8" fontSize={12} />
                <YAxis stroke="#94a3b8" fontSize={12} allowDecimals={false} />
                <Tooltip
                  contentStyle={{ background: '#0b1222', border: '1px solid rgba(148,163,184,0.25)', borderRadius: 8 }}
                />
                <Legend />
                <Bar dataKey="passed" stackId="a" fill="#10b981" name="Passed" radius={[0, 0, 0, 0]} />
                <Bar dataKey="failed" stackId="a" fill="#f43f5e" name="Failed" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card">
          <div className="section-title">
            <span>Latest Run Duration Breakdown (ms)</span>
            <span className="badge badge-muted">SLA View</span>
          </div>
          <div style={{ width: '100%', height: 240 }}>
            <ResponsiveContainer>
              <BarChart data={data?.duration_breakdown || []} layout="vertical" margin={{ left: 10, right: 16 }}>
                <CartesianGrid stroke="rgba(148,163,184,0.1)" strokeDasharray="3 3" />
                <XAxis type="number" stroke="#94a3b8" fontSize={11} />
                <YAxis type="category" dataKey="name" stroke="#94a3b8" fontSize={10.5} width={135} />
                <Tooltip
                  contentStyle={{ background: '#0b1222', border: '1px solid rgba(148,163,184,0.25)', borderRadius: 8 }}
                />
                <Bar dataKey="duration_ms" name="Duration (ms)" radius={[0, 4, 4, 0]}>
                  {(data?.duration_breakdown || []).map((entry, idx) => (
                    <Cell key={idx} fill={entry.status === 'passed' ? '#06b6d4' : '#f43f5e'} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="grid-3" style={{ marginBottom: 16 }}>
        <div className="card">
          <div className="section-title">Coverage by Type</div>
          <div style={{ width: '100%', height: 200 }}>
            <ResponsiveContainer>
              <PieChart>
                <Pie
                  data={data?.coverage_by_type || []}
                  dataKey="value"
                  nameKey="name"
                  cx="50%"
                  cy="50%"
                  innerRadius={48}
                  outerRadius={74}
                  paddingAngle={4}
                >
                  {(data?.coverage_by_type || []).map((_, idx) => (
                    <Cell key={idx} fill={TYPE_COLORS[idx % TYPE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={{ background: '#0b1222', border: '1px solid rgba(148,163,184,0.25)', borderRadius: 8 }}
                />
                <Legend />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card">
          <div className="section-title">Failures by Priority</div>
          <div style={{ width: '100%', height: 200 }}>
            <ResponsiveContainer>
              <BarChart data={data?.failures_by_priority || []}>
                <CartesianGrid stroke="rgba(148,163,184,0.1)" strokeDasharray="3 3" />
                <XAxis dataKey="priority" stroke="#94a3b8" fontSize={12} />
                <YAxis stroke="#94a3b8" fontSize={12} allowDecimals={false} />
                <Tooltip
                  contentStyle={{ background: '#0b1222', border: '1px solid rgba(148,163,184,0.25)', borderRadius: 8 }}
                />
                <Bar dataKey="failures" fill="#f43f5e" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card">
          <div className="section-title">Coverage by Category</div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12, marginTop: 8 }}>
            {(data?.coverage_by_category || []).map((c) => {
              const total = Math.max(1, kpis?.total_cases ?? 1);
              const pct = Math.round((c.value / total) * 100);
              return (
                <div key={c.name}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12.5, marginBottom: 4 }}>
                    <span>{c.name}</span>
                    <span className="mono" style={{ color: 'var(--text-secondary)' }}>
                      {c.value} ({pct}%)
                    </span>
                  </div>
                  <div style={{ height: 7, background: '#0a1221', borderRadius: 999, overflow: 'hidden' }}>
                    <div
                      style={{
                        width: `${pct}%`,
                        height: '100%',
                        background:
                          c.name === 'Security'
                            ? '#f59e0b'
                            : c.name === 'Negative'
                            ? '#f43f5e'
                            : c.name === 'Boundary'
                            ? '#a78bfa'
                            : '#10b981',
                      }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="section-title">
            <span>Flaky Tests Detected</span>
            <span className="badge badge-warn">{data?.flaky_tests.length ?? 0} flagged</span>
          </div>
          {!data?.flaky_tests.length ? (
            <p style={{ fontSize: 13, color: 'var(--text-secondary)' }}>
              No flaky tests yet. Toggle a ShopFlow fault and re-run a suite to see automatic flakiness detection in action.
            </p>
          ) : (
            <table className="table">
              <thead>
                <tr>
                  <th>Test</th>
                  <th>Type</th>
                  <th>Pass / Fail</th>
                  <th>Flake Rate</th>
                </tr>
              </thead>
              <tbody>
                {data.flaky_tests.map((f) => (
                  <tr key={f.test_name}>
                    <td style={{ fontWeight: 500 }}>{f.test_name}</td>
                    <td>
                      <span className="badge badge-muted">{f.test_type}</span>
                    </td>
                    <td className="mono">
                      <span style={{ color: '#34d399' }}>{f.passed}</span> /{' '}
                      <span style={{ color: '#fb7185' }}>{f.failed}</span>
                    </td>
                    <td>
                      <span className="badge badge-warn">{f.flake_rate}%</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        <div className="card">
          <div className="section-title">
            <span>Recent Failures</span>
            <span className="badge badge-fail">{data?.recent_failures.length ?? 0}</span>
          </div>
          {!data?.recent_failures.length ? (
            <p style={{ fontSize: 13, color: 'var(--text-secondary)' }}>
              All clear! Zero failures recorded. Inject a bug in ShopFlow above to capture real failure screenshots.
            </p>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              {data.recent_failures.slice(0, 5).map((r) => (
                <div
                  key={r.id}
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    gap: 12,
                    padding: '10px 12px',
                    borderRadius: 10,
                    background: 'rgba(244,63,94,0.08)',
                    border: '1px solid rgba(244,63,94,0.22)',
                  }}
                >
                  <div style={{ minWidth: 0 }}>
                    <div style={{ fontSize: 13, fontWeight: 600 }}>{r.test_name}</div>
                    <div style={{ fontSize: 11.5, color: '#fda4af', marginTop: 2, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {r.error_message}
                    </div>
                  </div>
                  {r.screenshot_url && (
                    <img
                      src={resolveAssetUrl(r.screenshot_url)}
                      alt="Failure screenshot"
                      onClick={() => onZoomScreenshot(resolveAssetUrl(r.screenshot_url), `${r.test_name} — ${r.error_message}`)}
                      style={{ width: 64, height: 42, objectFit: 'cover', borderRadius: 6, border: '1px solid rgba(244,63,94,0.5)', cursor: 'zoom-in', flexShrink: 0 }}
                    />
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
