"""Picking rules. All business logic lives here; routes only call these.

How our floor works (see CLAUDE.md):
  - Each item has ONE pick slot on the walking path. Extra stock sits in
    reserve overhead and comes down by reach-truck drop. Pickers never go to
    reserve and never walk to a second slot for the same item.
  - A pick task never asks for more than the pick slot can give. If the slot
    can't cover the whole line, the task asks for what's there and a drop is
    requested for the pick slot; the line goes out short.

Every function takes an open connection and does NOT commit: the caller's
`with get_conn()` block commits everything at once, or rolls it all back.
Every rule here has at least one test in backend/tests/.
"""
from dataclasses import dataclass, field

import psycopg


class PickError(Exception):
    """A picker or request mistake (e.g. wrong check digit). The API turns it
    into a 400 with this message."""


class NotFound(Exception):
    """The order / task doesn't exist. The API turns it into a 404."""


@dataclass
class LineAllocation:
    """What allocation decided for one order line."""

    order_line_id: int
    sku: str
    qty_ordered: int
    qty_allocated: int  # what the pick task asks for (0 = no task created)
    pick_task_id: int | None
    drop_request_id: int | None  # open drop for the pick slot, if one was needed

    @property
    def short_by(self) -> int:
        return self.qty_ordered - self.qty_allocated


# --- Rule 1: allocation -----------------------------------------------------

def allocate_line(conn: psycopg.Connection, order_line_id: int) -> LineAllocation:
    """Create the pick task for one order line, at the item's pick slot.

    available = on hand in the pick slot
                - qty_requested of pending tasks already sent to that slot
    The task asks for min(ordered, available). If that's less than ordered,
    a drop is requested so the slot gets refilled from reserve.
    """
    # JOIN explained: order_lines only has item_id; join items for the sku.
    line = conn.execute(
        """
        SELECT ol.id, ol.order_id, ol.item_id, ol.quantity, i.sku
        FROM order_lines ol
        JOIN items i ON i.id = ol.item_id
        WHERE ol.id = %s
        """,
        (order_line_id,),
    ).fetchone()

    # The item's one pick slot.
    # LOCK (FOR UPDATE on the slot row): only one transaction at a time can be
    # allocating from this slot. A second order starting at the same moment
    # waits here until the first commits, then sees the first order's tasks
    # in the "claimed" query below. Without it, both would see the same free
    # cases and both would be promised them. This lock works even when the
    # slot has no inventory row yet (an empty slot can't be locked through
    # inventory).
    slot = conn.execute(
        "SELECT id AS location_id FROM locations WHERE item_id = %s AND slot_type = 'pick' FOR UPDATE",
        (line["item_id"],),
    ).fetchone()
    if slot is None:
        # No pick slot for this item: nothing to pick, nowhere to drop into.
        return LineAllocation(line["id"], line["sku"], line["quantity"], 0, None, None)

    # How much is in the slot.
    # LOCK (FOR UPDATE on the inventory row): a picker confirming a pick at
    # this slot updates this row (quantity down) and their task (no longer
    # pending) in one transaction. Holding this lock makes that confirm wait
    # until we're done, so we never read the quantity from before their pick
    # and the claimed total from after it (which would count their cases as
    # free again).
    inv = conn.execute(
        "SELECT quantity FROM inventory WHERE location_id = %s AND item_id = %s FOR UPDATE",
        (slot["location_id"], line["item_id"]),
    ).fetchone()
    on_hand = inv["quantity"] if inv else 0

    # Units in this slot already promised to other pickers. Runs after the
    # locks above, so it sees every task committed before we got them.
    claimed = conn.execute(
        """
        SELECT COALESCE(SUM(qty_requested), 0) AS claimed
        FROM pick_tasks
        WHERE location_id = %s AND item_id = %s AND status = 'pending'
        """,
        (slot["location_id"], line["item_id"]),
    ).fetchone()["claimed"]

    available = max(on_hand - claimed, 0)
    qty = min(line["quantity"], available)

    task_id = None
    if qty > 0:
        task_id = conn.execute(
            """
            INSERT INTO pick_tasks (order_id, order_line_id, location_id, item_id, qty_requested)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING id
            """,
            (line["order_id"], line["id"], slot["location_id"], line["item_id"], qty),
        ).fetchone()["id"]

    drop_id = None
    if qty < line["quantity"]:
        drop_id = request_drop(conn, line["item_id"], slot["location_id"], task_id)

    return LineAllocation(line["id"], line["sku"], line["quantity"], qty, task_id, drop_id)


