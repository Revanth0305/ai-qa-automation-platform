import { useCallback, useEffect, useState } from 'react';
import {
  Bug,
  ExternalLink,
  FileBarChart2,
  FolderKanban,
  LayoutDashboard,
  PlayCircle,
  Sparkles,
  Zap,
} from 'lucide-react';
import { api, resolveAssetUrl } from './api';
import { DashboardView } from './components/DashboardView';
import { GeneratorView } from './components/GeneratorView';
import { Lightbox } from './components/Lightbox';
import { ReportsView } from './components/ReportsView';
import { RunsView } from './components/RunsView';
import { SuitesView } from './components/SuitesView';
import { TriageView } from './components/TriageView';
import type { DashboardData, FaultState, TestRun, TestSuite } from './types';

type Tab = 'dashboard' | 'generator' | 'suites' | 'runs' | 'triage' | 'reports';

export default function App() {
  const [tab, setTab] = useState<Tab>('dashboard');
  const [dashboard, setDashboard] = useState<DashboardData | null>(null);
  const [suites, setSuites] = useState<TestSuite[]>([]);
  const [runs, setRuns] = useState<TestRun[]>([]);
  const [faults, setFaults] = useState<FaultState | null>(null);
  const [selectedSuiteId, setSelectedSuiteId] = useState<number | null>(null);
  const [selectedRunId, setSelectedRunId] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const [lightbox, setLightbox] = useState<{ src: string; caption: string } | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  const showToast = useCallback((msg: string) => {
    setToast(msg);
    window.setTimeout(() => setToast((cur) => (cur === msg ? null : cur)), 3400);
  }, []);

  const refreshAll = useCallback(async () => {
    try {
      const [d, s, r, f] = await Promise.all([api.dashboard(), api.suites(), api.runs(), api.faults()]);
      setDashboard(d);
      setSuites(s);
      setRuns(r);
      setFaults(f);
      setLoadError(null);
      setSelectedSuiteId((prev) => prev ?? s[0]?.id ?? null);
      setSelectedRunId((prev) => prev ?? r[0]?.id ?? null);
    } catch (err) {
      setLoadError((err as Error).message || 'Could not reach TestPilot QA API.');
    }
  }, []);

  useEffect(() => {
    refreshAll();
  }, [refreshAll]);

  const handleToggleFault = async (key: keyof FaultState, value: boolean) => {
    setBusy(true);
    try {
      const next = await api.updateFaults({ [key]: value });
      setFaults(next);
      showToast(value ? `Injected fault: ${key}` : `Cleared fault: ${key}`);
      await refreshAll();
    } catch (err) {
      showToast((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const handleResetFaults = async () => {
    setBusy(true);
    try {
      const next = await api.resetFaults();
      setFaults(next);
      showToast('ShopFlow reset to Healthy Mode.');
      await refreshAll();
    } finally {
      setBusy(false);
    }
  };

  const triggerSuiteRun = async (suiteId?: number) => {
    setBusy(true);
    try {
      const run = await api.triggerRun({ suite_id: suiteId, async_mode: true });
      setSelectedRunId(run.id);
      setTab('runs');
      showToast(`Started Run #${run.id}: ${run.suite_name}`);
      await refreshAll();
    } catch (err) {
      showToast(`Run failed to start: ${(err as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  const triggerSingleRun = async (caseId: number) => {
    setBusy(true);
    try {
      const run = await api.triggerRun({ test_case_id: caseId, async_mode: true });
      setSelectedRunId(run.id);
      setTab('runs');
      showToast(`Started single-test Run #${run.id}`);
      await refreshAll();
    } catch (err) {
      showToast((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const failCount = dashboard?.kpis.failed_today ?? 0;

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon">
            <Zap size={18} />
          </div>
          <div>
            <div className="brand-title">TestPilot QA</div>
            <div className="brand-sub">AI QA Automation Workbench</div>
          </div>
        </div>

        <nav className="nav-list" aria-label="Main navigation">
          <button
            type="button"
            className={`nav-item ${tab === 'dashboard' ? 'active' : ''}`}
            onClick={() => setTab('dashboard')}
          >
            <LayoutDashboard size={16} /> Dashboard
          </button>
          <button
            type="button"
            className={`nav-item ${tab === 'generator' ? 'active' : ''}`}
            onClick={() => setTab('generator')}
          >
            <Sparkles size={16} /> AI Generator
          </button>
          <button
            type="button"
            className={`nav-item ${tab === 'suites' ? 'active' : ''}`}
            onClick={() => setTab('suites')}
          >
            <FolderKanban size={16} /> Test Suites
          </button>
          <button
            type="button"
            className={`nav-item ${tab === 'runs' ? 'active' : ''}`}
            onClick={() => setTab('runs')}
          >
            <PlayCircle size={16} /> Live Runs
          </button>
          <button
            type="button"
            className={`nav-item ${tab === 'triage' ? 'active' : ''}`}
            onClick={() => setTab('triage')}
          >
            <Bug size={16} /> Failure Triage
            {failCount > 0 && <span className="nav-badge">{failCount}</span>}
          </button>
          <button
            type="button"
            className={`nav-item ${tab === 'reports' ? 'active' : ''}`}
            onClick={() => setTab('reports')}
          >
            <FileBarChart2 size={16} /> Reports &amp; CI/CD
          </button>
        </nav>

        <div className="sidebar-footer">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 12 }}>
            <span style={{ color: 'var(--text-muted)' }}>Target App</span>
            <span className={`badge ${faults?.mode === 'faulted' ? 'badge-fail' : 'badge-pass'}`}>
              {faults?.mode === 'faulted' ? 'FAULTED' : 'HEALTHY'}
            </span>
          </div>
          <a
            href={resolveAssetUrl('/shopflow')}
            target="_blank"
            rel="noreferrer"
            className="btn btn-ghost btn-sm"
            style={{ textDecoration: 'none', width: '100%' }}
          >
            <ExternalLink size={13} /> Open ShopFlow Demo
          </a>
        </div>
      </aside>

      <main className="main-area">
        {loadError && (
          <div
            className="panel"
            style={{
              marginBottom: 16,
              borderColor: 'rgba(244,63,94,0.5)',
              color: '#fda4af',
              fontSize: 13,
            }}
          >
            Backend connection notice: {loadError}. Make sure FastAPI is running on port 8000 (or set VITE_API_URL).
          </div>
        )}

        {tab === 'dashboard' && (
          <DashboardView
            data={dashboard}
            suites={suites}
            faults={faults}
            onToggleFault={handleToggleFault}
            onResetFaults={handleResetFaults}
            onRunAll={() => triggerSuiteRun(undefined)}
            onRunSuite={(id) => triggerSuiteRun(id)}
            onOpenGenerator={() => setTab('generator')}
            onZoomScreenshot={(src, caption) => setLightbox({ src, caption })}
            busy={busy}
          />
        )}

        {tab === 'generator' && (
          <GeneratorView
            suites={suites}
            onSaved={async (suiteId) => {
              await refreshAll();
              setSelectedSuiteId(suiteId);
              setTab('suites');
            }}
            onToast={showToast}
          />
        )}

        {tab === 'suites' && (
          <SuitesView
            suites={suites}
            selectedSuiteId={selectedSuiteId}
            onSelectSuite={setSelectedSuiteId}
            onRefresh={refreshAll}
            onRunSuite={(id) => triggerSuiteRun(id)}
            onRunSingle={triggerSingleRun}
            onToast={showToast}
          />
        )}

        {tab === 'runs' && (
          <RunsView
            runs={runs}
            selectedRunId={selectedRunId}
            onSelectRun={setSelectedRunId}
            onZoomScreenshot={(src, caption) => setLightbox({ src, caption })}
            onRunsUpdated={refreshAll}
          />
        )}

        {tab === 'triage' && (
          <TriageView
            onZoomScreenshot={(src, caption) => setLightbox({ src, caption })}
            onToast={showToast}
          />
        )}

        {tab === 'reports' && <ReportsView runs={runs} suites={suites} onToast={showToast} />}
      </main>

      <Lightbox src={lightbox?.src ?? null} caption={lightbox?.caption} onClose={() => setLightbox(null)} />
      {toast && <div className="toast">{toast}</div>}
    </div>
  );
}
