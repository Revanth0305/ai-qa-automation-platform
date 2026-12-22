from __future__ import annotations

from sqlalchemy.orm import Session

from ..models import TestCase, TestSuite
from .shopflow import DEMO_PASSWORD, DEMO_TOKEN, DEMO_USER, get_or_create_fault_state


def seed_initial_data(db: Session) -> None:
    """Seed realistic ShopFlow UI, API, and Security suites on first boot."""
    get_or_create_fault_state(db)

    if db.query(TestSuite).count() > 0:
        return

    ui_suite = TestSuite(
        name="ShopFlow E2E Checkout (UI)",
        description="Headless Chromium Playwright suite exercising login, search, coupon math, checkout, and validation.",
        suite_type="ui",
        tags=["playwright", "e2e", "shopflow", "ui"],
    )
    api_suite = TestSuite(
        name="ShopFlow REST API Suite",
        description="Fast httpx multi-assertion suite verifying catalog SLA, search, discount math, auth, and order creation.",
        suite_type="api",
        tags=["httpx", "api", "regression", "sla"],
    )
    sec_suite = TestSuite(
        name="Auth & Security Smoke Suite",
        description="OWASP-aligned negative, boundary, and authorization checks against ShopFlow endpoints.",
        suite_type="api",
        tags=["security", "auth", "boundary"],
    )
    db.add_all([ui_suite, api_suite, sec_suite])
    db.flush()

    ui_cases = [
        TestCase(
            suite_id=ui_suite.id,
            name="Valid Login Redirects to Checkout",
            description="Sign in with demo credentials and verify success banner.",
            test_type="ui",
            category="positive",
            priority="P0",
            source="seeded",
            config={
                "steps": [
                    {"action": "goto", "target": "/shopflow/login"},
                    {"action": "fill", "target": "#email", "value": DEMO_USER["email"]},
                    {"action": "fill", "target": "#password", "value": DEMO_PASSWORD},
                    {"action": "click", "target": "#login-btn"},
                    {"action": "assert_visible", "target": "#login-success"},
                ]
            },
        ),
        TestCase(
            suite_id=ui_suite.id,
            name="Invalid Login Shows Error Banner",
            description="Verify wrong password produces clear rejection feedback.",
            test_type="ui",
            category="negative",
            priority="P1",
            source="seeded",
            config={
                "steps": [
                    {"action": "goto", "target": "/shopflow/login"},
                    {"action": "fill", "target": "#email", "value": DEMO_USER["email"]},
                    {"action": "fill", "target": "#password", "value": "WrongPass!"},
                    {"action": "click", "target": "#login-btn"},
                    {"action": "assert_text", "target": "#login-error", "value": "Invalid email or password"},
                ]
            },
        ),
        TestCase(
            suite_id=ui_suite.id,
            name="Product Search Finds Mechanical Keyboard",
            description="Search 'keyboard' on catalog page and verify matching product card renders.",
            test_type="ui",
            category="positive",
            priority="P1",
            source="seeded",
            config={
                "steps": [
                    {"action": "goto", "target": "/shopflow"},
                    {"action": "fill", "target": "#search-input", "value": "keyboard"},
                    {"action": "click", "target": "#search-btn"},
                    {"action": "assert_text", "target": "#products-grid", "value": "Apex Mechanical Keyboard"},
                ]
            },
        ),
        TestCase(
            suite_id=ui_suite.id,
            name="Apply SAVE10 Coupon Computes Exact $108 Total",
            description="Apply SAVE10 promo code on checkout and assert exact discounted total.",
            test_type="ui",
            category="positive",
            priority="P0",
            source="seeded",
            config={
                "steps": [
                    {"action": "goto", "target": "/shopflow/checkout"},
                    {"action": "fill", "target": "#coupon-input", "value": "SAVE10"},
                    {"action": "click", "target": "#apply-coupon-btn"},
                    {"action": "assert_text", "target": "#order-total", "value": "$108.00"},
                ]
            },
        ),
        TestCase(
            suite_id=ui_suite.id,
            name="Complete Order Happy Path Confirmation",
            description="Fill shipping details, submit order, verify confirmation banner & clean console.",
            test_type="ui",
            category="positive",
            priority="P0",
            source="seeded",
            config={
                "steps": [
                    {"action": "goto", "target": "/shopflow/checkout"},
                    {"action": "fill", "target": "#customer-name", "value": "Avery Chen"},
                    {"action": "fill", "target": "#customer-email", "value": DEMO_USER["email"]},
                    {"action": "fill", "target": "#customer-address", "value": "742 Evergreen Terrace, Austin TX"},
                    {"action": "click", "target": "#submit-order-btn"},
                    {"action": "assert_visible", "target": "#order-confirmation"},
                    {"action": "assert_text", "target": "#order-confirmation", "value": "Order confirmed"},
                    {"action": "assert_console_clean", "target": ""},
                ]
            },
        ),
        TestCase(
            suite_id=ui_suite.id,
            name="Empty Checkout Form Triggers Validation Error",
            description="Submitting checkout without shipping fields displays validation banner.",
            test_type="ui",
            category="negative",
            priority="P1",
            source="seeded",
            config={
                "steps": [
                    {"action": "goto", "target": "/shopflow/checkout"},
                    {"action": "click", "target": "#submit-order-btn"},
                    {"action": "assert_visible", "target": "#checkout-error"},
                ]
            },
        ),
    ]

    api_cases = [
        TestCase(
            suite_id=api_suite.id,
            name="List Products & Latency SLA (<500ms)",
            description="Verify catalog endpoint returns 6 products in JSON under 500ms.",
            test_type="api",
            category="positive",
            priority="P0",
            source="seeded",
            config={
                "method": "GET",
                "url": "/shopflow/api/products",
                "headers": {},
                "assertions": [
                    {"type": "status_code", "operator": "eq", "expected": 200},
                    {"type": "response_time_ms", "operator": "lte", "expected": 500},
                    {"type": "header_contains", "target": "content-type", "expected": "application/json"},
                    {"type": "json_equals", "target": "total", "expected": 6},
                ],
            },
        ),
        TestCase(
            suite_id=api_suite.id,
            name="Search Products Filters by Keyword",
            description="Query 'monitor' returns matching 4K studio monitor.",
            test_type="api",
            category="positive",
            priority="P1",
            source="seeded",
            config={
                "method": "GET",
                "url": "/shopflow/api/products?q=monitor",
                "headers": {},
                "assertions": [
                    {"type": "status_code", "operator": "eq", "expected": 200},
                    {"type": "json_equals", "target": "total", "expected": 1},
                    {"type": "json_contains", "target": "items.0.name", "expected": "Monitor"},
                ],
            },
        ),
        TestCase(
            suite_id=api_suite.id,
            name="Coupon SAVE10 Deducts Exactly 10%",
            description="Cart calculation returns discount=12.0 and total=108.0 for keyboard.",
            test_type="api",
            category="positive",
            priority="P0",
            source="seeded",
            config={
                "method": "POST",
                "url": "/shopflow/api/cart/calculate",
                "headers": {"Content-Type": "application/json"},
                "body": {"items": [{"product_id": 1, "qty": 1}], "coupon": "SAVE10"},
                "assertions": [
                    {"type": "status_code", "operator": "eq", "expected": 200},
                    {"type": "json_equals", "target": "subtotal", "expected": 120.0},
                    {"type": "json_equals", "target": "discount", "expected": 12.0},
                    {"type": "json_equals", "target": "total", "expected": 108.0},
                ],
            },
        ),
        TestCase(
            suite_id=api_suite.id,
            name="Valid Login Returns Typed Bearer Token",
            description="Authenticate demo user and verify token string type.",
            test_type="api",
            category="positive",
            priority="P0",
            source="seeded",
            config={
                "method": "POST",
                "url": "/shopflow/api/auth/login",
                "headers": {"Content-Type": "application/json"},
                "body": {"email": DEMO_USER["email"], "password": DEMO_PASSWORD},
                "assertions": [
                    {"type": "status_code", "operator": "eq", "expected": 200},
                    {"type": "json_exists", "target": "token"},
                    {"type": "json_type", "target": "token", "expected": "string"},
                    {"type": "json_equals", "target": "user.email", "expected": DEMO_USER["email"]},
                ],
            },
        ),
        TestCase(
            suite_id=api_suite.id,
            name="Create Order Returns 201 & Confirmed Status",
            description="Authenticated order submission succeeds within 500ms SLA.",
            test_type="api",
            category="positive",
            priority="P0",
            source="seeded",
            config={
                "method": "POST",
                "url": "/shopflow/api/orders",
                "headers": {
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {DEMO_TOKEN}",
                },
                "body": {
                    "customer_name": "Avery Chen",
                    "customer_email": DEMO_USER["email"],
                    "shipping_address": "742 Evergreen Terrace, Austin TX",
                    "items": [{"product_id": 1, "qty": 1}],
                    "coupon": "SAVE10",
                },
                "assertions": [
                    {"type": "status_code", "operator": "eq", "expected": 201},
                    {"type": "response_time_ms", "operator": "lte", "expected": 500},
                    {"type": "json_exists", "target": "order_id"},
                    {"type": "json_equals", "target": "status", "expected": "confirmed"},
                    {"type": "json_equals", "target": "total", "expected": 108.0},
                ],
            },
        ),
        TestCase(
            suite_id=api_suite.id,
            name="Invalid Coupon Returns 400 Error",
            description="Verify unknown coupon is rejected cleanly.",
            test_type="api",
            category="negative",
            priority="P1",
            source="seeded",
            config={
                "method": "POST",
                "url": "/shopflow/api/cart/calculate",
                "headers": {"Content-Type": "application/json"},
                "body": {"items": [{"product_id": 1, "qty": 1}], "coupon": "NOPE99"},
                "assertions": [
                    {"type": "status_code", "operator": "eq", "expected": 400},
                    {"type": "json_exists", "target": "error"},
                ],
            },
        ),
    ]

    sec_cases = [
        TestCase(
            suite_id=sec_suite.id,
            name="Orders Endpoint Blocks Missing Auth (401)",
            description="Ensure GET /shopflow/api/orders requires Bearer token.",
            test_type="api",
            category="security",
            priority="P0",
            source="seeded",
            config={
                "method": "GET",
                "url": "/shopflow/api/orders",
                "headers": {},
                "assertions": [
                    {"type": "status_code", "operator": "eq", "expected": 401},
                    {"type": "json_exists", "target": "error"},
                ],
            },
        ),
        TestCase(
            suite_id=sec_suite.id,
            name="Order Submission Rejects Missing Customer Fields",
            description="Empty customer name/email payload must return HTTP 400.",
            test_type="api",
            category="negative",
            priority="P0",
            source="seeded",
            config={
                "method": "POST",
                "url": "/shopflow/api/orders",
                "headers": {
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {DEMO_TOKEN}",
                },
                "body": {"customer_name": "", "customer_email": "", "shipping_address": ""},
                "assertions": [
                    {"type": "status_code", "operator": "eq", "expected": 400},
                    {"type": "json_exists", "target": "error"},
                ],
            },
        ),
        TestCase(
            suite_id=sec_suite.id,
            name="Reject XSS Script Payload in Customer Name",
            description="Ensure script tags in customer_name are blocked.",
            test_type="api",
            category="security",
            priority="P0",
            source="seeded",
            config={
                "method": "POST",
                "url": "/shopflow/api/orders",
                "headers": {
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {DEMO_TOKEN}",
                },
                "body": {
                    "customer_name": "<script>alert(1)</script>",
                    "customer_email": DEMO_USER["email"],
                    "shipping_address": "742 Evergreen Terrace",
                },
                "assertions": [
                    {"type": "status_code", "operator": "eq", "expected": 400},
                ],
            },
        ),
        TestCase(
            suite_id=sec_suite.id,
            name="Zero Quantity Boundary Rejected",
            description="Ensure cart calculation rejects qty <= 0.",
            test_type="api",
            category="boundary",
            priority="P2",
            source="seeded",
            config={
                "method": "POST",
                "url": "/shopflow/api/cart/calculate",
                "headers": {"Content-Type": "application/json"},
                "body": {"items": [{"product_id": 1, "qty": 0}]},
                "assertions": [
                    {"type": "status_code", "operator": "eq", "expected": 400},
                ],
            },
        ),
    ]

    db.add_all(ui_cases + api_cases + sec_cases)
    db.commit()
