-- Nova voice picking: database schema.
-- Safe to re-run: drops every table first (CASCADE also drops the foreign keys
-- that point at them), then recreates them empty.

DROP TABLE IF EXISTS drop_requests, pick_tasks, order_lines, orders, inventory, locations, items CASCADE;

-- Products we stock. unit is how the picker counts it out loud.
CREATE TABLE items (
    id    serial PRIMARY KEY,
    sku   text NOT NULL UNIQUE,
    name  text NOT NULL,
    unit  text NOT NULL CHECK (unit IN ('each', 'case', 'box'))
);

-- Every slot on the racks. code is aisle-bay-level (e.g. A03-01-1).
--   slot_type 'pick'    = floor-level slot pickers pick from. It is assigned
--                         to one item (item_id) and has a stop on the walking
--                         path (pick_sequence).
--   slot_type 'reserve' = overhead storage ("in the air"). Pickers never go
--                         there; a reach-truck driver drops stock from it into
--                         the pick slot. No item assignment, no pick_sequence.
-- check_digit is the 3-digit number printed on the slot label; whoever is at
-- the slot reads it back to prove they are in the right place.
CREATE TABLE locations (
    id             serial PRIMARY KEY,
    code           text NOT NULL UNIQUE,
    zone           text NOT NULL CHECK (zone IN ('dry', 'cooler', 'freezer')),
    aisle          text NOT NULL,
    bay            int  NOT NULL,
    level          int  NOT NULL,
    slot_type      text NOT NULL CHECK (slot_type IN ('pick', 'reserve')),
    item_id        int  REFERENCES items (id),
    check_digit    int  NOT NULL CHECK (check_digit BETWEEN 100 AND 999),
    pick_sequence  int,
    -- pick slots must have a walking-path stop; reserve slots must not.
    CHECK ((slot_type = 'pick') = (pick_sequence IS NOT NULL)),
    -- only pick slots are assigned to an item.
    CHECK (slot_type = 'pick' OR item_id IS NULL)
);

-- How many of each item sit in each slot (pick or reserve).
CREATE TABLE inventory (
    id           serial PRIMARY KEY,
    item_id      int NOT NULL REFERENCES items (id),
    location_id  int NOT NULL REFERENCES locations (id),
    quantity     int NOT NULL CHECK (quantity >= 0),
    UNIQUE (item_id, location_id)
);

-- Customer orders.
CREATE TABLE orders (
    id            serial PRIMARY KEY,
    order_number  text NOT NULL UNIQUE,
    customer      text NOT NULL,
    status        text NOT NULL DEFAULT 'open'
                  CHECK (status IN ('open', 'picking', 'complete')),
    created_at    timestamptz NOT NULL DEFAULT now()
);

-- Items and quantities on an order. Deleting an order deletes its lines.
CREATE TABLE order_lines (
    id        serial PRIMARY KEY,
    order_id  int NOT NULL REFERENCES orders (id) ON DELETE CASCADE,
    item_id   int NOT NULL REFERENCES items (id),
    quantity  int NOT NULL CHECK (quantity > 0)
);

-- One voice instruction: "go to this pick slot, pick this many".
-- Exactly one task per order line, always at the item's pick slot.
-- qty_picked stays NULL until the picker confirms and can never exceed
-- qty_requested. If the slot runs out, the picker takes what's there, the task
-- is marked 'short', and a drop is requested; the picker moves on.
CREATE TABLE pick_tasks (
    id             serial PRIMARY KEY,
    order_id       int NOT NULL REFERENCES orders (id),
    order_line_id  int NOT NULL UNIQUE REFERENCES order_lines (id),
    location_id    int NOT NULL REFERENCES locations (id),
    item_id        int NOT NULL REFERENCES items (id),
    qty_requested  int NOT NULL CHECK (qty_requested > 0),
    qty_picked     int CHECK (qty_picked >= 0 AND qty_picked <= qty_requested),
    status         text NOT NULL DEFAULT 'pending'
                   CHECK (status IN ('pending', 'picked', 'short')),
    picked_at      timestamptz
);

-- Work for a reach-truck driver: bring stock down from reserve into a pick slot.
-- Usually created when a pick comes up short (pick_task_id says which one).
CREATE TABLE drop_requests (
    id                serial PRIMARY KEY,
    item_id           int NOT NULL REFERENCES items (id),
    to_location_id    int NOT NULL REFERENCES locations (id),  -- the pick slot
    pick_task_id      int REFERENCES pick_tasks (id),
    status            text NOT NULL DEFAULT 'open'
                      CHECK (status IN ('open', 'done')),
    requested_at      timestamptz NOT NULL DEFAULT now(),
    completed_at      timestamptz
);

-- Find every slot holding an item quickly ("where is SKU 10006?").
CREATE INDEX inventory_item_id_idx ON inventory (item_id);
-- Walk order; UNIQUE because two pick slots can't be the same stop.
-- (Reserve slots have NULL here, and UNIQUE allows many NULLs.)
CREATE UNIQUE INDEX locations_pick_sequence_idx ON locations (pick_sequence);
-- One pick slot per item. A partial index only covers rows matching WHERE,
-- so this rule applies to pick slots only.
CREATE UNIQUE INDEX locations_one_pick_slot_per_item_idx
    ON locations (item_id) WHERE slot_type = 'pick';
-- Foreign-key lookups the API will do often.
CREATE INDEX order_lines_order_id_idx ON order_lines (order_id);
CREATE INDEX pick_tasks_order_id_idx ON pick_tasks (order_id);
CREATE INDEX drop_requests_open_idx ON drop_requests (status) WHERE status = 'open';
