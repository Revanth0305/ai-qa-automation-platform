import { useEffect, useState } from 'react';
import { Camera, Check, Filter } from 'lucide-react';
import { api, resolveAssetUrl } from '../api';
import type { TestResult, TriageStatus } from '../types';

interface TriageViewProps {
  onZoomScreenshot: (url: string, caption: string) => void;
  onToast: (msg: string) => void;
}

export function TriageView({ onZoomScreenshot, onToast }: TriageViewProps) {
  const [failures, setFailures] = useState<TestResult[]>([]);
  const [statusFilter, setStatusFilter] = useState('');
  const [typeFilter, setTypeFilter] = useState('');
  const [notes, setNotes] = useState<Record<number, string>>({});

  const load = async () => {
    const rows = await api.failures(statusFilter || undefined, typeFilter || undefined);
    setFailures(rows);
    const map: Record<number, string> = {};
    rows.forEach((r) => (map[r.id] = r.triage_notes || ''));
    setNotes(map);
  };

  useEffect(() => {
    load().catch(() => {});
  }, [statusFilter, typeFilter]);

  const handleSave = async (item: TestResult, newStatus: TriageStatus) => {
    try {
      await api.updateTriage(item.id, newStatus, notes[item.id] ?? '');
      onToast(`Marked "${item.test_name}" as ${newStatus.toUpperCase()}.`);
      await load();
    } catch (err) {
      onToast((err as Error).message);
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Failure Triage Queue</h1>
          <p className="page-subtitle">Inspect failed steps and Playwright screenshots, then classify root cause (BUG / FLAKY / ENV / RESOLVED).</p>
        </div>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
          <Filter size={14} color="#94a3b8" />
          <select className="select" style={{ width: 150 }} value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="">All Statuses</option>
            <option value="open">Open</option>
            <option value="bug">Confirmed Bug</option>
            <option value="flaky">Flaky</option>
            <option value="env">Environment</option>
            <option value="resolved">Resolved</option>
          </select>
          <select className="select" style={{ width: 120 }} value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}>
            <option value="">UI + API</option>
            <option value="ui">UI Only</option>
            <option value="api">API Only</option>
          </select>
        </div>
      </div>

      {!failures.length ? (
        <div className="card" style={{ color: 'var(--text-secondary)' }}>
          No matching failures found. Inject a fault in ShopFlow on the Dashboard and re-run a suite to triage live bugs.
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          {failures.map((f) => {
            const shotUrl = resolveAssetUrl(f.screenshot_url);
            return (
              <div key={f.id} className="card" style={{ display: 'grid', gridTemplateColumns: shotUrl ? '1.5fr 280px' : '1fr', gap: 16 }}>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                    <span className="badge badge-fail">{f.status}</span>
                    <span className="badge badge-muted">{f.test_type}</span>
                    <span className="badge badge-info">{f.priority}</span>
                    <span className="badge badge-warn">Triage: {f.triage_status}</span>
                    <strong style={{ fontSize: 15 }}>{f.test_name}</strong>
                    <span className="mono" style={{ fontSize: 11.5, color: 'var(--text-muted)', marginLeft: 'auto' }}>
                      Run #{f.run_id}
                    </span>
                  </div>
                  <div className="code-block" style={{ color: '#fda4af', whiteSpace: 'pre-wrap' }}>
                    {f.error_message || 'Assertion failed'}
                  </div>
                  <input
                    className="input"
                    placeholder="Add root-cause investigation note..."
                    value={notes[f.id] ?? ''}
                    onChange={(e) => setNotes((p) => ({ ...p, [f.id]: e.target.value }))}
                  />
                  <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                    {(['bug', 'flaky', 'env', 'resolved'] as TriageStatus[]).map((st) => (
                      <button
                        key={st}
                        type="button"
                        className={`btn btn-sm ${f.triage_status === st ? 'btn-primary' : 'btn-ghost'}`}
                        onClick={() => handleSave(f, st)}
                      >
                        <Check size={12} /> {st.toUpperCase()}
                      </button>
                    ))}
                  </div>
                </div>
                {shotUrl && (
                  <div>
                    <div style={{ fontSize: 11, fontWeight: 700, color: '#fb7185', marginBottom: 6 }}>
                      <Camera size={12} style={{ verticalAlign: 'middle' }} /> FAILURE SCREENSHOT
                    </div>
                    <img
                      src={shotUrl}
                      alt={f.test_name}
                      className="screenshot-thumb"
                      onClick={() => onZoomScreenshot(shotUrl, `${f.test_name} — ${f.error_message}`)}
                    />
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
