from __future__ import annotations

import hashlib
import html
import re
import time
import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..models import FaultState

DEMO_USER = {
    "id": 101,
    "email": "demo@shopflow.io",
    "name": "Avery Chen",
    "role": "qa_shopper",
}
DEMO_PASSWORD = "TestPilot123!"
DEMO_TOKEN = "sf_live_" + hashlib.sha256(b"shopflow-testpilot-demo-token").hexdigest()[:24]

PRODUCTS = [
    {
        "id": 1,
        "sku": "KB-MECH-01",
        "name": "Apex Mechanical Keyboard",
        "category": "peripherals",
        "price": 120.00,
        "stock": 24,
        "rating": 4.8,
        "description": "Hot-swappable tactile switches, anodized aluminum chassis, USB-C.",
    },
    {
        "id": 2,
        "sku": "MN-4K-27",
        "name": "Prism 27\" 4K Studio Monitor",
        "category": "displays",
        "price": 420.00,
        "stock": 9,
        "rating": 4.9,
        "description": "IPS color-accurate panel with 99% DCI-P3 and 90W USB-C power delivery.",
    },
    {
        "id": 3,
        "sku": "DK-USBC-11",
        "name": "Vector 11-in-1 USB-C Dock",
        "category": "accessories",
        "price": 89.00,
        "stock": 42,
        "rating": 4.6,
        "description": "Dual 4K HDMI, Gigabit Ethernet, SD 4.0 reader, and 100W pass-through.",
    },
    {
        "id": 4,
        "sku": "HD-ANC-PRO",
        "name": "QuietWave ANC Headphones",
        "category": "audio",
        "price": 249.00,
        "stock": 15,
        "rating": 4.7,
        "description": "Adaptive active noise cancellation with 38-hour battery life.",
    },
    {
        "id": 5,
        "sku": "MS-ERGO-02",
        "name": "Glide Pro Ergonomic Mouse",
        "category": "peripherals",
        "price": 75.00,
        "stock": 31,
        "rating": 4.5,
        "description": "Precision 8000 DPI sensor, silent clicks, Bluetooth and 2.4GHz.",
    },
    {
        "id": 6,
        "sku": "ST-LAPT-AL",
        "name": "Arc Aluminum Laptop Stand",
        "category": "accessories",
        "price": 59.00,
        "stock": 50,
        "rating": 4.7,
        "description": "Height-adjustable ventilated riser for 13\" to 17\" laptops.",
    },
]

COUPONS = {
    "SAVE10": {"type": "percent", "value": 10, "max_discount": 200.0},
    "SAVE20": {"type": "percent", "value": 20, "max_discount": 100.0},
    "FLAT25": {"type": "flat", "value": 25.0, "max_discount": 25.0},
}

# In-memory recent orders for demo sessions
_ORDERS: list[dict] = [
    {
        "order_id": "ORD-1001",
        "customer_name": "Avery Chen",
        "customer_email": "demo@shopflow.io",
        "items": [{"product_id": 1, "name": "Apex Mechanical Keyboard", "qty": 1, "price": 120.0}],
        "coupon": "SAVE10",
        "subtotal": 120.0,
        "discount": 12.0,
        "total": 108.0,
        "status": "confirmed",
        "created_at": "2026-12-20T10:15:00Z",
    }
]


def get_or_create_fault_state(db: Session) -> FaultState:
    state = db.get(FaultState, 1)
    if state is None:
        state = FaultState(id=1)
        db.add(state)
        db.commit()
        db.refresh(state)
    return state


def apply_latency_if_enabled(state: FaultState) -> None:
    if state.slow_api:
        delay_sec = min(max(state.latency_ms, 100), 4000) / 1000.0
        time.sleep(delay_sec)


