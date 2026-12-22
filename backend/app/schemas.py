from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


TestType = Literal["ui", "api"]
TestCategory = Literal["positive", "negative", "boundary", "security"]
Priority = Literal["P0", "P1", "P2"]
TriageStatus = Literal["open", "bug", "flaky", "env", "resolved"]


class TestCaseBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str = ""
    test_type: TestType = "api"
    category: TestCategory = "positive"
    priority: Priority = "P1"
    config: dict[str, Any] = Field(default_factory=dict)
    source: str = "manual"
    enabled: bool = True


class TestCaseCreate(TestCaseBase):
    suite_id: int


class TestCaseUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    test_type: TestType | None = None
    category: TestCategory | None = None
    priority: Priority | None = None
    config: dict[str, Any] | None = None
    enabled: bool | None = None


class TestCaseOut(TestCaseBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    suite_id: int
    created_at: datetime
    updated_at: datetime


class TestSuiteCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    description: str = ""
    suite_type: Literal["ui", "api", "mixed"] = "mixed"
    tags: list[str] = Field(default_factory=list)


class TestSuiteUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = None
    suite_type: Literal["ui", "api", "mixed"] | None = None
    tags: list[str] | None = None


class TestSuiteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str
    suite_type: str
    tags: list[str]
    test_count: int = 0
    ui_count: int = 0
    api_count: int = 0
    created_at: datetime
    updated_at: datetime


class TestSuiteDetailOut(TestSuiteOut):
    test_cases: list[TestCaseOut] = Field(default_factory=list)


class TestResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    run_id: int
    test_case_id: int | None
    test_name: str
    test_type: str
    category: str
    priority: str
    status: str
    duration_ms: float
    error_message: str
    stack_trace: str
    console_errors: list[str]
    steps: list[dict[str, Any]]
    request_snapshot: dict[str, Any] | None
    response_snapshot: dict[str, Any] | None
    assertions_result: list[dict[str, Any]]
    screenshot_path: str | None
    screenshot_url: str | None = None
    triage_status: str
    triage_notes: str
    created_at: datetime


class TestRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    suite_id: int | None
    suite_name: str
    trigger: str
    status: str
    target_mode: str
    active_faults: dict[str, Any]
    total_tests: int
    passed_tests: int
    failed_tests: int
    error_tests: int
    duration_ms: float
    started_at: datetime
    finished_at: datetime | None
    pass_rate: float = 0.0


class TestRunDetailOut(TestRunOut):
    results: list[TestResultOut] = Field(default_factory=list)


class RunTriggerRequest(BaseModel):
    suite_id: int | None = None
    test_case_id: int | None = None
    async_mode: bool = True
    capture_pass_screenshots: bool = False


class TriageUpdateRequest(BaseModel):
    triage_status: TriageStatus
    triage_notes: str = ""


class FaultStateUpdate(BaseModel):
    broken_checkout: bool | None = None
    invalid_discount: bool | None = None
    slow_api: bool | None = None
    order_500: bool | None = None
    missing_validation: bool | None = None
    broken_search: bool | None = None
    latency_ms: int | None = Field(default=None, ge=100, le=10000)


class FaultStateOut(BaseModel):
    broken_checkout: bool
    invalid_discount: bool
    slow_api: bool
    order_500: bool
    missing_validation: bool
    broken_search: bool
    latency_ms: int
    mode: str
    active_faults: list[str]
    updated_at: datetime


class GenerateRequest(BaseModel):
    input_type: Literal["user_story", "spec", "openapi"] = "user_story"
    title: str = "Feature Specification"
    content: str = Field(..., min_length=5)
    target_type: Literal["auto", "ui", "api"] = "auto"
    use_llm: bool = True


class GeneratedCaseDraft(BaseModel):
    name: str
    description: str
    test_type: TestType
    category: TestCategory
    priority: Priority
    config: dict[str, Any]
    rationale: str = ""


class GenerateResponse(BaseModel):
    provider: str
    model_used: str
    source_title: str
    cases: list[GeneratedCaseDraft]
    warnings: list[str] = Field(default_factory=list)


class BulkSaveCasesRequest(BaseModel):
    suite_id: int
    cases: list[GeneratedCaseDraft]


class UrlCheckRequest(BaseModel):
    url: str


class UrlCheckResponse(BaseModel):
    safe: bool
    reason: str
    normalized_url: str
