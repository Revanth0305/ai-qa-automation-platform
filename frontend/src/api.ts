import type {
  DashboardData,
  FaultState,
  GeneratedDraft,
  GenerateResponse,
  TestCase,
  TestResult,
  TestRun,
  TestSuite,
  TriageStatus,
} from './types';

export const API_BASE = (import.meta.env.VITE_API_URL || '').replace(/\/+$/, '');

export function resolveAssetUrl(path: string | null | undefined): string {
  if (!path) return '';
  if (path.startsWith('http://') || path.startsWith('https://')) return path;
  return `${API_BASE}${path}`;
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
    ...init,
  });
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      msg = data.detail || data.error || msg;
    } catch {
      // ignore parse error
    }
    throw new Error(msg);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

async function reqText(path: string): Promise<string> {
  const res = await fetch(`${API_BASE}${path}`);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.text();
}

export const api = {
  health: () => req<{ status: string; llm_provider: string; playwright_installed: boolean }>('/api/health'),
  dashboard: () => req<DashboardData>('/api/dashboard'),

  faults: () => req<FaultState>('/api/shopflow/faults'),
  updateFaults: (patch: Partial<FaultState>) =>
    req<FaultState>('/api/shopflow/faults', { method: 'POST', body: JSON.stringify(patch) }),
  resetFaults: () => req<FaultState>('/api/shopflow/faults/reset', { method: 'POST' }),

  suites: () => req<TestSuite[]>('/api/suites'),
  suite: (id: number) => req<TestSuite>(`/api/suites/${id}`),
  createSuite: (payload: { name: string; description: string; suite_type: 'ui' | 'api' | 'mixed'; tags: string[] }) =>
    req<TestSuite>('/api/suites', { method: 'POST', body: JSON.stringify(payload) }),
  deleteSuite: (id: number) => req<void>(`/api/suites/${id}`, { method: 'DELETE' }),

  createTest: (payload: Omit<TestCase, 'id' | 'created_at' | 'updated_at'>) =>
    req<TestCase>('/api/tests', { method: 'POST', body: JSON.stringify(payload) }),
  updateTest: (id: number, patch: Partial<TestCase>) =>
    req<TestCase>(`/api/tests/${id}`, { method: 'PATCH', body: JSON.stringify(patch) }),
  deleteTest: (id: number) => req<void>(`/api/tests/${id}`, { method: 'DELETE' }),
  bulkSaveCases: (suite_id: number, cases: GeneratedDraft[]) =>
    req<TestCase[]>('/api/tests/bulk-save', {
      method: 'POST',
      body: JSON.stringify({ suite_id, cases }),
    }),

  runs: () => req<TestRun[]>('/api/runs'),
  run: (id: number) => req<TestRun>(`/api/runs/${id}`),
  triggerRun: (payload: { suite_id?: number; test_case_id?: number; async_mode?: boolean }) =>
    req<TestRun>('/api/runs', { method: 'POST', body: JSON.stringify(payload) }),
  deleteRun: (id: number) => req<void>(`/api/runs/${id}`, { method: 'DELETE' }),

  failures: (triage_status?: string, test_type?: string) => {
    const params = new URLSearchParams();
    if (triage_status) params.set('triage_status', triage_status);
    if (test_type) params.set('test_type', test_type);
    const qs = params.toString();
    return req<TestResult[]>(`/api/failures${qs ? '?' + qs : ''}`);
  },
  updateTriage: (resultId: number, triage_status: TriageStatus, triage_notes: string) =>
    req<TestResult>(`/api/results/${resultId}/triage`, {
      method: 'PATCH',
      body: JSON.stringify({ triage_status, triage_notes }),
    }),

  generate: (payload: {
    input_type: 'user_story' | 'spec' | 'openapi';
    title: string;
    content: string;
    target_type: 'auto' | 'ui' | 'api';
    use_llm: boolean;
  }) => req<GenerateResponse>('/api/generator/generate', { method: 'POST', body: JSON.stringify(payload) }),

  exportGithubActions: (suiteId: number) => reqText(`/api/suites/${suiteId}/export/github-actions`),
  exportPytest: (suiteId: number) => reqText(`/api/suites/${suiteId}/export/pytest`),

  checkUrl: (url: string) =>
    req<{ safe: boolean; reason: string; normalized_url: string }>('/api/security/check-url', {
      method: 'POST',
      body: JSON.stringify({ url }),
    }),
};
