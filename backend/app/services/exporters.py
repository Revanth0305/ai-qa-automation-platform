from __future__ import annotations

import base64
import csv
import html
import io
import json
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

from ..config import settings
from ..models import TestResult, TestRun, TestSuite


def _embed_screenshot_data_uri(filename: str | None) -> str | None:
    if not filename:
        return None
    path = settings.screenshots_dir / filename
    if not path.is_file():
        return None
    try:
        encoded = base64.b64encode(path.read_bytes()).decode("ascii")
        return f"data:image/png;base64,{encoded}"
    except Exception:
        return None


def export_run_json(run: TestRun, results: list[TestResult]) -> dict:
    pass_rate = round((run.passed_tests / run.total_tests) * 100.0, 1) if run.total_tests else 0.0
    return {
        "run": {
            "id": run.id,
            "suite_id": run.suite_id,
            "suite_name": run.suite_name,
            "trigger": run.trigger,
            "status": run.status,
            "target_mode": run.target_mode,
            "active_faults": run.active_faults,
            "total_tests": run.total_tests,
            "passed_tests": run.passed_tests,
            "failed_tests": run.failed_tests,
            "error_tests": run.error_tests,
            "pass_rate": pass_rate,
            "duration_ms": run.duration_ms,
            "started_at": run.started_at.isoformat() if run.started_at else None,
            "finished_at": run.finished_at.isoformat() if run.finished_at else None,
        },
        "results": [
            {
                "id": r.id,
                "test_name": r.test_name,
                "test_type": r.test_type,
                "category": r.category,
                "priority": r.priority,
                "status": r.status,
                "duration_ms": r.duration_ms,
                "error_message": r.error_message,
                "console_errors": r.console_errors,
                "steps": r.steps,
                "assertions_result": r.assertions_result,
                "triage_status": r.triage_status,
                "triage_notes": r.triage_notes,
                "screenshot_path": r.screenshot_path,
            }
            for r in results
        ],
    }


def export_run_csv(run: TestRun, results: list[TestResult]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "run_id",
            "suite_name",
            "target_mode",
            "test_name",
            "test_type",
            "category",
            "priority",
            "status",
            "duration_ms",
            "triage_status",
            "error_message",
        ]
    )
    for r in results:
        writer.writerow(
            [
                run.id,
                run.suite_name,
                run.target_mode,
                r.test_name,
                r.test_type,
                r.category,
                r.priority,
                r.status,
                round(r.duration_ms, 1),
                r.triage_status,
                r.error_message,
            ]
        )
    return buf.getvalue()


def export_run_junit_xml(run: TestRun, results: list[TestResult]) -> str:
    testsuites = ET.Element("testsuites", {"name": "TestPilot QA"})
    suite_el = ET.SubElement(
        testsuites,
        "testsuite",
        {
            "name": run.suite_name,
            "tests": str(run.total_tests),
            "failures": str(run.failed_tests),
            "errors": str(run.error_tests),
            "time": f"{run.duration_ms / 1000.0:.3f}",
            "timestamp": (run.started_at or datetime.now(timezone.utc)).isoformat(),
        },
    )
    for r in results:
        case_el = ET.SubElement(
            suite_el,
            "testcase",
            {
                "classname": f"{run.suite_name}.{r.test_type}.{r.category}",
                "name": f"[{r.priority}] {r.test_name}",
                "time": f"{r.duration_ms / 1000.0:.3f}",
            },
        )
        if r.status == "failed":
            fail = ET.SubElement(case_el, "failure", {"message": r.error_message or "Test failed"})
            fail.text = r.stack_trace or r.error_message
        elif r.status == "error":
            err = ET.SubElement(case_el, "error", {"message": r.error_message or "Execution error"})
            err.text = r.stack_trace or r.error_message

    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(testsuites, encoding="unicode")


