import { useState } from 'react';
import { Check, Save, Sparkles, Wand2 } from 'lucide-react';
import { api } from '../api';
import type { GeneratedDraft, Priority, TestSuite } from '../types';

interface GeneratorViewProps {
  suites: TestSuite[];
  onSaved: (suiteId: number, count: number) => void;
  onToast: (msg: string) => void;
}

const SAMPLE_TEMPLATES = {
  user_story: {
    title: 'Checkout & Promo Coupon Flow',
    content: `As a logged-in ShopFlow shopper, I want to apply a promo code (SAVE10 for 10% off) during checkout and submit my order securely.

Acceptance Criteria:
- Valid login redirects to checkout and returns a Bearer token.
- Applying SAVE10 deducts exactly 10% from the cart subtotal.
- Invalid coupon codes return HTTP 400 with a clear error message.
- Submitting empty shipping fields is rejected with validation feedback.
- Unauthenticated API requests to /shopflow/api/orders return HTTP 401.
- Script/XSS payloads in customer name must be rejected.`,
  },
  spec: {
    title: 'Catalog Search & Filtering',
    content: `Feature: Product Catalog Search
- Shoppers search products by keyword ("keyboard", "monitor", "dock").
- API endpoint GET /shopflow/api/products?q=... must respond under 500ms.
- Unmatched search queries return empty list with HTTP 200.
- UI renders matching product cards with prices and Add to Cart buttons.`,
  },
  openapi: {
    title: 'ShopFlow Orders OpenAPI 3.0',
    content: JSON.stringify(
      {
        openapi: '3.0.3',
        info: { title: 'ShopFlow Orders API', version: '1.0.0' },
        paths: {
          '/shopflow/api/products': {
            get: {
              summary: 'List products',
              responses: { '200': { description: 'OK' } },
            },
          },
          '/shopflow/api/orders': {
            post: {
              summary: 'Create order',
              security: [{ bearerAuth: [] }],
              requestBody: {
                content: {
                  'application/json': {
                    schema: {
                      type: 'object',
                      properties: {
                        customer_name: { type: 'string', example: 'Avery Chen' },
                        customer_email: { type: 'string', example: 'demo@shopflow.io' },
                        shipping_address: { type: 'string', example: '742 Evergreen Terrace' },
                      },
                    },
                  },
                },
              },
              responses: { '201': { description: 'Created' } },
            },
          },
        },
      },
      null,
      2
    ),
  },
};

