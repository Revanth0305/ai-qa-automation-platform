import { useEffect, useState } from 'react';
import { Copy, Download, FileCode, FileJson, FileSpreadsheet, FileText } from 'lucide-react';
import { API_BASE, api } from '../api';
import type { TestRun, TestSuite } from '../types';

interface ReportsViewProps {
  runs: TestRun[];
  suites: TestSuite[];
  onToast: (msg: string) => void;
}

export function ReportsView({ runs, suites, onToast }: ReportsViewProps) {
  const [selectedRunId, setSelectedRunId] = useState<number>(runs[0]?.id ?? 0);
  const [selectedSuiteId, setSelectedSuiteId] = useState<number>(suites[0]?.id ?? 0);
  const [ghaYaml, setGhaYaml] = useState('');
  const [pytestCode, setPytestCode] = useState('');

  useEffect(() => {
    if (!selectedRunId && runs[0]) setSelectedRunId(runs[0].id);
  }, [runs]);

  useEffect(() => {
    if (!selectedSuiteId && suites[0]) setSelectedSuiteId(suites[0].id);
  }, [suites]);

  useEffect(() => {
    if (!selectedSuiteId) return;
    api.exportGithubActions(selectedSuiteId).then(setGhaYaml).catch(() => {});
    api.exportPytest(selectedSuiteId).then(setPytestCode).catch(() => {});
  }, [selectedSuiteId]);

  const copyText = async (text: string, label: string) => {
    try {
      await navigator.clipboard.writeText(text);
      onToast(`Copied ${label} to clipboard.`);
    } catch {
      onToast(`Select and copy ${label} manually.`);
    }
  };

  const runId = selectedRunId || runs[0]?.id;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Execution Reports &amp; CI/CD Exports</h1>
          <p className="page-subtitle">
            Download standalone HTML reports with embedded screenshots, JUnit XML for CI pipelines, JSON/CSV, and ready-to-paste GitHub Actions workflows.
          </p>
        </div>
      </div>

      <div className="card" style={{ marginBottom: 18 }}>
        <div className="section-title">
          <span>Downloadable Run Reports</span>
          <select
            className="select"
            style={{ width: 280 }}
            value={runId || ''}
            onChange={(e) => setSelectedRunId(Number(e.target.value))}
          >
            {runs.map((r) => (
              <option key={r.id} value={r.id}>
                Run #{r.id} — {r.suite_name} ({r.status.toUpperCase()})
              </option>
            ))}
          </select>
        </div>

        <div className="grid-2" style={{ gap: 12 }}>
          <a
            href={runId ? `${API_BASE}/api/reports/${runId}/html` : '#'}
            target="_blank"
            rel="noreferrer"
            className="panel"
            style={{ textDecoration: 'none', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}
          >
            <div>
              <div style={{ fontWeight: 700, display: 'flex', alignItems: 'center', gap: 8 }}>
                <FileText size={16} color="#06b6d4" /> Standalone HTML Report
              </div>
              <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 3 }}>
                Includes pass/fail KPIs, step timelines &amp; embedded base64 failure screenshots.
              </div>
            </div>
            <Download size={16} color="#38bdf8" />
          </a>

          <a
            href={runId ? `${API_BASE}/api/reports/${runId}/junit` : '#'}
            target="_blank"
            rel="noreferrer"
            className="panel"
            style={{ textDecoration: 'none', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}
          >
            <div>
              <div style={{ fontWeight: 700, display: 'flex', alignItems: 'center', gap: 8 }}>
                <FileCode size={16} color="#10b981" /> JUnit XML (CI/CD Standard)
              </div>
              <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 3 }}>
                Plug straight into GitHub Actions, Jenkins, or GitLab test reporters.
              </div>
            </div>
            <Download size={16} color="#34d399" />
          </a>

          <a
            href={runId ? `${API_BASE}/api/reports/${runId}/json` : '#'}
            target="_blank"
            rel="noreferrer"
            className="panel"
            style={{ textDecoration: 'none', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}
          >
            <div>
              <div style={{ fontWeight: 700, display: 'flex', alignItems: 'center', gap: 8 }}>
                <FileJson size={16} color="#a78bfa" /> JSON Export
              </div>
              <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 3 }}>
                Complete run metadata, steps, assertions &amp; triage notes.
              </div>
            </div>
            <Download size={16} color="#c4b5fd" />
          </a>

          <a
            href={runId ? `${API_BASE}/api/reports/${runId}/csv` : '#'}
            target="_blank"
            rel="noreferrer"
            className="panel"
            style={{ textDecoration: 'none', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}
          >
            <div>
              <div style={{ fontWeight: 700, display: 'flex', alignItems: 'center', gap: 8 }}>
                <FileSpreadsheet size={16} color="#f59e0b" /> CSV Spreadsheet
              </div>
              <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 3 }}>
                Row-per-test summary for Excel, Sheets, or stakeholder metrics.
              </div>
            </div>
            <Download size={16} color="#fbbf24" />
          </a>
        </div>
      </div>

      <div className="card">
        <div className="section-title">
          <span>CI/CD Pipeline Snippets</span>
          <select
            className="select"
            style={{ width: 280 }}
            value={selectedSuiteId || ''}
            onChange={(e) => setSelectedSuiteId(Number(e.target.value))}
          >
            {suites.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
        </div>

        <div className="grid-2">
          <div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
              <span className="badge badge-info">GitHub Actions (.github/workflows/testpilot.yml)</span>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => copyText(ghaYaml, 'GitHub Actions YAML')}>
                <Copy size={12} /> Copy
              </button>
            </div>
            <pre className="code-block" style={{ maxHeight: 380 }}>{ghaYaml}</pre>
          </div>
          <div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
              <span className="badge badge-violet">Pytest Executable Snippet</span>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => copyText(pytestCode, 'Pytest snippet')}>
                <Copy size={12} /> Copy
              </button>
            </div>
            <pre className="code-block" style={{ maxHeight: 380 }}>{pytestCode}</pre>
          </div>
        </div>
      </div>
    </div>
  );
}
