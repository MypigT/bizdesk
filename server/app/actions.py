"""AI 写操作的「确认闸门」。

模型不能直接写库：它只能提交一份草稿（draft），落到 pending 表里，
用户在界面上点「确认」才真正执行。这样模型幻觉最坏也只是产生一份废草稿。
"""

import json
from datetime import datetime

from . import db

DDL = """
CREATE TABLE IF NOT EXISTS ai_actions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id INTEGER NOT NULL,
  user_id INTEGER NOT NULL,
  kind TEXT NOT NULL,              -- create_order
  payload TEXT NOT NULL,
  summary TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending',   -- pending | confirmed | rejected
  result TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_action_session ON ai_actions(session_id);
"""


def ensure_schema():
    with db.db() as c:
        c.executescript(DDL)


def create(session_id: int, user_id: int, kind: str, payload: dict, summary: str) -> int:
    ensure_schema()
    return db.execute(
        "INSERT INTO ai_actions(session_id,user_id,kind,payload,summary) VALUES (?,?,?,?,?)",
        (session_id, user_id, kind, json.dumps(payload, ensure_ascii=False), summary),
    )


def get(action_id: int, user_id: int) -> dict | None:
    ensure_schema()
    row = db.one("SELECT * FROM ai_actions WHERE id=? AND user_id=?", (action_id, user_id))
    if row:
        row["payload"] = json.loads(row["payload"])
        if row.get("result"):
            row["result"] = json.loads(row["result"])
    return row


def pending(session_id: int) -> list[dict]:
    ensure_schema()
    rows = db.rows(
        "SELECT * FROM ai_actions WHERE session_id=? AND status='pending' ORDER BY id DESC", (session_id,))
    for r in rows:
        r["payload"] = json.loads(r["payload"])
    return rows


def resolve(action_id: int, user_id: int, accept: bool, result: dict | None = None, error: str = "") -> dict:
    """确认或拒绝草稿。返回更新后的记录。"""
    row = get(action_id, user_id)
    if not row:
        raise ValueError("草稿不存在")
    if row["status"] != "pending":
        raise ValueError(f"该草稿已经{('确认' if row['status'] == 'confirmed' else '取消')}过了")

    status = "confirmed" if accept else "rejected"
    result_data = result or ({"error": error} if error else None)
    db.execute(
        "UPDATE ai_actions SET status=?, result=? WHERE id=?",
        (status, json.dumps(result_data, ensure_ascii=False) if result_data else None, action_id),
    )
    return get(action_id, user_id)


def build_order_draft(customer: dict, items: list[dict], order_date: str = "", remark: str = "") -> dict:
    """把模型提交的明细补全成可执行草稿：查真实商品、算价、算金额、校验库存。"""
    resolved = []
    problems = []
    for it in items:
        pid = it.get("product_id")
        p = db.one("SELECT id, sku, name, unit, sale_price, stock FROM products WHERE id=?",
                   (pid,)) if pid else None
        qty = int(it.get("qty") or 0)
        if not p:
            # 模型可能只给了商品名，按名字再找一次。忽略空格差异：
            # 「PPR热水管」要能匹配到库里的「PPR 热水管 25」
            name = (it.get("name") or it.get("product_name") or "").strip()
            if name:
                compact = name.replace(" ", "")
                p = db.one(
                    """SELECT id, sku, name, unit, sale_price, stock FROM products
                       WHERE sku LIKE ? OR REPLACE(name,' ','') LIKE ?
                       ORDER BY LENGTH(name) LIMIT 1""",
                    (f"%{name}%", f"%{compact}%"))
        if not p:
            problems.append(f"找不到商品「{it.get('name') or pid}」")
            continue
        if qty <= 0:
            problems.append(f"「{p['name']}」数量无效")
            continue
        if qty > p["stock"]:
            problems.append(f"「{p['name']}」库存仅剩 {p['stock']}{p['unit']}，无法开 {qty}")
        price = float(it.get("price") or p["sale_price"])
        resolved.append({
            "product_id": p["id"], "sku": p["sku"], "name": p["name"], "unit": p["unit"],
            "qty": qty, "price": round(price, 2), "amount": round(qty * price, 2),
            "stock": p["stock"],
        })

    total = round(sum(r["amount"] for r in resolved), 2)
    return {
        "customer_id": customer["id"], "customer_name": customer["name"],
        "order_date": order_date or datetime.now().strftime("%Y-%m-%d"),
        "remark": remark,
        "items": resolved,
        "total_amount": total,
        "problems": problems,
    }


def format_order_summary(draft: dict) -> str:
    """给前端和模型看的一句话摘要"""
    names = "、".join(f"{i['name']}×{i['qty']}" for i in draft["items"][:4])
    more = f" 等 {len(draft['items'])} 项" if len(draft["items"]) > 4 else ""
    return f"{draft['customer_name']} · {names}{more} · 合计 {draft['total_amount']:.2f} 元"


def build_payment_draft(customer_name: str, amount: float, order_no: str = "") -> dict:
    """AI 收款草稿：匹配客户与待收款单，算清后交给用户确认。"""
    problems = []
    customer = db.one(
        "SELECT id, name FROM customers WHERE name LIKE ? ORDER BY (name=?) DESC LIMIT 1",
        (f"%{customer_name}%", customer_name),
    )
    if not customer:
        return {"customer_name": customer_name, "amount": amount, "problems": [f"找不到客户「{customer_name}」"]}

    if order_no:
        order = db.one(
            "SELECT id, order_no, order_date, total_amount, received, status FROM sales_orders "
            "WHERE order_no=? AND customer_id=?", (order_no, customer["id"]))
        if not order:
            return {"customer_name": customer["name"], "amount": amount, "problems": [f"客户名下没有单号 {order_no}"]}
    else:
        order = db.one(
            "SELECT id, order_no, order_date, total_amount, received, status FROM sales_orders "
            "WHERE customer_id=? AND status='pending' ORDER BY order_date, id LIMIT 1", (customer["id"],))
        if not order:
            return {"customer_name": customer["name"], "amount": amount, "problems": ["该客户没有待收款订单"]}

    receivable = round(order["total_amount"] - order["received"], 2)
    if amount <= 0:
        problems.append("收款金额必须大于 0")
    elif amount > receivable + 0.001:
        problems.append(f"收款金额超出应收（应收 {receivable:.2f} 元）")
    if order["status"] != "pending":
        problems.append("该单已结清或已取消，不能收款")

    return {
        "customer_id": customer["id"], "customer_name": customer["name"],
        "order_id": order["id"], "order_no": order["order_no"], "order_date": order["order_date"],
        "total_amount": order["total_amount"], "received": order["received"],
        "receivable": receivable, "amount": round(amount, 2),
        "problems": problems,
    }


def format_payment_summary(draft: dict) -> str:
    return (f"{draft['customer_name']} · 单号 {draft['order_no']} · "
            f"收款 {draft['amount']:.2f} 元（应收 {draft['receivable']:.2f} 元）")
