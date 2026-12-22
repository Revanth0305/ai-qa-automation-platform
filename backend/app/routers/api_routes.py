from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, Response
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import GenerationHistory, TestCase, TestResult, TestRun, TestSuite
from ..schemas import (
    BulkSaveCasesRequest,
    GenerateRequest,
    GenerateResponse,
    RunTriggerRequest,
    TestCaseCreate,
    TestCaseOut,
    TestCaseUpdate,
    TestResultOut,
    TestRunDetailOut,
    TestRunOut,
    TestSuiteCreate,
    TestSuiteDetailOut,
    TestSuiteOut,
    TestSuiteUpdate,
    TriageUpdateRequest,
    UrlCheckRequest,
    UrlCheckResponse,
)
from ..security import validate_target_url
from ..services.ai_generator import generate_test_cases
from ..services.exporters import (
    export_run_csv,
    export_run_html,
    export_run_json,
    export_run_junit_xml,
    generate_github_actions_yaml,
    generate_pytest_snippet,
)
from ..services.runner import create_and_start_run, detect_flaky_tests
from ..services.shopflow import get_or_create_fault_state

router = APIRouter(prefix="/api", tags=["testpilot"])


def _check_playwright_installed() -> bool:
    try:
        import playwright  # noqa: F401
        return True
    except ImportError:
        return False


def _suite_out(suite: TestSuite) -> TestSuiteOut:
    cases = suite.test_cases or []
    return TestSuiteOut(
        id=suite.id,
        name=suite.name,
        description=suite.description,
        suite_type=suite.suite_type,
        tags=suite.tags or [],
        test_count=len(cases),
        ui_count=sum(1 for c in cases if c.test_type == "ui"),
        api_count=sum(1 for c in cases if c.test_type == "api"),
        created_at=suite.created_at,
        updated_at=suite.updated_at,
    )


def _run_out(run: TestRun) -> TestRunOut:
    rate = round((run.passed_tests / run.total_tests) * 100.0, 1) if run.total_tests else 0.0
    return TestRunOut(
        id=run.id,
        suite_id=run.suite_id,
        suite_name=run.suite_name,
        trigger=run.trigger,
        status=run.status,
        target_mode=run.target_mode,
        active_faults=run.active_faults or {},
        total_tests=run.total_tests,
        passed_tests=run.passed_tests,
        failed_tests=run.failed_tests,
        error_tests=run.error_tests,
        duration_ms=run.duration_ms,
        started_at=run.started_at,
        finished_at=run.finished_at,
        pass_rate=rate,
    )


def _result_out(r: TestResult) -> TestResultOut:
    shot_url = f"/api/screenshots/{r.screenshot_path}" if r.screenshot_path else None
    return TestResultOut(
        id=r.id,
        run_id=r.run_id,
        test_case_id=r.test_case_id,
        test_name=r.test_name,
        test_type=r.test_type,
        category=r.category,
        priority=r.priority,
        status=r.status,
        duration_ms=r.duration_ms,
        error_message=r.error_message,
        stack_trace=r.stack_trace,
        console_errors=r.console_errors or [],
        steps=r.steps or [],
        request_snapshot=r.request_snapshot,
        response_snapshot=r.response_snapshot,
        assertions_result=r.assertions_result or [],
        screenshot_path=r.screenshot_path,
        screenshot_url=shot_url,
        triage_status=r.triage_status,
        triage_notes=r.triage_notes,
        created_at=r.created_at,
    )


