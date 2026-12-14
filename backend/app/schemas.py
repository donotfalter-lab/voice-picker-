"""Response shapes for the API.

FastAPI uses these to:
  - check every response matches (a missing or wrong-type field is an error,
    not a silent bad answer to the frontend),
  - drop any extra columns a query returns,
  - show the exact shapes on /docs.
Literal[...] lists the only allowed values, matching the CHECK constraints in
db/schema.sql.
"""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

OrderStatus = Literal["open", "picking", "complete"]
Zone = Literal["dry", "cooler", "freezer"]
SlotType = Literal["pick", "reserve"]
Unit = Literal["each", "case", "box"]


class OrderSummary(BaseModel):
    id: int
    order_number: str
    customer: str
    status: OrderStatus
    created_at: datetime
    line_count: int


class OrderLine(BaseModel):
    line_id: int
    sku: str
    name: str
    quantity: int


class OrderDetail(BaseModel):
    id: int
    order_number: str
    customer: str
    status: OrderStatus
    created_at: datetime
    lines: list[OrderLine]


class InventoryRow(BaseModel):
    code: str
    zone: Zone
    slot_type: SlotType
    check_digit: int
    pick_sequence: int | None  # None for reserve slots
    sku: str
    name: str
    quantity: int


class SlotContent(BaseModel):
    sku: str
    name: str
    unit: Unit
    quantity: int


class LocationDetail(BaseModel):
    code: str
    zone: Zone
    aisle: str
    bay: int
    level: int
    slot_type: SlotType
    check_digit: int
    pick_sequence: int | None  # None for reserve slots
    assigned_sku: str | None   # the item this pick slot is for; None if open or reserve
    contents: list[SlotContent]


class LineAllocationOut(BaseModel):
    order_line_id: int
    sku: str
    qty_ordered: int
    qty_allocated: int  # what the pick task asks for
    short_by: int       # qty_ordered - qty_allocated
    pick_task_id: int | None
    drop_requested: bool


class StartOrderResponse(BaseModel):
    order_id: int
    order_number: str
    status: OrderStatus
    lines: list[LineAllocationOut]


class ErrorOut(BaseModel):
    detail: str


class NextTask(BaseModel):
    """One stop for the picker. No check_digit field on purpose."""

    task_id: int
    qty_requested: int
    code: str
    zone: Zone
    aisle: str
    bay: int
    level: int
    pick_sequence: int
    sku: str
    name: str
    unit: Unit


class NextTaskResponse(BaseModel):
    order_id: int
    order_number: str
    picks_left: int          # pending picks, including this one
    task: NextTask | None    # None when nothing is left to pick


class VerifyLocationIn(BaseModel):
    check_digit: int


class VerifyLocationOut(BaseModel):
    ok: bool


class ConfirmIn(BaseModel):
    check_digit: int
    qty_picked: int


class ConfirmOut(BaseModel):
    task_id: int
    status: Literal["picked", "short"]
    qty_picked: int
    slot_quantity_left: int
    short_by: int        # this pick: requested - picked
    line_short_by: int   # the customer's line: ordered - picked (units not found)
    drop_requested: bool # a reach-truck drop is open for this slot
    order_complete: bool # that was the order's last pending pick