def export_run_html(run: TestRun, results: list[TestResult]) -> str:
    pass_rate = round((run.passed_tests / run.total_tests) * 100.0, 1) if run.total_tests else 0.0
    cards_html = []
    for r in results:
        badge_color = "#10b981" if r.status == "passed" else "#f43f5e"
        bg_soft = "rgba(16,185,129,0.14)" if r.status == "passed" else "rgba(244,63,94,0.14)"
        shot_uri = _embed_screenshot_data_uri(r.screenshot_path)
        shot_html = (
            f'<div style="margin-top:12px;"><div style="font-size:11px;color:#94a3b8;margin-bottom:6px;">PLAYWRIGHT FAILURE SCREENSHOT</div>'
            f'<img src="{shot_uri}" alt="Failure Screenshot" style="max-width:100%;border-radius:10px;border:1px solid rgba(244,63,94,0.4);" /></div>'
            if shot_uri
            else ""
        )
        err_html = (
            f'<pre style="margin-top:10px;background:#0a1221;border:1px solid rgba(244,63,94,0.3);padding:10px;border-radius:8px;color:#fda4af;white-space:pre-wrap;font-size:12px;">{html.escape(r.error_message)}</pre>'
            if r.error_message
            else ""
        )
        steps_rows = "".join(
            f'<div style="display:flex;justify-content:space-between;gap:12px;padding:4px 0;border-bottom:1px solid rgba(148,163,184,0.08);font-size:12px;">'
            f'<span><strong style="color:{"#34d399" if s.get("status")=="passed" else "#fb7185"};">{html.escape(str(s.get("status","")).upper())}</strong> '
            f'{html.escape(str(s.get("action","")))} <code>{html.escape(str(s.get("target","")))}</code></span>'
            f'<span style="color:#94a3b8;">{html.escape(str(s.get("detail","")))[:80]}</span></div>'
            for s in (r.steps or [])
        )
        cards_html.append(
            f"""<div style="background:#131f37;border:1px solid rgba(148,163,184,0.16);border-radius:12px;padding:16px;margin-bottom:14px;">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
                <div>
                  <span style="display:inline-block;padding:3px 9px;border-radius:999px;font-size:11px;font-weight:700;background:{bg_soft};color:{badge_color};margin-right:8px;">{html.escape(r.status.upper())}</span>
                  <strong style="font-size:15px;">{html.escape(r.test_name)}</strong>
                </div>
                <div style="color:#94a3b8;font-size:12px;">{html.escape(r.test_type.upper())} · {html.escape(r.category)} · {html.escape(r.priority)} · {r.duration_ms:.1f}ms</div>
              </div>
              {err_html}
              <div style="margin-top:10px;">{steps_rows}</div>
              {shot_html}
            </div>"""
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>TestPilot QA Report — Run #{run.id}</title>
</head>
<body style="background:#070d19;color:#f1f5f9;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Inter,sans-serif;margin:0;padding:32px;">
  <div style="max-width:980px;margin:0 auto;">
    <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;margin-bottom:24px;">
      <div>
        <div style="color:#06b6d4;font-size:12px;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;">TestPilot QA Standalone Execution Report</div>
        <h1 style="margin:6px 0 4px;font-size:28px;">{html.escape(run.suite_name)} — Run #{run.id}</h1>
        <div style="color:#94a3b8;font-size:13px;">Target mode: <strong>{html.escape(run.target_mode.upper())}</strong> · Started: {html.escape((run.started_at or datetime.now(timezone.utc)).isoformat())}</div>
      </div>
      <div style="background:#131f37;border:1px solid rgba(148,163,184,0.2);border-radius:12px;padding:12px 18px;text-align:right;">
        <div style="font-size:11px;color:#94a3b8;">PASS RATE</div>
        <div style="font-size:28px;font-weight:800;color:{'#10b981' if pass_rate==100 else '#f43f5e'};">{pass_rate:.1f}%</div>
      </div>
    </div>
    <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:24px;">
      <div style="background:#131f37;padding:14px;border-radius:10px;border:1px solid rgba(148,163,184,0.14);"><div style="font-size:11px;color:#94a3b8;">TOTAL</div><div style="font-size:22px;font-weight:700;">{run.total_tests}</div></div>
      <div style="background:#131f37;padding:14px;border-radius:10px;border:1px solid rgba(148,163,184,0.14);"><div style="font-size:11px;color:#94a3b8;">PASSED</div><div style="font-size:22px;font-weight:700;color:#10b981;">{run.passed_tests}</div></div>
      <div style="background:#131f37;padding:14px;border-radius:10px;border:1px solid rgba(148,163,184,0.14);"><div style="font-size:11px;color:#94a3b8;">FAILED / ERROR</div><div style="font-size:22px;font-weight:700;color:#f43f5e;">{run.failed_tests + run.error_tests}</div></div>
      <div style="background:#131f37;padding:14px;border-radius:10px;border:1px solid rgba(148,163,184,0.14);"><div style="font-size:11px;color:#94a3b8;">DURATION</div><div style="font-size:22px;font-weight:700;color:#38bdf8;">{run.duration_ms:.0f} ms</div></div>
    </div>
    {"".join(cards_html)}
  </div>
</body>
</html>"""


def generate_github_actions_yaml(suite: TestSuite) -> str:
    slug = "".join(c if c.isalnum() else "-" for c in suite.name.lower()).strip("-")
    return f"""name: TestPilot QA — {suite.name}

on:
  push:
    branches: [ main ]
  pull_request:
    branches: [ main ]
  workflow_dispatch:

jobs:
  qa-automation:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout repository
        uses: actions/checkout@v4

      - name: Set up Python 3.11
        uses: actions/setup-python@v5
        with:
          python-version: "3.11"

      - name: Install dependencies & Chromium
        run: |
          pip install -r backend/requirements.txt
          python -m playwright install --with-deps chromium

      - name: Run TestPilot QA Suite (JUnit XML export)
        working-directory: backend
        run: |
          pytest --junitxml=testpilot-{slug}.xml

      - name: Upload Test Results & Screenshots
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: testpilot-qa-report-{slug}
          path: |
            backend/testpilot-{slug}.xml
            backend/data/screenshots/
"""


def generate_pytest_snippet(suite: TestSuite) -> str:
    lines = [
        f'"""Auto-generated Pytest snippet for suite: {suite.name}"""',
        "import httpx",
        "from playwright.sync_api import sync_playwright",
        "",
        'BASE_URL = "http://127.0.0.1:8000"',
        "",
    ]
    for tc in suite.test_cases:
        fn = "test_" + "".join(c if c.isalnum() else "_" for c in tc.name.lower()).strip("_")[:48]
        if tc.test_type == "api":
            method = str(tc.config.get("method", "GET")).lower()
            url = str(tc.config.get("url", "/shopflow/api/products"))
            body = tc.config.get("body")
            lines.append(f"def {fn}():")
            lines.append(f'    """[{tc.priority} · {tc.category}] {tc.name}"""')
            if body is not None and method in ("post", "put", "patch"):
                lines.append(f"    res = httpx.{method}(BASE_URL + {url!r}, json={body!r})")
            else:
                lines.append(f"    res = httpx.{method}(BASE_URL + {url!r})")
            for a in tc.config.get("assertions") or []:
                if a.get("type") == "status_code":
                    lines.append(f"    assert res.status_code == {a.get('expected')!r}")
                elif a.get("type") == "json_equals":
                    lines.append(f"    assert res.json().get({a.get('target')!r}) == {a.get('expected')!r}")
                elif a.get("type") == "json_exists":
                    lines.append(f"    assert {a.get('target')!r} in res.text")
            lines.append("")
        else:
            lines.append(f"def {fn}():")
            lines.append(f'    """[{tc.priority} · {tc.category}] {tc.name}"""')
            lines.append("    with sync_playwright() as p:")
            lines.append("        browser = p.chromium.launch(headless=True)")
            lines.append("        page = browser.new_page()")
            for s in tc.config.get("steps") or []:
                act = s.get("action")
                tgt = s.get("target", "")
                val = s.get("value", "")
                if act == "goto":
                    lines.append(f"        page.goto(BASE_URL + {tgt!r})")
                elif act == "fill":
                    lines.append(f"        page.locator({tgt!r}).fill({val!r})")
                elif act == "click":
                    lines.append(f"        page.locator({tgt!r}).click()")
                elif act == "assert_visible":
                    lines.append(f"        assert page.locator({tgt!r}).is_visible()")
                elif act == "assert_text":
                    lines.append(f"        assert {val!r}.lower() in page.locator({tgt!r}).inner_text().lower()")
            lines.append("        browser.close()")
            lines.append("")
    return "\n".join(lines)