@router.get("/health")
def health():
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "llm_provider": settings.llm_provider,
        "playwright_installed": _check_playwright_installed(),
        "database": "postgresql" if settings.effective_database_url.startswith("postgresql") else "sqlite",
    }


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    runs = db.query(TestRun).order_by(TestRun.started_at.desc()).limit(20).all()
    all_cases = db.query(TestCase).all()
    all_results = db.query(TestResult).order_by(TestResult.created_at.desc()).limit(200).all()
    faults = get_or_create_fault_state(db)

    today = datetime.now(timezone.utc).date()
    failed_today = sum(
        1
        for r in all_results
        if r.status in ("failed", "error") and r.created_at and r.created_at.date() == today
    )
    total_executed = sum(r.total_tests for r in runs)
    total_passed = sum(r.passed_tests for r in runs)
    pass_rate = round((total_passed / total_executed) * 100.0, 1) if total_executed else 0.0
    avg_duration_ms = (
        round(sum(r.duration_ms for r in runs if r.duration_ms > 0) / max(1, sum(1 for r in runs if r.duration_ms > 0)), 1)
        if runs
        else 0.0
    )

    flaky_list = detect_flaky_tests(db)

    ui_cases = sum(1 for c in all_cases if c.test_type == "ui")
    api_cases = sum(1 for c in all_cases if c.test_type == "api")
    cat_counts: dict[str, int] = {"positive": 0, "negative": 0, "boundary": 0, "security": 0}
    for c in all_cases:
        cat_counts[c.category] = cat_counts.get(c.category, 0) + 1

    trend = [
        {
            "run": f"#{r.id}",
            "passed": r.passed_tests,
            "failed": r.failed_tests + r.error_tests,
            "pass_rate": round((r.passed_tests / r.total_tests) * 100.0, 1) if r.total_tests else 0.0,
            "duration_ms": round(r.duration_ms, 0),
            "mode": r.target_mode,
        }
        for r in reversed(runs[:12])
    ]

    latest_run = runs[0] if runs else None
    duration_breakdown = []
    if latest_run:
        latest_results = db.query(TestResult).filter(TestResult.run_id == latest_run.id).all()
        duration_breakdown = [
            {
                "name": r.test_name[:28],
                "duration_ms": round(r.duration_ms, 1),
                "status": r.status,
                "type": r.test_type,
            }
            for r in latest_results[:10]
        ]

    prio_fail_counts = {"P0": 0, "P1": 0, "P2": 0}
    for r in all_results:
        if r.status in ("failed", "error"):
            prio_fail_counts[r.priority] = prio_fail_counts.get(r.priority, 0) + 1

    recent_failures = [
        _result_out(r).model_dump(mode="json")
        for r in all_results
        if r.status in ("failed", "error")
    ][:8]

    return {
        "kpis": {
            "total_runs": db.query(TestRun).count(),
            "total_cases": len(all_cases),
            "pass_rate": pass_rate,
            "failed_today": failed_today,
            "avg_duration_ms": avg_duration_ms,
            "flaky_count": len(flaky_list),
            "ui_cases": ui_cases,
            "api_cases": api_cases,
        },
        "coverage_by_type": [
            {"name": "UI (Playwright)", "value": ui_cases},
            {"name": "API (httpx)", "value": api_cases},
        ],
        "coverage_by_category": [
            {"name": k.title(), "value": v} for k, v in cat_counts.items()
        ],
        "failures_by_priority": [
            {"priority": k, "failures": v} for k, v in prio_fail_counts.items()
        ],
        "run_trend": trend,
        "duration_breakdown": duration_breakdown,
        "flaky_tests": flaky_list[:6],
        "recent_failures": recent_failures,
        "active_faults": {
            **faults.to_dict(),
            "mode": faults.mode,
            "active_faults": faults.active_names(),
        },
        "llm_provider": settings.llm_provider,
    }


# ---------- Suites ----------
@router.get("/suites", response_model=list[TestSuiteOut])
def list_suites(db: Session = Depends(get_db)):
    suites = db.query(TestSuite).order_by(TestSuite.id).all()
    return [_suite_out(s) for s in suites]


@router.post("/suites", response_model=TestSuiteOut, status_code=201)
def create_suite(payload: TestSuiteCreate, db: Session = Depends(get_db)):
    suite = TestSuite(
        name=payload.name,
        description=payload.description,
        suite_type=payload.suite_type,
        tags=payload.tags,
    )
    db.add(suite)
    db.commit()
    db.refresh(suite)
    return _suite_out(suite)


@router.get("/suites/{suite_id}", response_model=TestSuiteDetailOut)
def get_suite(suite_id: int, db: Session = Depends(get_db)):
    suite = db.get(TestSuite, suite_id)
    if not suite:
        raise HTTPException(status_code=404, detail="Suite not found.")
    base = _suite_out(suite)
    return TestSuiteDetailOut(
        **base.model_dump(),
        test_cases=[TestCaseOut.model_validate(c) for c in suite.test_cases],
    )