def calculate_cart(items: list[dict], coupon: str | None, state: FaultState) -> tuple[dict | None, str | None]:
    product_map = {p["id"]: p for p in PRODUCTS}
    resolved_items = []
    subtotal = 0.0

    for item in items or []:
        pid = int(item.get("product_id", 1))
        qty = int(item.get("qty", 1))
        if qty <= 0 or qty > 100:
            return None, "Quantity must be between 1 and 100."
        product = product_map.get(pid)
        if not product:
            return None, f"Product {pid} not found."
        line_total = round(product["price"] * qty, 2)
        subtotal += line_total
        resolved_items.append(
            {
                "product_id": pid,
                "name": product["name"],
                "qty": qty,
                "unit_price": product["price"],
                "line_total": line_total,
            }
        )

    subtotal = round(subtotal, 2)
    discount = 0.0
    normalized_coupon = (coupon or "").strip().upper()
    if normalized_coupon:
        rule = COUPONS.get(normalized_coupon)
        if not rule:
            return None, f"Invalid coupon code: {normalized_coupon}"
        if rule["type"] == "percent":
            discount = round(subtotal * (rule["value"] / 100.0), 2)
            discount = min(discount, rule["max_discount"])
        else:
            discount = min(rule["value"], subtotal)

        # FAULT INJECTION: invalid_discount adds a surcharge instead of subtracting discount!
        if state.invalid_discount:
            discount = round(-abs(discount), 2)

    total = round(max(0.0, subtotal - discount), 2)
    return (
        {
            "items": resolved_items,
            "coupon": normalized_coupon or None,
            "subtotal": subtotal,
            "discount": discount,
            "total": total,
            "currency": "USD",
            "fault_applied": "invalid_discount" if (state.invalid_discount and normalized_coupon) else None,
        },
        None,
    )


def sanitize_text(value: str) -> str:
    # Strip HTML tags and script vectors
    cleaned = re.sub(r"<[^>]+>", "", value or "")
    return html.escape(cleaned.strip(), quote=True)


def list_orders() -> list[dict]:
    return list(_ORDERS[-25:])


