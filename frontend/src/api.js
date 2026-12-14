// Every call to the Nova API goes through request().
// The frontend never changes inventory itself: it only calls these endpoints.

const BASE_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

async function request(path, { method = 'GET', body } = {}) {
  const response = await fetch(`${BASE_URL}${path}`, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  })
  const data = await response.json().catch(() => null)

  if (!response.ok) {
    // Our API sends {"detail": "Wrong check digit for A01-01-1"} for 400/404.
    // FastAPI's own validation errors (422) send detail as a list.
    const detail = data?.detail
    const message = Array.isArray(detail)
      ? detail.map((d) => d.msg).join('; ')
      : detail || `Request failed (${response.status})`
    throw new Error(message)
  }
  return data
}

// GET /orders -> [{id, order_number, customer, status, created_at, line_count}]
export const listOrders = () => request('/orders')

// GET /orders/{id} -> {id, order_number, customer, status, created_at,
//                      lines: [{line_id, sku, name, quantity}]}
export const getOrder = (orderId) => request(`/orders/${orderId}`)

// POST /orders/{id}/start -> {order_id, order_number, status,
//   lines: [{order_line_id, sku, qty_ordered, qty_allocated, short_by,
//            pick_task_id, drop_requested}]}
export const startOrder = (orderId) => request(`/orders/${orderId}/start`, { method: 'POST' })

// GET /orders/{id}/next-task -> {order_id, order_number, picks_left,
//   task: {task_id, qty_requested, code, zone, aisle, bay, level,
//          pick_sequence, sku, name, unit} | null}
// Never includes the check digit.
export const getNextTask = (orderId) => request(`/orders/${orderId}/next-task`)

// POST /pick-tasks/{id}/verify-location {check_digit} -> {ok}
export const verifyLocation = (taskId, checkDigit) =>
  request(`/pick-tasks/${taskId}/verify-location`, {
    method: 'POST',
    body: { check_digit: checkDigit },
  })

// POST /pick-tasks/{id}/confirm {check_digit, qty_picked} ->
//   {task_id, status: 'picked'|'short', qty_picked, slot_quantity_left,
//    short_by, line_short_by, drop_requested, order_complete}
export const confirmPick = (taskId, checkDigit, qtyPicked) =>
  request(`/pick-tasks/${taskId}/confirm`, {
    method: 'POST',
    body: { check_digit: checkDigit, qty_picked: qtyPicked },
  })

// GET /inventory -> [{code, zone, slot_type, check_digit, pick_sequence,
//                     sku, name, quantity}] in walking order
export const listInventory = () => request('/inventory')