def request_drop(
    conn: psycopg.Connection, item_id: int, pick_location_id: int, pick_task_id: int | None
) -> int | None:
    """Ask a reach-truck driver to refill a pick slot from reserve.

    Returns the open drop request's id, or None if there is nothing in
    reserve to drop (the item is simply out of stock).
    Reuses an already-open request for the same slot instead of piling up
    duplicates for the driver.
    """
    existing = conn.execute(
        "SELECT id FROM drop_requests WHERE to_location_id = %s AND status = 'open'",
        (pick_location_id,),
    ).fetchone()
    if existing:
        return existing["id"]

    # JOIN explained: inventory rows for this item, joined to locations so we
    # only count stock sitting in reserve slots.
    in_reserve = conn.execute(
        """
        SELECT COALESCE(SUM(inv.quantity), 0) AS qty
        FROM inventory inv
        JOIN locations l ON l.id = inv.location_id
        WHERE inv.item_id = %s AND l.slot_type = 'reserve'
        """,
        (item_id,),
    ).fetchone()["qty"]
    if in_reserve == 0:
        return None

    return conn.execute(
        """
        INSERT INTO drop_requests (item_id, to_location_id, pick_task_id)
        VALUES (%s, %s, %s)
        RETURNING id
        """,
        (item_id, pick_location_id, pick_task_id),
    ).fetchone()["id"]


# --- Rule 2: starting an order ----------------------------------------------

@dataclass
class StartedOrder:
    order_id: int
    order_number: str
    status: str
    lines: list[LineAllocation] = field(default_factory=list)


def start_order(conn: psycopg.Connection, order_id: int) -> StartedOrder:
    """Create the pick tasks for an open order and set it to 'picking'."""
    # LOCK (FOR UPDATE on the order row): if two people press "start" on the
    # same order at once, the second waits here, then sees status 'picking'
    # and gets a clear error. Without it, both would see 'open' and both would
    # try to create the same tasks (the second would crash on the
    # one-task-per-line rule, or worse, claim stock twice).
    order = conn.execute(
        "SELECT id, order_number, status FROM orders WHERE id = %s FOR UPDATE",
        (order_id,),
    ).fetchone()
    if order is None:
        raise NotFound(f"Order {order_id} not found")
    if order["status"] != "open":
        raise PickError(
            f"Order {order['order_number']} is already {order['status']}; only open orders can be started"
        )

    # Lines in item order, so every transaction locks pick slots in the same
    # order. If order A locked rice then napkins while order B locked napkins
    # then rice, each could end up waiting for the other forever (a deadlock;
    # Postgres would kill one of them with an error). Same order = no deadlock.
    lines = conn.execute(
        "SELECT id FROM order_lines WHERE order_id = %s ORDER BY item_id, id",
        (order_id,),
    ).fetchall()
    allocations = [allocate_line(conn, line["id"]) for line in lines]
    allocations.sort(key=lambda a: a.order_line_id)

    conn.execute("UPDATE orders SET status = 'picking' WHERE id = %s", (order_id,))
    # If no line had anything to pick, there's no walk: the order is done.
    status = "complete" if complete_if_done(conn, order_id) else "picking"
    return StartedOrder(order["id"], order["order_number"], status, allocations)


# --- Rule 3: next task --------------------------------------------------------

