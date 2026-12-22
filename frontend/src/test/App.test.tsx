import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../App';

class ResizeObserverMock {
  observe() {}
  unobserve() {}
  disconnect() {}
}
(globalThis as unknown as { ResizeObserver: typeof ResizeObserverMock }).ResizeObserver = ResizeObserverMock;

const mockDashboard = {
  kpis: {
    total_runs: 3,
    total_cases: 16,
    pass_rate: 91.7,
    failed_today: 1,
    avg_duration_ms: 420,
    flaky_count: 1,
    ui_cases: 6,
    api_cases: 10,
  },
  coverage_by_type: [
    { name: 'UI (Playwright)', value: 6 },
    { name: 'API (httpx)', value: 10 },
  ],
  coverage_by_category: [
    { name: 'Positive', value: 8 },
    { name: 'Negative', value: 4 },
    { name: 'Boundary', value: 2 },
    { name: 'Security', value: 2 },
  ],
  failures_by_priority: [
    { priority: 'P0', failures: 1 },
    { priority: 'P1', failures: 0 },
    { priority: 'P2', failures: 0 },
  ],
  run_trend: [{ run: '#1', passed: 6, failed: 0, pass_rate: 100, duration_ms: 120, mode: 'healthy' }],
  duration_breakdown: [{ name: 'Coupon SAVE10', duration_ms: 12, status: 'passed', type: 'api' }],
  flaky_tests: [
    { test_name: 'Coupon SAVE10 Deducts Exactly 10%', test_type: 'api', passed: 2, failed: 1, total: 3, flake_rate: 33.3, last_status: 'passed' },
  ],
  recent_failures: [],
  active_faults: {
    broken_checkout: false,
    invalid_discount: false,
    slow_api: false,
    order_500: false,
    missing_validation: false,
    broken_search: false,
    latency_ms: 1200,
    mode: 'healthy',
    active_faults: [],
    updated_at: '2026-12-22T00:00:00Z',
  },
  llm_provider: 'rules',
};

const mockSuites = [
  {
    id: 1,
    name: 'ShopFlow E2E Checkout (UI)',
    description: 'Headless Chromium tests',
    suite_type: 'ui',
    tags: ['ui'],
    test_count: 6,
    ui_count: 6,
    api_count: 0,
    created_at: '2026-12-22T00:00:00Z',
    updated_at: '2026-12-22T00:00:00Z',
    test_cases: [],
  },
];

describe('TestPilot QA App', () => {
  beforeEach(() => {
    vi.stubGlobal(
      'fetch',
      vi.fn((input: string) => {
        if (input.includes('/api/dashboard')) return Promise.resolve(new Response(JSON.stringify(mockDashboard)));
        if (input.includes('/api/suites/1/export/github-actions')) return Promise.resolve(new Response('name: TestPilot QA'));
        if (input.includes('/api/suites/1/export/pytest')) return Promise.resolve(new Response('def test_ok(): pass'));
        if (input.includes('/api/suites/1')) return Promise.resolve(new Response(JSON.stringify(mockSuites[0])));
        if (input.includes('/api/suites')) return Promise.resolve(new Response(JSON.stringify(mockSuites)));
        if (input.includes('/api/runs')) return Promise.resolve(new Response(JSON.stringify([])));
        if (input.includes('/api/shopflow/faults')) return Promise.resolve(new Response(JSON.stringify(mockDashboard.active_faults)));
        if (input.includes('/api/failures')) return Promise.resolve(new Response(JSON.stringify([])));
        return Promise.resolve(new Response(JSON.stringify({})));
      })
    );
  });

  it('renders dashboard KPIs and ShopFlow fault bar', async () => {
    render(<App />);
    expect(await screen.findByText('QA Control Center')).toBeInTheDocument();
    expect(await screen.findByText('91.7%')).toBeInTheDocument();
    expect(screen.getByText(/SHOPFLOW HEALTHY MODE/i)).toBeInTheDocument();
    expect(screen.getByText('Broken Checkout Button')).toBeInTheDocument();
  });

  it('switches to AI Generator and Reports tabs', async () => {
    render(<App />);
    await screen.findByText('QA Control Center');

    fireEvent.click(screen.getByRole('button', { name: /AI Generator/i }));
    expect(await screen.findByText(/AI Requirement → Test Case Generator/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Reports & CI\/CD/i }));
    await waitFor(() => {
      expect(screen.getByText(/Execution Reports & CI\/CD Exports/i)).toBeInTheDocument();
    });
  });
});
