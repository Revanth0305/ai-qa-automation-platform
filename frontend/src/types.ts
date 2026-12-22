export type TestType = 'ui' | 'api';
export type TestCategory = 'positive' | 'negative' | 'boundary' | 'security';
export type Priority = 'P0' | 'P1' | 'P2';
export type TriageStatus = 'open' | 'bug' | 'flaky' | 'env' | 'resolved';

export interface TestStep {
  index?: number;
  action: string;
  target: string;
  value?: string;
  status?: string;
  duration_ms?: number;
  detail?: string;
  screenshot_path?: string | null;
}

export interface AssertionRule {
  type: string;
  operator?: string;
  target?: string;
  expected?: unknown;
}

export interface AssertionResult {
  index: number;
  type: string;
  target: string;
  operator: string;
  expected: unknown;
  actual: unknown;
  passed: boolean;
  message: string;
}

export interface TestCase {
  id: number;
  suite_id: number;
  name: string;
  description: string;
  test_type: TestType;
  category: TestCategory;
  priority: Priority;
  config: Record<string, unknown>;
  source: string;
  enabled: boolean;
  created_at: string;
  updated_at: string;
}

export interface TestSuite {
  id: number;
  name: string;
  description: string;
  suite_type: 'ui' | 'api' | 'mixed';
  tags: string[];
  test_count: number;
  ui_count: number;
  api_count: number;
  created_at: string;
  updated_at: string;
  test_cases?: TestCase[];
}

export interface TestResult {
  id: number;
  run_id: number;
  test_case_id: number | null;
  test_name: string;
  test_type: TestType;
  category: TestCategory;
  priority: Priority;
  status: 'passed' | 'failed' | 'error';
  duration_ms: number;
  error_message: string;
  stack_trace: string;
  console_errors: string[];
  steps: TestStep[];
  request_snapshot: Record<string, unknown> | null;
  response_snapshot: Record<string, unknown> | null;
  assertions_result: AssertionResult[];
  screenshot_path: string | null;
  screenshot_url: string | null;
  triage_status: TriageStatus;
  triage_notes: string;
  created_at: string;
}

export interface TestRun {
  id: number;
  suite_id: number | null;
  suite_name: string;
  trigger: string;
  status: 'queued' | 'running' | 'passed' | 'failed' | 'error';
  target_mode: 'healthy' | 'faulted';
  active_faults: Record<string, unknown>;
  total_tests: number;
  passed_tests: number;
  failed_tests: number;
  error_tests: number;
  duration_ms: number;
  started_at: string;
  finished_at: string | null;
  pass_rate: number;
  results?: TestResult[];
}

export interface FaultState {
  broken_checkout: boolean;
  invalid_discount: boolean;
  slow_api: boolean;
  order_500: boolean;
  missing_validation: boolean;
  broken_search: boolean;
  latency_ms: number;
  mode: 'healthy' | 'faulted';
  active_faults: string[];
  updated_at: string;
}

export interface DashboardData {
  kpis: {
    total_runs: number;
    total_cases: number;
    pass_rate: number;
    failed_today: number;
    avg_duration_ms: number;
    flaky_count: number;
    ui_cases: number;
    api_cases: number;
  };
  coverage_by_type: { name: string; value: number }[];
  coverage_by_category: { name: string; value: number }[];
  failures_by_priority: { priority: string; failures: number }[];
  run_trend: {
    run: string;
    passed: number;
    failed: number;
    pass_rate: number;
    duration_ms: number;
    mode: string;
  }[];
  duration_breakdown: {
    name: string;
    duration_ms: number;
    status: string;
    type: string;
  }[];
  flaky_tests: {
    test_name: string;
    test_type: string;
    passed: number;
    failed: number;
    total: number;
    flake_rate: number;
    last_status: string;
  }[];
  recent_failures: TestResult[];
  active_faults: FaultState;
  llm_provider: string;
}

export interface GeneratedDraft {
  name: string;
  description: string;
  test_type: TestType;
  category: TestCategory;
  priority: Priority;
  config: Record<string, unknown>;
  rationale: string;
}

export interface GenerateResponse {
  provider: string;
  model_used: string;
  source_title: string;
  cases: GeneratedDraft[];
  warnings: string[];
}