def next_task(conn: psycopg.Connection, order_id: int) -> dict:
    """The next pending pick in walking order, plus how many picks are left.

    Returns {"order_id", "order_number", "picks_left", "task"} where task is
    None when nothing is pending. picks_left counts the returned task too.
    The check digit is deliberately NOT selected: the picker must read it off
    the slot label, so the screen/voice must never be able to show it.
    No lock needed: this only reads, and a stale answer is harmless (confirm
    re-checks everything under its own lock).
    """
    order = conn.execute(
        "SELECT id, order_number, status FROM orders WHERE id = %s", (order_id,)
    ).fetchone()
    if order is None:
        raise NotFound(f"Order {order_id} not found")
    if order["status"] == "open":
        raise PickError(f"Order {order['order_number']} hasn't been started yet")

    picks_left = conn.execute(
        "SELECT count(*) AS n FROM pick_tasks WHERE order_id = %s AND status = 'pending'",
        (order_id,),
    ).fetchone()["n"]

    # JOIN explained: a task only stores ids. Join locations for where to go
    # (code, aisle, bay, level) and items for what to pick (sku, name, unit).
    # ORDER BY pick_sequence + LIMIT 1 = the earliest stop on the walk.
    task = conn.execute(
        """
        SELECT t.id AS task_id, t.qty_requested,
               l.code, l.zone, l.aisle, l.bay, l.level, l.pick_sequence,
               i.sku, i.name, i.unit
        FROM pick_tasks t
        JOIN locations l ON l.id = t.location_id
        JOIN items i     ON i.id = t.item_id
        WHERE t.order_id = %s AND t.status = 'pending'
        ORDER BY l.pick_sequence, t.id
        LIMIT 1
        """,
        (order_id,),
    ).fetchone()

    return {
        "order_id": order["id"],
        "order_number": order["order_number"],
        "picks_left": picks_left,
        "task": task,
    }


# --- Rule 4: verify location + confirm a pick ----------------------------------

def _locked_task(conn: psycopg.Connection, task_id: int) -> dict:
    """Load a task with its slot's code and check digit, locking the task row.

    LOCK (FOR UPDATE OF t): if the same confirm arrives twice at once (a
    double tap, or a network retry), the second waits here until the first
    commits, then sees status 'picked' and is rejected. Without it, both
    would see 'pending' and the inventory would be lowered twice.
    OF t = lock only the pick_tasks row, not the joined location row (which
    allocation locks; we don't need to block other orders' allocation).
    JOIN explained: the check digit lives on the location, so join it in.
    """
    task = conn.execute(
        """
        SELECT t.id, t.order_id, t.order_line_id, t.location_id, t.item_id,
               t.qty_requested, t.status, l.code, l.check_digit
        FROM pick_tasks t
        JOIN locations l ON l.id = t.location_id
        WHERE t.id = %s
        FOR UPDATE OF t
        """,
        (task_id,),
    ).fetchone()
    if task is None:
        raise NotFound(f"Pick task {task_id} not found")
    if task["status"] != "pending":
        raise PickError(f"Task {task_id} at {task['code']} is already {task['status']}")
    return task


def verify_location(conn: psycopg.Connection, task_id: int, check_digit: int) -> bool:
    """True if the picker read back the right check digit for this task's slot."""
    task = _locked_task(conn, task_id)
    return check_digit == task["check_digit"]


@dataclass
class ConfirmResult:
    task_id: int
    status: str             # 'picked' or 'short'
    qty_picked: int
    slot_quantity_left: int
    short_by: int           # this task: qty_requested - qty_picked
    line_short_by: int      # the customer's line: ordered - picked (units not found)
    drop_requested: bool    # a reach-truck drop is open for this slot
    order_complete: bool    # this was the order's last pending pick


