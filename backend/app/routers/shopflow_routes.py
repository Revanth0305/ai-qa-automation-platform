from __future__ import annotations

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas import FaultStateOut, FaultStateUpdate
from ..services import shopflow

router = APIRouter(tags=["shopflow"])


def _extract_bearer(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return None


@router.get("/shopflow", response_class=HTMLResponse)
def shopflow_catalog_page(db: Session = Depends(get_db)):
    state = shopflow.get_or_create_fault_state(db)
    return HTMLResponse(shopflow.render_catalog_page(state))


@router.get("/shopflow/login", response_class=HTMLResponse)
def shopflow_login_page(db: Session = Depends(get_db)):
    state = shopflow.get_or_create_fault_state(db)
    return HTMLResponse(shopflow.render_login_page(state))


@router.get("/shopflow/checkout", response_class=HTMLResponse)
def shopflow_checkout_page(db: Session = Depends(get_db)):
    state = shopflow.get_or_create_fault_state(db)
    return HTMLResponse(shopflow.render_checkout_page(state))


@router.get("/shopflow/api/products")
def shopflow_products(
    q: str = Query(default=""),
    category: str = Query(default=""),
    db: Session = Depends(get_db),
):
    state = shopflow.get_or_create_fault_state(db)
    shopflow.apply_latency_if_enabled(state)

    items = list(shopflow.PRODUCTS)
    if category:
        items = [p for p in items if p["category"].lower() == category.lower()]

    if q.strip():
        if state.broken_search:
            items = []
        else:
            needle = q.strip().lower()
            items = [
                p
                for p in items
                if needle in p["name"].lower()
                or needle in p["description"].lower()
                or needle in p["category"].lower()
            ]

    return {
        "items": items,
        "total": len(items),
        "query": q,
        "fault_mode": state.mode,
    }


@router.post("/shopflow/api/auth/login")
async def shopflow_login(request: Request):
    body = await request.json()
    email = str(body.get("email", "")).strip().lower()
    password = str(body.get("password", ""))
    if not email or not password:
        return JSONResponse(status_code=400, content={"error": "Email and password are required."})
    if email == shopflow.DEMO_USER["email"] and password == shopflow.DEMO_PASSWORD:
        return {
            "token": shopflow.DEMO_TOKEN,
            "token_type": "bearer",
            "user": shopflow.DEMO_USER,
        }
    return JSONResponse(status_code=401, content={"error": "Invalid email or password."})


@router.get("/shopflow/api/auth/me")
def shopflow_me(authorization: str | None = Header(default=None)):
    token = _extract_bearer(authorization)
    if token != shopflow.DEMO_TOKEN:
        return JSONResponse(status_code=401, content={"error": "Authentication required."})
    return {"user": shopflow.DEMO_USER}


@router.post("/shopflow/api/cart/calculate")
async def shopflow_cart_calculate(request: Request, db: Session = Depends(get_db)):
    state = shopflow.get_or_create_fault_state(db)
    body = await request.json()
    summary, err = shopflow.calculate_cart(body.get("items") or [], body.get("coupon"), state)
    if err:
        return JSONResponse(status_code=400, content={"error": err})
    return summary


@router.get("/shopflow/api/orders")
def shopflow_get_orders(authorization: str | None = Header(default=None)):
    token = _extract_bearer(authorization)
    if token != shopflow.DEMO_TOKEN:
        return JSONResponse(status_code=401, content={"error": "Missing or invalid Bearer token."})
    orders = shopflow.list_orders()
    return {"orders": orders, "total": len(orders)}


@router.post("/shopflow/api/orders")
async def shopflow_create_order(
    request: Request,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    state = shopflow.get_or_create_fault_state(db)
    shopflow.apply_latency_if_enabled(state)

    token = _extract_bearer(authorization)
    if token != shopflow.DEMO_TOKEN:
        return JSONResponse(status_code=401, content={"error": "Missing or invalid Bearer token."})

    body = await request.json()
    status_code, content = shopflow.create_order(body, state)
    return JSONResponse(status_code=status_code, content=content)


def _fault_to_out(state) -> FaultStateOut:
    return FaultStateOut(
        broken_checkout=state.broken_checkout,
        invalid_discount=state.invalid_discount,
        slow_api=state.slow_api,
        order_500=state.order_500,
        missing_validation=state.missing_validation,
        broken_search=state.broken_search,
        latency_ms=state.latency_ms,
        mode=state.mode,
        active_faults=state.active_names(),
        updated_at=state.updated_at,
    )


@router.get("/api/shopflow/faults", response_model=FaultStateOut)
@router.get("/shopflow/api/faults", response_model=FaultStateOut)
def get_faults(db: Session = Depends(get_db)):
    return _fault_to_out(shopflow.get_or_create_fault_state(db))


@router.post("/api/shopflow/faults", response_model=FaultStateOut)
@router.patch("/api/shopflow/faults", response_model=FaultStateOut)
def update_faults(payload: FaultStateUpdate, db: Session = Depends(get_db)):
    state = shopflow.get_or_create_fault_state(db)
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(state, key, value)
    db.commit()
    db.refresh(state)
    return _fault_to_out(state)


@router.post("/api/shopflow/faults/reset", response_model=FaultStateOut)
def reset_faults(db: Session = Depends(get_db)):
    state = shopflow.get_or_create_fault_state(db)
    state.broken_checkout = False
    state.invalid_discount = False
    state.slow_api = False
    state.order_500 = False
    state.missing_validation = False
    state.broken_search = False
    state.latency_ms = 1200
    db.commit()
    db.refresh(state)
    return _fault_to_out(state)
