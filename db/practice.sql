-- Practice queries against the seeded warehouse.
-- Run: docker compose exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f /db/practice.sql'

-- 1. Where is SKU 10006, and how many are in each slot?
-- JOIN explained: start from the item, follow inventory rows that point at it
-- (one per slot it sits in), then follow each inventory row to its location.
-- Shows the pick slot AND any reserve above it; slot_type tells them apart.
SELECT l.code, l.slot_type, l.zone, l.check_digit, inv.quantity, l.pick_sequence
FROM items i
JOIN inventory inv ON inv.item_id = i.id
JOIN locations l   ON l.id        = inv.location_id
WHERE i.sku = '10006'
ORDER BY l.slot_type, l.code;

-- 2. Total on hand per item, split into pick slot vs reserve.
-- JOIN explained: LEFT JOIN keeps every item even with no inventory rows,
-- then LEFT JOIN locations to know each row's slot_type. GROUP BY collapses
-- an item's rows into one; SUM(...) FILTER (WHERE ...) adds up only the rows
-- matching the filter, so one pass gives three totals. COALESCE turns
-- "no rows" (NULL) into 0.
SELECT i.sku, i.name, i.unit,
       COALESCE(SUM(inv.quantity) FILTER (WHERE l.slot_type = 'pick'), 0)    AS in_pick_slot,
       COALESCE(SUM(inv.quantity) FILTER (WHERE l.slot_type = 'reserve'), 0) AS in_reserve,
       COALESCE(SUM(inv.quantity), 0)                                        AS on_hand
FROM items i
LEFT JOIN inventory inv ON inv.item_id = i.id
LEFT JOIN locations l   ON l.id        = inv.location_id
GROUP BY i.id, i.sku, i.name, i.unit
ORDER BY i.sku;

-- 3. An order's lines at their pick slots, in walking order.
-- JOIN explained: order -> its lines -> the item -> the item's ONE pick slot
-- (locations.item_id, slot_type 'pick') -> how many sit in that slot.
-- The last join is a LEFT JOIN so a slot with no inventory row still shows
-- (qty 0) instead of the line vanishing. Reserve stock is not joined:
-- pickers never go there. short_by > 0 means the picker will come up short
-- and a drop should be requested.
SELECT o.order_number, ol.id AS line_id, i.sku, i.name,
       ol.quantity AS qty_ordered,
       l.code, l.check_digit,
       COALESCE(inv.quantity, 0) AS qty_in_slot,
       GREATEST(ol.quantity - COALESCE(inv.quantity, 0), 0) AS short_by,
       l.pick_sequence
FROM orders o
JOIN order_lines ol     ON ol.order_id    = o.id
JOIN items i            ON i.id           = ol.item_id
JOIN locations l        ON l.item_id      = ol.item_id
                       AND l.slot_type    = 'pick'
LEFT JOIN inventory inv ON inv.location_id = l.id
                       AND inv.item_id     = ol.item_id
WHERE o.order_number = 'ORD-1001'
ORDER BY l.pick_sequence;