@router.patch("/suites/{suite_id}", response_model=TestSuiteOut)
def update_suite(suite_id: int, payload: TestSuiteUpdate, db: Session = Depends(get_db)):
    suite = db.get(TestSuite, suite_id)
    if not suite:
        raise HTTPException(status_code=404, detail="Suite not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(suite, k, v)
    db.commit()
    db.refresh(suite)
    return _suite_out(suite)


@router.delete("/suites/{suite_id}", status_code=204)
def delete_suite(suite_id: int, db: Session = Depends(get_db)):
    suite = db.get(TestSuite, suite_id)
    if not suite:
        raise HTTPException(status_code=404, detail="Suite not found.")
    db.delete(suite)
    db.commit()
    return Response(status_code=204)


# ---------- Test Cases ----------
@router.get("/tests", response_model=list[TestCaseOut])
def list_tests(suite_id: int | None = None, test_type: str | None = None, db: Session = Depends(get_db)):
    q = db.query(TestCase)
    if suite_id is not None:
        q = q.filter(TestCase.suite_id == suite_id)
    if test_type:
        q = q.filter(TestCase.test_type == test_type)
    return [TestCaseOut.model_validate(c) for c in q.order_by(TestCase.id).all()]


@router.post("/tests", response_model=TestCaseOut, status_code=201)
def create_test_case(payload: TestCaseCreate, db: Session = Depends(get_db)):
    if not db.get(TestSuite, payload.suite_id):
        raise HTTPException(status_code=404, detail="Suite not found.")
    tc = TestCase(**payload.model_dump())
    db.add(tc)
    db.commit()
    db.refresh(tc)
    return TestCaseOut.model_validate(tc)


@router.post("/tests/bulk-save", response_model=list[TestCaseOut], status_code=201)
def bulk_save_cases(payload: BulkSaveCasesRequest, db: Session = Depends(get_db)):
    if not db.get(TestSuite, payload.suite_id):
        raise HTTPException(status_code=404, detail="Target suite not found.")
    created = []
    for draft in payload.cases:
        tc = TestCase(
            suite_id=payload.suite_id,
            name=draft.name,
            description=draft.description,
            test_type=draft.test_type,
            category=draft.category,
            priority=draft.priority,
            config=draft.config,
            source="ai_generated",
            enabled=True,
        )
        db.add(tc)
        created.append(tc)
    db.commit()
    for tc in created:
        db.refresh(tc)
    return [TestCaseOut.model_validate(tc) for tc in created]


@router.patch("/tests/{case_id}", response_model=TestCaseOut)
def update_test_case(case_id: int, payload: TestCaseUpdate, db: Session = Depends(get_db)):
    tc = db.get(TestCase, case_id)
    if not tc:
        raise HTTPException(status_code=404, detail="Test case not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(tc, k, v)
    db.commit()
    db.refresh(tc)
    return TestCaseOut.model_validate(tc)


@router.delete("/tests/{case_id}", status_code=204)
def delete_test_case(case_id: int, db: Session = Depends(get_db)):
    tc = db.get(TestCase, case_id)
    if not tc:
        raise HTTPException(status_code=404, detail="Test case not found.")
    db.delete(tc)
    db.commit()
    return Response(status_code=204)


# ---------- Runs ----------
@router.post("/runs", response_model=TestRunOut, status_code=201)
def trigger_run(payload: RunTriggerRequest, request: Request, db: Session = Depends(get_db)):
    try:
        run = create_and_start_run(
            db,
            asgi_app=request.app,
            suite_id=payload.suite_id,
            test_case_id=payload.test_case_id,
            async_mode=payload.async_mode,
            capture_pass_screenshots=payload.capture_pass_screenshots,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return _run_out(run)


@router.get("/runs", response_model=list[TestRunOut])
def list_runs(limit: int = Query(default=30, ge=1, le=100), db: Session = Depends(get_db)):
    runs = db.query(TestRun).order_by(TestRun.started_at.desc()).limit(limit).all()
    return [_run_out(r) for r in runs]


@router.get("/runs/{run_id}", response_model=TestRunDetailOut)
def get_run(run_id: int, db: Session = Depends(get_db)):
    run = db.get(TestRun, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found.")
    base = _run_out(run)
    results = db.query(TestResult).filter(TestResult.run_id == run_id).order_by(TestResult.id).all()
    return TestRunDetailOut(
        **base.model_dump(),
        results=[_result_out(r) for r in results],
    )


@router.delete("/runs/{run_id}", status_code=204)
def delete_run(run_id: int, db: Session = Depends(get_db)):
    run = db.get(TestRun, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found.")
    db.delete(run)
    db.commit()
    return Response(status_code=204)


# ---------- Triage & Failures ----------
@router.get("/failures", response_model=list[TestResultOut])
def list_failures(
    triage_status: str | None = None,
    test_type: str | None = None,
    db: Session = Depends(get_db),
):
    q = db.query(TestResult).filter(TestResult.status.in_(["failed", "error"]))
    if triage_status:
        q = q.filter(TestResult.triage_status == triage_status)
    if test_type:
        q = q.filter(TestResult.test_type == test_type)
    rows = q.order_by(TestResult.created_at.desc()).limit(100).all()
    return [_result_out(r) for r in rows]


@router.patch("/results/{result_id}/triage", response_model=TestResultOut)
def update_triage(result_id: int, payload: TriageUpdateRequest, db: Session = Depends(get_db)):
    result = db.get(TestResult, result_id)
    if not result:
        raise HTTPException(status_code=404, detail="Result not found.")
    result.triage_status = payload.triage_status
    result.triage_notes = payload.triage_notes
    db.commit()
    db.refresh(result)
    return _result_out(result)


# ---------- AI Requirement Generator ----------
@router.post("/generator/generate", response_model=GenerateResponse)
def generate_cases_endpoint(payload: GenerateRequest, db: Session = Depends(get_db)):
    provider, model_used, cases, warnings = generate_test_cases(
        input_type=payload.input_type,
        title=payload.title,
        content=payload.content,
        target_type=payload.target_type,
        use_llm=payload.use_llm,
    )
    history = GenerationHistory(
        input_type=payload.input_type,
        source_title=payload.title,
        raw_input=payload.content[:4000],
        provider=provider,
        generated_count=len(cases),
    )
    db.add(history)
    db.commit()
    return GenerateResponse(
        provider=provider,
        model_used=model_used,
        source_title=payload.title,
        cases=cases,
        warnings=warnings,
    )


@router.get("/generator/history")
def generator_history(db: Session = Depends(get_db)):
    rows = db.query(GenerationHistory).order_by(GenerationHistory.created_at.desc()).limit(15).all()
    return [
        {
            "id": r.id,
            "input_type": r.input_type,
            "source_title": r.source_title,
            "provider": r.provider,
            "generated_count": r.generated_count,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


# ---------- Reports & CI/CD Exports ----------
@router.get("/reports/{run_id}/json")
def report_json(run_id: int, db: Session = Depends(get_db)):
    run = db.get(TestRun, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found.")
    results = db.query(TestResult).filter(TestResult.run_id == run_id).order_by(TestResult.id).all()
    return JSONResponse(
        content=export_run_json(run, results),
        headers={"Content-Disposition": f'attachment; filename="testpilot-run-{run_id}.json"'},
    )


@router.get("/reports/{run_id}/csv")
def report_csv(run_id: int, db: Session = Depends(get_db)):
    run = db.get(TestRun, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found.")
    results = db.query(TestResult).filter(TestResult.run_id == run_id).order_by(TestResult.id).all()
    return PlainTextResponse(
        content=export_run_csv(run, results),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="testpilot-run-{run_id}.csv"'},
    )


@router.get("/reports/{run_id}/junit")
def report_junit(run_id: int, db: Session = Depends(get_db)):
    run = db.get(TestRun, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found.")
    results = db.query(TestResult).filter(TestResult.run_id == run_id).order_by(TestResult.id).all()
    return Response(
        content=export_run_junit_xml(run, results),
        media_type="application/xml",
        headers={"Content-Disposition": f'attachment; filename="testpilot-run-{run_id}-junit.xml"'},
    )


@router.get("/reports/{run_id}/html")
def report_html(run_id: int, db: Session = Depends(get_db)):
    run = db.get(TestRun, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found.")
    results = db.query(TestResult).filter(TestResult.run_id == run_id).order_by(TestResult.id).all()
    return HTMLResponse(
        content=export_run_html(run, results),
        headers={"Content-Disposition": f'attachment; filename="testpilot-run-{run_id}.html"'},
    )


@router.get("/suites/{suite_id}/export/github-actions")
def export_gha(suite_id: int, db: Session = Depends(get_db)):
    suite = db.get(TestSuite, suite_id)
    if not suite:
        raise HTTPException(status_code=404, detail="Suite not found.")
    return PlainTextResponse(generate_github_actions_yaml(suite), media_type="text/yaml")


@router.get("/suites/{suite_id}/export/pytest")
def export_pytest(suite_id: int, db: Session = Depends(get_db)):
    suite = db.get(TestSuite, suite_id)
    if not suite:
        raise HTTPException(status_code=404, detail="Suite not found.")
    return PlainTextResponse(generate_pytest_snippet(suite), media_type="text/x-python")


# ---------- Security Guard Check ----------
@router.post("/security/check-url", response_model=UrlCheckResponse)
def check_url(payload: UrlCheckRequest):
    safe, reason, normalized = validate_target_url(payload.url, allow_internal_demo=True)
    return UrlCheckResponse(safe=safe, reason=reason, normalized_url=normalized)


# ---------- Screenshots ----------
@router.get("/screenshots/{filename}")
def get_screenshot(filename: str):
    clean = Path(filename).name
    if clean != filename or not clean.endswith(".png"):
        raise HTTPException(status_code=400, detail="Invalid screenshot filename.")
    path = settings.screenshots_dir / clean
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Screenshot not found.")
    return FileResponse(path, media_type="image/png")
