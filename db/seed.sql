-- Nova voice picking: sample foodservice warehouse.
-- Run after schema.sql (scripts/reset_db.sh does both).

INSERT INTO items (sku, name, unit) VALUES
    ('10001', 'Long grain rice 25 lb bag',            'each'),
    ('10002', 'Canola oil 35 lb jug',                 'each'),
    ('10003', 'All-purpose flour 50 lb bag',          'each'),
    ('10004', 'Granulated sugar 25 lb bag',           'each'),
    ('10005', 'Diced tomatoes #10 can, 6 per case',   'case'),
    ('10006', 'Paper napkins, 500 count',             'box'),
    ('10007', 'Whole milk 1 gal, 4 per case',         'case'),
    ('10008', 'Shredded mozzarella 5 lb, 4 per case', 'case'),
    ('10009', 'Large eggs 15 dozen',                  'case'),
    ('10010', 'Frozen french fries 6 x 5 lb',         'case'),
    ('10011', 'Frozen chicken breast 40 lb',          'case'),
    ('10012', 'Vanilla ice cream 3 gal tub',          'each');

-- 20 floor-level pick slots in 3 zones, plus 3 reserve slots overhead.
-- pick_sequence follows a snake path: up A01, down A02, up A03, down the
-- cooler aisle, then up the freezer aisle last so frozen product spends the
-- least time out of the cold.
-- sku says which item the pick slot is assigned to (NULL = open slot, or a
-- reserve slot).
-- JOIN explained: LEFT JOIN items on sku turns each sku into its item id.
-- It is a LEFT join so rows with sku NULL are kept (with item_id NULL); an
-- inner join would drop them.
INSERT INTO locations (code, zone, aisle, bay, level, slot_type, item_id, check_digit, pick_sequence)
SELECT v.code, v.zone, v.aisle, v.bay, v.level, v.slot_type, i.id, v.check_digit, v.pick_sequence
FROM (VALUES
    ('A01-01-1', 'dry',     'A01', 1, 1, 'pick',    '10001', 482,  1),
    ('A01-02-1', 'dry',     'A01', 2, 1, 'pick',    '10006', 317,  2),
    ('A01-03-1', 'dry',     'A01', 3, 1, 'pick',    '10002', 756,  3),
    ('A01-04-1', 'dry',     'A01', 4, 1, 'pick',    NULL,    129,  4),
    ('A02-04-1', 'dry',     'A02', 4, 1, 'pick',    '10003', 903,  5),
    ('A02-03-1', 'dry',     'A02', 3, 1, 'pick',    NULL,    641,  6),
    ('A02-02-1', 'dry',     'A02', 2, 1, 'pick',    NULL,    285,  7),
    ('A02-01-1', 'dry',     'A02', 1, 1, 'pick',    '10004', 574,  8),
    ('A03-01-1', 'dry',     'A03', 1, 1, 'pick',    '10005', 838,  9),
    ('A03-02-1', 'dry',     'A03', 2, 1, 'pick',    NULL,    196, 10),
    ('A03-03-1', 'dry',     'A03', 3, 1, 'pick',    NULL,    467, 11),
    ('A03-04-1', 'dry',     'A03', 4, 1, 'pick',    NULL,    712, 12),
    ('C01-04-1', 'cooler',  'C01', 4, 1, 'pick',    '10007', 359, 13),
    ('C01-03-1', 'cooler',  'C01', 3, 1, 'pick',    '10008', 924, 14),
    ('C01-02-1', 'cooler',  'C01', 2, 1, 'pick',    '10009', 603, 15),
    ('C01-01-1', 'cooler',  'C01', 1, 1, 'pick',    NULL,    248, 16),
    ('F01-01-1', 'freezer', 'F01', 1, 1, 'pick',    '10010', 871, 17),
    ('F01-02-1', 'freezer', 'F01', 2, 1, 'pick',    '10011', 535, 18),
    ('F01-03-1', 'freezer', 'F01', 3, 1, 'pick',    '10012', 160, 19),
    ('F01-04-1', 'freezer', 'F01', 4, 1, 'pick',    NULL,    794, 20),
    -- reserve, up in the air above the pick slot
    ('A01-02-3', 'dry',     'A01', 2, 3, 'reserve', NULL,    226, NULL),
    ('A03-01-3', 'dry',     'A03', 1, 3, 'reserve', NULL,    689, NULL),
    ('F01-01-3', 'freezer', 'F01', 1, 3, 'reserve', NULL,    413, NULL)
) AS v (code, zone, aisle, bay, level, slot_type, sku, check_digit, pick_sequence)
LEFT JOIN items i ON i.sku = v.sku;

-- Stock levels, written as (sku, slot code, qty) so the seed never depends
-- on which serial ids Postgres handed out.
-- JOIN explained: the VALUES list is a small inline table "v". Joining it to
-- items on sku and to locations on code swaps each sku/code for its id.
--   * SKU 10006 (napkins): only 5 in the pick slot, 40 in reserve above it.
--     An order for 8 picks 5, goes short 3, and a drop gets requested.
--   * SKU 10011 (chicken): only 2 cases and nothing in reserve, a true short.
INSERT INTO inventory (item_id, location_id, quantity)
SELECT i.id, l.id, v.qty
FROM (VALUES
    ('10001', 'A01-01-1', 40),
    ('10006', 'A01-02-1',  5),
    ('10006', 'A01-02-3', 40),   -- reserve
    ('10002', 'A01-03-1', 30),
    ('10003', 'A02-04-1', 25),
    ('10004', 'A02-01-1', 30),
    ('10005', 'A03-01-1', 24),
    ('10005', 'A03-01-3', 36),   -- reserve
    ('10007', 'C01-04-1', 24),
    ('10008', 'C01-03-1', 18),
    ('10009', 'C01-02-1', 12),
    ('10010', 'F01-01-1', 20),
    ('10010', 'F01-01-3', 30),   -- reserve
    ('10011', 'F01-02-1',  2),
    ('10012', 'F01-03-1', 15)
) AS v (sku, code, qty)
JOIN items     i ON i.sku  = v.sku
JOIN locations l ON l.code = v.code;

INSERT INTO orders (order_number, customer) VALUES
    ('ORD-1001', 'Riverside Diner'),
    ('ORD-1002', 'Maple Street School Cafeteria'),
    ('ORD-1003', 'Harbor Grill');

-- Order lines, same trick: JOIN the inline list to orders and items to turn
-- order_number and sku into ids. n is just the list position.
INSERT INTO order_lines (order_id, item_id, quantity)
SELECT o.id, i.id, v.qty
FROM (VALUES
    ( 1, 'ORD-1001', '10001', 2),
    ( 2, 'ORD-1001', '10006', 8),   -- pick slot has 5: short 3, drop needed
    ( 3, 'ORD-1001', '10008', 3),
    ( 4, 'ORD-1001', '10010', 6),
    ( 5, 'ORD-1002', '10002', 1),
    ( 6, 'ORD-1002', '10009', 2),
    ( 7, 'ORD-1002', '10011', 4),   -- only 2 anywhere: true short
    ( 8, 'ORD-1003', '10005', 4),
    ( 9, 'ORD-1003', '10004', 1),
    (10, 'ORD-1003', '10007', 3),
    (11, 'ORD-1003', '10012', 2)
) AS v (n, order_number, sku, qty)
JOIN orders o ON o.order_number = v.order_number
JOIN items  i ON i.sku          = v.sku
ORDER BY v.n;  -- keep line ids in the order written above
