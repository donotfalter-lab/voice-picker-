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
