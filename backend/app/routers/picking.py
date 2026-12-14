"""Picking routes. Thin on purpose: each one opens a transaction, calls one
function in app.picking, and shapes the answer. All rules live in picking.py.
PickError -> 400 and NotFound -> 404 are handled in main.py."""
from fastapi import APIRouter

from app import picking
from app.db import get_conn
from app.schemas import (
    ConfirmIn,
    ConfirmOut,
    ErrorOut,
    LineAllocationOut,
    NextTaskResponse,
    StartOrderResponse,
    VerifyLocationIn,
    VerifyLocationOut,
)

router = APIRouter(tags=["picking"])

ERRORS = {400: {"model": ErrorOut}, 404: {"model": ErrorOut}}


@router.post("/orders/{order_id}/start", response_model=StartOrderResponse, responses=ERRORS)
def start_order(order_id: int):
    """Create the pick tasks for an open order and set it to picking."""
    with get_conn() as conn:
        started = picking.start_order(conn, order_id)
    return StartOrderResponse(
        order_id=started.order_id,
        order_number=started.order_number,
        status=started.status,
        lines=[
            LineAllocationOut(
                order_line_id=a.order_line_id,
                sku=a.sku,
                qty_ordered=a.qty_ordered,
                qty_allocated=a.qty_allocated,
                short_by=a.short_by,
                pick_task_id=a.pick_task_id,
                drop_requested=a.drop_request_id is not None,
            )
            for a in started.lines
        ],
    )


@router.get("/orders/{order_id}/next-task", response_model=NextTaskResponse, responses=ERRORS)
def next_task(order_id: int):
    """Next pending pick in walking order, plus how many picks are left."""
    with get_conn() as conn:
        return picking.next_task(conn, order_id)


@router.post("/pick-tasks/{task_id}/verify-location", response_model=VerifyLocationOut, responses=ERRORS)
def verify_location(task_id: int, body: VerifyLocationIn):
    """Is the picker at the right slot? Body: {check_digit}."""
    with get_conn() as conn:
        return {"ok": picking.verify_location(conn, task_id, body.check_digit)}


@router.post("/pick-tasks/{task_id}/confirm", response_model=ConfirmOut, responses=ERRORS)
def confirm(task_id: int, body: ConfirmIn):
    """Record a pick and lower inventory. Body: {check_digit, qty_picked}."""
    with get_conn() as conn:
        return picking.confirm_pick(conn, task_id, body.check_digit, body.qty_picked)