export function GeneratorView({ suites, onSaved, onToast }: GeneratorViewProps) {
  const [inputType, setInputType] = useState<'user_story' | 'spec' | 'openapi'>('user_story');
  const [title, setTitle] = useState(SAMPLE_TEMPLATES.user_story.title);
  const [content, setContent] = useState(SAMPLE_TEMPLATES.user_story.content);
  const [targetType, setTargetType] = useState<'auto' | 'ui' | 'api'>('auto');
  const [useLlm, setUseLlm] = useState(true);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [drafts, setDrafts] = useState<GeneratedDraft[]>([]);
  const [selected, setSelected] = useState<Record<number, boolean>>({});
  const [meta, setMeta] = useState<{ provider: string; model: string; warnings: string[] } | null>(null);
  const [targetSuiteId, setTargetSuiteId] = useState<number>(suites[0]?.id ?? 0);

  const loadTemplate = (kind: 'user_story' | 'spec' | 'openapi') => {
    setInputType(kind);
    setTitle(SAMPLE_TEMPLATES[kind].title);
    setContent(SAMPLE_TEMPLATES[kind].content);
  };

  const handleGenerate = async () => {
    if (!content.trim()) return;
    setLoading(true);
    try {
      const res = await api.generate({ input_type: inputType, title, content, target_type: targetType, use_llm: useLlm });
      setDrafts(res.cases);
      setMeta({ provider: res.provider, model: res.model_used, warnings: res.warnings });
      const initSel: Record<number, boolean> = {};
      res.cases.forEach((_, idx) => (initSel[idx] = true));
      setSelected(initSel);
      if (!targetSuiteId && suites[0]) setTargetSuiteId(suites[0].id);
      onToast(`Generated ${res.cases.length} structured test cases via ${res.provider}.`);
    } catch (err) {
      onToast(`Generation failed: ${(err as Error).message}`);
    } finally {
      setLoading(false);
    }
  };

  const updateDraft = (idx: number, patch: Partial<GeneratedDraft>) => {
    setDrafts((prev) => prev.map((d, i) => (i === idx ? { ...d, ...patch } : d)));
  };

  const handleSave = async () => {
    const suiteId = targetSuiteId || suites[0]?.id;
    if (!suiteId) {
      onToast('Create a test suite first.');
      return;
    }
    const chosen = drafts.filter((_, idx) => selected[idx]);
    if (!chosen.length) {
      onToast('Select at least one test case to save.');
      return;
    }
    setSaving(true);
    try {
      await api.bulkSaveCases(suiteId, chosen);
      onSaved(suiteId, chosen.length);
      onToast(`Saved ${chosen.length} test cases to suite.`);
    } catch (err) {
      onToast(`Save failed: ${(err as Error).message}`);
    } finally {
      setSaving(false);
    }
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
          <h1 className="page-title">AI Requirement → Test Case Generator</h1>
          <p className="page-subtitle">
            Paste a user story, feature spec, or OpenAPI JSON to synthesize categorized positive, negative, boundary &amp; security tests.
          </p>
        </div>
        <span className="badge badge-violet">
          <Sparkles size={12} /> Offline Rules + Optional Gemini / OpenAI Hook
        </span>
      </div>

      <div className="card" style={{ marginBottom: 18 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 10, marginBottom: 14 }}>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <button
              type="button"
              className={`btn btn-sm ${inputType === 'user_story' ? 'btn-primary' : 'btn-ghost'}`}
              onClick={() => loadTemplate('user_story')}
            >
              User Story Sample
            </button>
            <button
              type="button"
              className={`btn btn-sm ${inputType === 'spec' ? 'btn-primary' : 'btn-ghost'}`}
              onClick={() => loadTemplate('spec')}
            >
              Feature Spec Sample
            </button>
            <button
              type="button"
              className={`btn btn-sm ${inputType === 'openapi' ? 'btn-primary' : 'btn-ghost'}`}
              onClick={() => loadTemplate('openapi')}
            >
              OpenAPI JSON Sample
            </button>
          </div>
          <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12.5, color: 'var(--text-secondary)', cursor: 'pointer' }}>
            <input type="checkbox" checked={useLlm} onChange={(e) => setUseLlm(e.target.checked)} />
            Use LLM if API key configured
          </label>
        </div>

        <div className="grid-2" style={{ marginBottom: 12 }}>
          <div>
            <label className="label" htmlFor="gen-title">Feature / Spec Title</label>
            <input id="gen-title" className="input" value={title} onChange={(e) => setTitle(e.target.value)} />
          </div>
          <div>
            <label className="label" htmlFor="gen-target">Preferred Test Type</label>
            <select
              id="gen-target"
              className="select"
              value={targetType}
              onChange={(e) => setTargetType(e.target.value as 'auto' | 'ui' | 'api')}
            >
              <option value="auto">Auto-detect (UI + API)</option>
              <option value="ui">Playwright UI Only</option>
              <option value="api">httpx API Only</option>
            </select>
          </div>
        </div>

        <label className="label" htmlFor="gen-content">Requirement, Acceptance Criteria, or OpenAPI JSON</label>
        <textarea
          id="gen-content"
          className="textarea mono"
          style={{ minHeight: 165, fontSize: 12.5 }}
          value={content}
          onChange={(e) => setContent(e.target.value)}
        />

        <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 12 }}>
          <button type="button" className="btn btn-primary" onClick={handleGenerate} disabled={loading}>
            <Wand2 size={15} /> {loading ? 'Analyzing Spec...' : 'Generate Structured Test Cases'}
          </button>
        </div>
      </div>

      {drafts.length > 0 && (
        <div className="card">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12, marginBottom: 14 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <h2 style={{ fontSize: 16, fontWeight: 700 }}>
                Generated Drafts ({drafts.filter((_, i) => selected[i]).length}/{drafts.length} selected)
              </h2>
              {meta && (
                <span className="badge badge-info">
                  {meta.provider} · {meta.model}
                </span>
              )}
            </div>
            <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
              <select
                className="select"
                style={{ width: 240 }}
                value={targetSuiteId || suites[0]?.id || ''}
                onChange={(e) => setTargetSuiteId(Number(e.target.value))}
              >
                {suites.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
              <button type="button" className="btn btn-success" onClick={handleSave} disabled={saving}>
                <Save size={14} /> {saving ? 'Saving...' : 'Save Selected to Suite'}
              </button>
            </div>
          </div>

          {meta?.warnings?.map((w, i) => (
            <div key={i} className="badge badge-warn" style={{ marginBottom: 10, padding: '6px 10px' }}>
              {w}
            </div>
          ))}

          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            {drafts.map((d, idx) => (
              <div
                key={idx}
                className="panel"
                style={{
                  borderColor: selected[idx] ? 'rgba(6,182,212,0.4)' : 'var(--border)',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 10,
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
                  <input
                    type="checkbox"
                    checked={Boolean(selected[idx])}
                    onChange={(e) => setSelected((prev) => ({ ...prev, [idx]: e.target.checked }))}
                  />
                  <span className={`badge ${catBadge(d.category)}`}>{d.category}</span>
                  <span className="badge badge-muted">{d.test_type.toUpperCase()}</span>
                  <select
                    className="select"
                    style={{ width: 78, padding: '4px 8px', fontSize: 12 }}
                    value={d.priority}
                    onChange={(e) => updateDraft(idx, { priority: e.target.value as Priority })}
                  >
                    <option value="P0">P0</option>
                    <option value="P1">P1</option>
                    <option value="P2">P2</option>
                  </select>
                  <input
                    className="input"
                    style={{ flex: 1, minWidth: 220, fontWeight: 600 }}
                    value={d.name}
                    onChange={(e) => updateDraft(idx, { name: e.target.value })}
                  />
                </div>
                <input
                  className="input"
                  style={{ fontSize: 12.5, color: 'var(--text-secondary)' }}
                  value={d.description}
                  onChange={(e) => updateDraft(idx, { description: e.target.value })}
                />
                {d.rationale && (
                  <div style={{ fontSize: 12, color: 'var(--text-muted)', display: 'flex', alignItems: 'center', gap: 6 }}>
                    <Check size={12} color="#10b981" /> {d.rationale}
                  </div>
                )}
                <pre className="code-block" style={{ maxHeight: 150 }}>
                  {JSON.stringify(d.config, null, 2)}
                </pre>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