def create_order(payload: dict, state: FaultState) -> tuple[int, dict]:
    items = payload.get("items") or [{"product_id": 1, "qty": 1}]
    coupon = payload.get("coupon")
    customer_name = sanitize_text(str(payload.get("customer_name", "")))
    customer_email = str(payload.get("customer_email", "")).strip()
    shipping_address = sanitize_text(str(payload.get("shipping_address", "")))

    if state.order_500:
        return 500, {
            "error": "Payment gateway timeout — upstream processor returned 500",
            "code": "PG_500",
            "fault_injected": "order_500",
        }

    if not state.missing_validation:
        if not customer_name or len(customer_name) < 2:
            return 400, {"error": "Customer name is required (min 2 characters).", "field": "customer_name"}
        if not customer_email or "@" not in customer_email or "." not in customer_email:
            return 400, {"error": "A valid customer email is required.", "field": "customer_email"}
        if not shipping_address or len(shipping_address) < 5:
            return 400, {"error": "Shipping address is required (min 5 characters).", "field": "shipping_address"}
        raw_name = str(payload.get("customer_name", ""))
        if "<script" in raw_name.lower() or "javascript:" in raw_name.lower():
            return 400, {"error": "Invalid characters detected in customer name.", "field": "customer_name"}

    summary, err = calculate_cart(items, coupon, state)
    if err:
        return 400, {"error": err, "field": "coupon" if "coupon" in err.lower() else "items"}

    order = {
        "order_id": f"ORD-{uuid.uuid4().hex[:6].upper()}",
        "customer_name": customer_name or "Anonymous (Unvalidated)",
        "customer_email": customer_email or "missing@unvalidated",
        "shipping_address": shipping_address or "N/A",
        "items": summary["items"],
        "coupon": summary["coupon"],
        "subtotal": summary["subtotal"],
        "discount": summary["discount"],
        "total": summary["total"],
        "status": "confirmed",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    _ORDERS.append(order)
    if len(_ORDERS) > 100:
        del _ORDERS[:-100]
    return 201, order


def _common_head(title: str, state: FaultState) -> str:
    active = state.active_names()
    if active:
        badge_text = "FAULT ACTIVE: " + ", ".join(active).upper()
        badge_cls = "badge-fault"
    else:
        badge_text = "HEALTHY MODE"
        badge_cls = "badge-healthy"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(title)} — ShopFlow Demo Target</title>
  <style>
    :root {{
      --bg: #08101e; --surface: #101b30; --card: #15233d; --border: rgba(148,163,184,0.18);
      --text: #f1f5f9; --muted: #94a3b8; --accent: #06b6d4; --green: #10b981; --red: #f43f5e; --amber: #f59e0b;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Inter, sans-serif;
      background: radial-gradient(circle at 10% 0%, rgba(6,182,212,0.10), transparent 40%), var(--bg);
      color: var(--text); min-height: 100vh;
    }}
    header {{
      display: flex; align-items: center; justify-content: space-between;
      padding: 16px 28px; background: rgba(11,18,34,0.92);
      border-bottom: 1px solid var(--border); position: sticky; top: 0; z-index: 10;
    }}
    .brand {{ display: flex; align-items: center; gap: 10px; font-weight: 700; font-size: 18px; color: #fff; text-decoration: none; }}
    .brand-dot {{ width: 12px; height: 12px; border-radius: 4px; background: linear-gradient(135deg, #06b6d4, #6366f1); }}
    nav {{ display: flex; align-items: center; gap: 18px; }}
    nav a {{ color: var(--muted); text-decoration: none; font-size: 14px; font-weight: 500; }}
    nav a:hover {{ color: #fff; }}
    .badge {{ padding: 5px 11px; border-radius: 999px; font-size: 11px; font-weight: 700; letter-spacing: 0.04em; }}
    .badge-healthy {{ background: rgba(16,185,129,0.16); color: #34d399; border: 1px solid rgba(16,185,129,0.35); }}
    .badge-fault {{ background: rgba(244,63,94,0.18); color: #fb7185; border: 1px solid rgba(244,63,94,0.45); }}
    main {{ max-width: 1080px; margin: 0 auto; padding: 28px 24px 64px; }}
    .btn {{
      display: inline-flex; align-items: center; justify-content: center; gap: 8px;
      background: var(--accent); color: #04131c; border: none; border-radius: 8px;
      padding: 10px 16px; font-weight: 700; font-size: 14px; cursor: pointer;
    }}
    .btn:hover {{ filter: brightness(1.08); }}
    .btn-ghost {{ background: rgba(148,163,184,0.12); color: var(--text); border: 1px solid var(--border); }}
    .btn-danger {{ background: var(--red); color: #fff; }}
    input, select, textarea {{
      width: 100%; background: #0a1221; border: 1px solid var(--border); color: var(--text);
      padding: 10px 12px; border-radius: 8px; font-size: 14px; outline: none;
    }}
    input:focus {{ border-color: var(--accent); }}
    .card {{ background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 20px; }}
    .alert {{ padding: 12px 14px; border-radius: 10px; font-size: 14px; margin-top: 12px; display: none; }}
    .alert.show {{ display: block; }}
    .alert-error {{ background: rgba(244,63,94,0.15); border: 1px solid rgba(244,63,94,0.4); color: #fda4af; }}
    .alert-success {{ background: rgba(16,185,129,0.15); border: 1px solid rgba(16,185,129,0.4); color: #6ee7b7; }}
    .alert-warn {{ background: rgba(245,158,11,0.15); border: 1px solid rgba(245,158,11,0.4); color: #fcd34d; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(290px, 1fr)); gap: 18px; margin-top: 22px; }}
    .price {{ font-size: 20px; font-weight: 700; color: #38bdf8; }}
    .muted {{ color: var(--muted); font-size: 13px; }}
    .pill {{ display: inline-block; padding: 3px 8px; border-radius: 6px; background: rgba(6,182,212,0.14); color: #67e8f9; font-size: 11px; font-weight: 600; text-transform: uppercase; }}
    label {{ display: block; font-size: 12px; color: var(--muted); font-weight: 600; margin-bottom: 6px; text-transform: uppercase; letter-spacing: 0.04em; }}
    .field {{ margin-bottom: 14px; }}
  </style>
</head>
<body>
  <header>
    <a class="brand" href="/shopflow"><span class="brand-dot"></span>ShopFlow <span class="muted" style="font-weight:500;">Target App</span></a>
    <nav>
      <a href="/shopflow">Catalog</a>
      <a href="/shopflow/checkout">Checkout (<span id="cart-count">1</span>)</a>
      <a href="/shopflow/login">Sign In</a>
      <span id="fault-badge" class="badge {badge_cls}">{html.escape(badge_text)}</span>
    </nav>
  </header>
"""


def render_catalog_page(state: FaultState) -> str:
    head = _common_head("Product Catalog", state)
    return head + """
  <main>
    <div style="display:flex;justify-content:space-between;align-items:flex-end;flex-wrap:wrap;gap:14px;">
      <div>
        <h1 style="font-size:28px;font-weight:800;">ShopFlow Hardware Store</h1>
        <p class="muted" style="margin-top:4px;">Safe sandboxed e-commerce target instrumented for TestPilot QA Playwright &amp; API runs.</p>
      </div>
      <div style="display:flex;gap:8px;min-width:340px;">
        <input id="search-input" type="text" placeholder="Search keyboard, monitor, headphones..." />
        <button id="search-btn" class="btn" type="button">Search</button>
      </div>
    </div>

    <div id="catalog-banner" class="alert alert-warn"></div>
    <div id="products-grid" class="grid"></div>
    <div id="empty-state" class="card" style="display:none;margin-top:22px;text-align:center;">
      <p style="font-size:16px;font-weight:600;">No products found matching your search.</p>
      <p class="muted" style="margin-top:6px;">Try searching for "keyboard", "monitor", or "dock".</p>
    </div>
  </main>
  <script>
    function getCart() {
      try {
        const c = JSON.parse(localStorage.getItem('sf_cart') || '[]');
        return c.length ? c : [{product_id: 1, name: 'Apex Mechanical Keyboard', price: 120, qty: 1}];
      } catch { return [{product_id: 1, name: 'Apex Mechanical Keyboard', price: 120, qty: 1}]; }
    }
    function updateBadge() {
      const total = getCart().reduce((s, i) => s + (i.qty || 1), 0);
      document.getElementById('cart-count').textContent = total;
    }
    function addToCart(p) {
      const cart = getCart();
      const ex = cart.find(i => i.product_id === p.id);
      if (ex) ex.qty += 1; else cart.push({product_id: p.id, name: p.name, price: p.price, qty: 1});
      localStorage.setItem('sf_cart', JSON.stringify(cart));
      updateBadge();
      const banner = document.getElementById('catalog-banner');
      banner.className = 'alert alert-success show';
      banner.textContent = `Added "${p.name}" to cart.`;
    }
    async function loadProducts(q = '') {
      const res = await fetch('/shopflow/api/products?q=' + encodeURIComponent(q));
      const data = await res.json();
      const grid = document.getElementById('products-grid');
      const empty = document.getElementById('empty-state');
      grid.innerHTML = '';
      if (!data.items || data.items.length === 0) {
        empty.style.display = 'block';
        return;
      }
      empty.style.display = 'none';
      data.items.forEach(p => {
        const el = document.createElement('div');
        el.className = 'card';
        el.dataset.testid = 'product-card-' + p.id;
        el.innerHTML = `
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
            <span class="pill">${p.category}</span>
            <span class="muted">★ ${p.rating}</span>
          </div>
          <h3 style="font-size:17px;font-weight:700;margin-bottom:6px;">${p.name}</h3>
          <p class="muted" style="min-height:38px;margin-bottom:14px;">${p.description}</p>
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <span class="price">$${p.price.toFixed(2)}</span>
            <button class="btn" data-testid="add-to-cart-${p.id}" type="button">Add to Cart</button>
          </div>
        `;
        el.querySelector('button').onclick = () => addToCart(p);
        grid.appendChild(el);
      });
    }
    document.getElementById('search-btn').onclick = () => loadProducts(document.getElementById('search-input').value);
    document.getElementById('search-input').addEventListener('keydown', e => {
      if (e.key === 'Enter') loadProducts(e.target.value);
    });
    updateBadge();
    loadProducts('');
  </script>
</body></html>"""


def render_login_page(state: FaultState) -> str:
    head = _common_head("Sign In", state)
    return head + """
  <main style="max-width:460px;margin-top:42px;">
    <div class="card">
      <h1 style="font-size:24px;font-weight:800;margin-bottom:6px;">Sign in to ShopFlow</h1>
      <p class="muted" style="margin-bottom:20px;">Demo credentials: <code style="color:#67e8f9;">demo@shopflow.io</code> / <code style="color:#67e8f9;">TestPilot123!</code></p>
      <form id="login-form">
        <div class="field">
          <label for="email">Email Address</label>
          <input id="email" name="email" type="email" placeholder="demo@shopflow.io" autocomplete="username" />
        </div>
        <div class="field">
          <label for="password">Password</label>
          <input id="password" name="password" type="password" placeholder="Enter password" autocomplete="current-password" />
        </div>
        <button id="login-btn" class="btn" type="submit" style="width:100%;margin-top:6px;">Sign In</button>
      </form>
      <div id="login-error" class="alert alert-error"></div>
      <div id="login-success" class="alert alert-success"></div>
    </div>
  </main>
  <script>
    document.getElementById('login-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const errBox = document.getElementById('login-error');
      const okBox = document.getElementById('login-success');
      errBox.classList.remove('show');
      okBox.classList.remove('show');
      const email = document.getElementById('email').value.trim();
      const password = document.getElementById('password').value;
      const res = await fetch('/shopflow/api/auth/login', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({email, password}),
      });
      const data = await res.json();
      if (!res.ok) {
        errBox.textContent = data.error || 'Invalid email or password';
        errBox.classList.add('show');
        return;
      }
      localStorage.setItem('sf_token', data.token);
      okBox.textContent = 'Welcome back, ' + data.user.name + '! Redirecting to checkout...';
      okBox.classList.add('show');
      setTimeout(() => { window.location.href = '/shopflow/checkout'; }, 400);
    });
  </script>
</body></html>"""


def render_checkout_page(state: FaultState) -> str:
    head = _common_head("Checkout", state)
    faults_json = (
        "{"
        f"broken_checkout: {'true' if state.broken_checkout else 'false'}, "
        f"invalid_discount: {'true' if state.invalid_discount else 'false'}, "
        f"missing_validation: {'true' if state.missing_validation else 'false'}, "
        f"order_500: {'true' if state.order_500 else 'false'}"
        "}"
    )
    return head + f"""
  <main>
    <h1 style="font-size:26px;font-weight:800;margin-bottom:6px;">Checkout</h1>
    <p class="muted" style="margin-bottom:22px;">Complete your simulated order or apply promo code <code style="color:#67e8f9;">SAVE10</code> (10% off).</p>

    <div style="display:grid;grid-template-columns:1.25fr 0.9fr;gap:22px;align-items:start;">
      <div class="card">
        <h2 style="font-size:17px;font-weight:700;margin-bottom:14px;">Shipping Information</h2>
        <div class="field">
          <label for="customer-name">Full Name</label>
          <input id="customer-name" type="text" placeholder="Avery Chen" />
        </div>
        <div class="field">
          <label for="customer-email">Email</label>
          <input id="customer-email" type="email" placeholder="demo@shopflow.io" />
        </div>
        <div class="field">
          <label for="customer-address">Shipping Address</label>
          <input id="customer-address" type="text" placeholder="742 Evergreen Terrace, Austin TX" />
        </div>
        <button id="submit-order-btn" class="btn" type="button" style="width:100%;margin-top:8px;">Place Order</button>
        <div id="checkout-error" class="alert alert-error"></div>
        <div id="order-confirmation" class="alert alert-success"></div>
      </div>

      <div class="card">
        <h2 style="font-size:17px;font-weight:700;margin-bottom:14px;">Order Summary</h2>
        <div id="cart-items" style="margin-bottom:14px;"></div>
        <div style="display:flex;gap:8px;margin-bottom:10px;">
          <input id="coupon-input" type="text" placeholder="Promo code (e.g. SAVE10)" />
          <button id="apply-coupon-btn" class="btn btn-ghost" type="button">Apply</button>
        </div>
        <div id="coupon-message" class="alert alert-warn" style="margin-top:6px;margin-bottom:12px;"></div>
        <div style="border-top:1px solid var(--border);padding-top:12px;display:flex;flex-direction:column;gap:8px;font-size:14px;">
          <div style="display:flex;justify-content:space-between;"><span class="muted">Subtotal</span><span id="subtotal-amount">$120.00</span></div>
          <div style="display:flex;justify-content:space-between;"><span class="muted">Discount</span><span id="discount-amount">$0.00</span></div>
          <div style="display:flex;justify-content:space-between;font-size:18px;font-weight:800;border-top:1px solid var(--border);padding-top:10px;">
            <span>Total</span><span id="order-total" style="color:#38bdf8;">$120.00</span>
          </div>
        </div>
      </div>
    </div>
  </main>
  <script>
    const ACTIVE_FAULTS = {faults_json};
    let appliedCoupon = '';
    const DEMO_TOKEN = '{DEMO_TOKEN}';

    function getCart() {{
      try {{
        const c = JSON.parse(localStorage.getItem('sf_cart') || '[]');
        return c.length ? c : [{{product_id: 1, name: 'Apex Mechanical Keyboard', price: 120, qty: 1}}];
      }} catch {{ return [{{product_id: 1, name: 'Apex Mechanical Keyboard', price: 120, qty: 1}}]; }}
    }}

    async function refreshSummary(coupon = '') {{
      const items = getCart().map(i => ({{product_id: i.product_id, qty: i.qty || 1}}));
      const itemsBox = document.getElementById('cart-items');
      itemsBox.innerHTML = getCart().map(i =>
        `<div style="display:flex;justify-content:space-between;margin-bottom:8px;font-size:14px;">
           <span>${{i.name}} × ${{i.qty || 1}}</span>
           <span>$${{(i.price * (i.qty || 1)).toFixed(2)}}</span>
         </div>`
      ).join('');
      const res = await fetch('/shopflow/api/cart/calculate', {{
        method: 'POST',
        headers: {{'Content-Type': 'application/json'}},
        body: JSON.stringify({{items, coupon}}),
      }});
      const data = await res.json();
      const msg = document.getElementById('coupon-message');
      if (!res.ok) {{
        msg.className = 'alert alert-error show';
        msg.textContent = data.error || 'Invalid coupon';
        return;
      }}
      appliedCoupon = coupon;
      document.getElementById('subtotal-amount').textContent = '$' + data.subtotal.toFixed(2);
      const discText = data.discount < 0 ? '+$' + Math.abs(data.discount).toFixed(2) + ' (SURCHARGE BUG)' : '-$' + data.discount.toFixed(2);
      document.getElementById('discount-amount').textContent = coupon ? discText : '$0.00';
      document.getElementById('order-total').textContent = '$' + data.total.toFixed(2);
      if (coupon) {{
        msg.className = data.discount < 0 ? 'alert alert-error show' : 'alert alert-success show';
        msg.textContent = data.discount < 0
          ? `BUG: Coupon ${{coupon}} increased total to $${{data.total.toFixed(2)}}!`
          : `Coupon ${{coupon}} applied! Saved $${{data.discount.toFixed(2)}}.`;
      }}
    }}

    document.getElementById('apply-coupon-btn').onclick = () => {{
      const code = document.getElementById('coupon-input').value.trim().toUpperCase();
      refreshSummary(code);
    }};

    document.getElementById('submit-order-btn').onclick = async () => {{
      const errBox = document.getElementById('checkout-error');
      const okBox = document.getElementById('order-confirmation');
      errBox.classList.remove('show');
      okBox.classList.remove('show');

      if (ACTIVE_FAULTS.broken_checkout) {{
        console.error("TypeError: Cannot read properties of null (reading 'submitOrder') at CheckoutController.js:142");
        const btn = document.getElementById('submit-order-btn');
        btn.textContent = 'Processing... (Unresponsive)';
        btn.style.background = '#f43f5e';
        btn.style.color = '#ffffff';
        return;
      }}

      const payload = {{
        customer_name: document.getElementById('customer-name').value.trim(),
        customer_email: document.getElementById('customer-email').value.trim(),
        shipping_address: document.getElementById('customer-address').value.trim(),
        items: getCart().map(i => ({{product_id: i.product_id, qty: i.qty || 1}})),
        coupon: appliedCoupon || document.getElementById('coupon-input').value.trim().toUpperCase(),
      }};

      const token = localStorage.getItem('sf_token') || DEMO_TOKEN;
      const res = await fetch('/shopflow/api/orders', {{
        method: 'POST',
        headers: {{'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token}},
        body: JSON.stringify(payload),
      }});
      const data = await res.json();
      if (!res.ok) {{
        console.error('Order submission failed:', res.status, data.error);
        errBox.textContent = `HTTP ${{res.status}}: ${{data.error || 'Order failed'}}`;
        errBox.classList.add('show');
        return;
      }}
      okBox.textContent = `Order confirmed! ID: ${{data.order_id}} — Total: $${{data.total.toFixed(2)}}`;
      okBox.classList.add('show');
    }};

    document.getElementById('cart-count').textContent = getCart().reduce((s, i) => s + (i.qty || 1), 0);
    refreshSummary('');
  </script>
</body></html>"""