def confirm_pick(conn: psycopg.Connection, task_id: int, check_digit: int, qty_picked: int) -> ConfirmResult:
    """Record what the picker picked and lower the slot's inventory.

    Everything here runs in the caller's single transaction: if any check
    fails, nothing at all is changed.
    """
    task = _locked_task(conn, task_id)

    if check_digit != task["check_digit"]:
        # Don't say what the right digit is: that would defeat the check.
        raise PickError(f"Wrong check digit for {task['code']}")
    if qty_picked < 0:
        raise PickError("Quantity picked can't be negative")
    if qty_picked > task["qty_requested"]:
        raise PickError(f"Picked {qty_picked} but this pick is only for {task['qty_requested']}")
    is_short = qty_picked < task["qty_requested"]

    # Lower the slot. "WHERE quantity >= %s" is the safety net: the check and
    # the subtraction happen in ONE statement on a row Postgres locks while
    # updating it, so stock can never go below 0 even if two transactions
    # race. If the slot shows fewer than were picked, no row matches and
    # RETURNING gives nothing: the books are wrong, so stop and say so.
    row = conn.execute(
        """
        UPDATE inventory
        SET quantity = quantity - %s
        WHERE location_id = %s AND item_id = %s AND quantity >= %s
        RETURNING quantity
        """,
        (qty_picked, task["location_id"], task["item_id"], qty_picked),
    ).fetchone()
    if row is None:
        raise PickError(f"{task['code']} shows fewer than {qty_picked} on hand; report a short instead")
    slot_left = row["quantity"]

    drop_id = None
    if is_short:
        # --- Rule 5: short ---------------------------------------------------
        # The picker took everything that was there, so the slot is empty no
        # matter what the system thought. Zero it (the difference is stock
        # that wasn't really there), ask for a drop from reserve, and let the
        # picker move on: never send them to another slot.
        conn.execute(
            "UPDATE inventory SET quantity = 0 WHERE location_id = %s AND item_id = %s",
            (task["location_id"], task["item_id"]),
        )
        slot_left = 0
        drop_id = request_drop(conn, task["item_id"], task["location_id"], task_id)

    status = "short" if is_short else "picked"
    conn.execute(
        "UPDATE pick_tasks SET status = %s, qty_picked = %s, picked_at = now() WHERE id = %s",
        (status, qty_picked, task_id),
    )

    ordered = conn.execute(
        "SELECT quantity FROM order_lines WHERE id = %s", (task["order_line_id"],)
    ).fetchone()["quantity"]

    # A drop may already be open from allocation (slot was low at start).
    if drop_id is None:
        open_drop = conn.execute(
            "SELECT id FROM drop_requests WHERE to_location_id = %s AND status = 'open'",
            (task["location_id"],),
        ).fetchone()
        drop_id = open_drop["id"] if open_drop else None

    return ConfirmResult(
        task_id=task_id,
        status=status,
        qty_picked=qty_picked,
        slot_quantity_left=slot_left,
        short_by=task["qty_requested"] - qty_picked,
        line_short_by=ordered - qty_picked,
        drop_requested=drop_id is not None,
        order_complete=complete_if_done(conn, task["order_id"]),
    )


# --- Rule 6: completing the order --------------------------------------------

def complete_if_done(conn: psycopg.Connection, order_id: int) -> bool:
    """Set the order to 'complete' if it has no pending picks left.

    LOCK (FOR UPDATE on the order row), taken BEFORE counting: if two pickers
    confirm the order's last two tasks at the same moment, each transaction
    can't see the other's uncommitted change, so each would count "1 still
    pending" and nobody would complete the order. Taking the order lock
    first makes the second confirm wait until the first commits; its count
    then sees both tasks done and it completes the order.
    """
    conn.execute("SELECT id FROM orders WHERE id = %s FOR UPDATE", (order_id,))
    pending = conn.execute(
        "SELECT count(*) AS n FROM pick_tasks WHERE order_id = %s AND status = 'pending'",
        (order_id,),
    ).fetchone()["n"]
    if pending > 0:
        return False
    conn.execute("UPDATE orders SET status = 'complete' WHERE id = %s", (order_id,))
    return True
