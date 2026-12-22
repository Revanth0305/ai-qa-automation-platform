import { Bug, ExternalLink, RotateCcw, ShieldCheck } from 'lucide-react';
import type { FaultState } from '../types';
import { resolveAssetUrl } from '../api';

interface FaultBarProps {
  faults: FaultState | null;
  onToggle: (key: keyof FaultState, value: boolean) => void;
  onReset: () => void;
  busy?: boolean;
}

const FAULT_OPTIONS: { key: keyof FaultState; label: string; desc: string }[] = [
  { key: 'broken_checkout', label: 'Broken Checkout Button', desc: 'Throws JS error & blocks order confirmation' },
  { key: 'invalid_discount', label: 'Invalid Discount Math', desc: 'SAVE10 adds +10% surcharge instead of -10%' },
  { key: 'order_500', label: 'HTTP 500 on Order', desc: 'Simulates payment gateway timeout (500)' },
  { key: 'slow_api', label: 'Slow API Latency', desc: 'Adds 1.2s delay to fail <500ms SLA checks' },
  { key: 'missing_validation', label: 'Missing Validation', desc: 'Accepts empty checkout fields silently' },
  { key: 'broken_search', label: 'Broken Search', desc: 'Search returns empty catalog results' },
];

export function FaultBar({ faults, onToggle, onReset, busy }: FaultBarProps) {
  if (!faults) return null;
  const isFaulted = faults.mode === 'faulted';

  return (
    <div className={`fault-bar ${isFaulted ? 'faulted' : ''}`}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          {isFaulted ? (
            <span className="badge badge-fail">
              <Bug size={12} /> FAULT INJECTION ACTIVE ({faults.active_faults.length})
            </span>
          ) : (
            <span className="badge badge-pass">
              <ShieldCheck size={12} /> SHOPFLOW HEALTHY MODE
            </span>
          )}
          <span style={{ fontSize: 12.5, color: 'var(--text-secondary)' }}>
            Toggle live bugs in the built-in ShopFlow target app, then re-run any suite to watch TestPilot catch them.
          </span>
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          {isFaulted && (
            <button type="button" className="btn btn-success btn-sm" onClick={onReset} disabled={busy}>
              <RotateCcw size={13} /> Reset to Healthy
            </button>
          )}
          <a
            href={resolveAssetUrl('/shopflow')}
            target="_blank"
            rel="noreferrer"
            className="btn btn-ghost btn-sm"
            style={{ textDecoration: 'none' }}
          >
            <ExternalLink size={13} /> Open ShopFlow
          </a>
        </div>
      </div>

      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
        {FAULT_OPTIONS.map((opt) => {
          const active = Boolean(faults[opt.key]);
          return (
            <button
              key={opt.key}
              type="button"
              title={opt.desc}
              disabled={busy}
              onClick={() => onToggle(opt.key, !active)}
              className={`fault-chip ${active ? 'active' : ''}`}
            >
              <span
                style={{
                  width: 7,
                  height: 7,
                  borderRadius: 999,
                  background: active ? '#f43f5e' : '#475569',
                }}
              />
              {opt.label}
            </button>
          );
        })}
      </div>
    </div>
  );
}
