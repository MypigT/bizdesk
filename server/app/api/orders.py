from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import db
from ..auth import current_user

router = APIRouter(prefix="/api/orders", tags=["销售单"])

STATUS = {"pending": "待收款", "paid": "已结清", "cancelled": "已取消"}


class OrderItemIn(BaseModel):
    product_id: int
    qty: int = Field(gt=0)
    price: float = Field(ge=0)


class OrderIn(BaseModel):
    customer_id: int
    order_date: str = ""
    items: list[OrderItemIn]
    remark: str = ""


class PayIn(BaseModel):
    amount: float = Field(gt=0)


def _order_no() -> str:
    return "SO" + datetime.now().strftime("%Y%m%d%H%M%S")


@router.get("")
def list_orders(
    keyword: str = "", status: str = "", customer_id: int = 0,
    page: int = 1, size: int = 20, _=Depends(current_user),
):
    where, params = "1=1", []
    if keyword:
        where += " AND (o.order_no LIKE ? OR c.name LIKE ?)"
        params += [f"%{keyword}%"] * 2
    if status:
        where += " AND o.status=?"
        params.append(status)
    if customer_id:
        where += " AND o.customer_id=?"
        params.append(customer_id)
    base = f"FROM sales_orders o JOIN customers c ON c.id=o.customer_id WHERE {where}"
    total = db.one(f"SELECT COUNT(*) AS n {base}", params)["n"]
    items = db.rows(
        f"""SELECT o.*, c.name AS customer_name FROM sales_orders o
            JOIN customers c ON c.id=o.customer_id
            WHERE {where} ORDER BY o.id DESC LIMIT ? OFFSET ?""",
        params + [size, (page - 1) * size],
    )
    return {"total": total, "items": items, "status_dict": STATUS}


@router.get("/{oid}")
def get_order(oid: int, _=Depends(current_user)):
    o = db.one(
        """SELECT o.*, c.name AS customer_name FROM sales_orders o
           JOIN customers c ON c.id=o.customer_id WHERE o.id=?""", (oid,))
    if not o:
        raise HTTPException(404, "销售单不存在")
    o["items"] = db.rows(
        """SELECT i.*, p.name AS product_name, p.sku, p.unit FROM sales_items i
           JOIN products p ON p.id=i.product_id WHERE i.order_id=?""", (oid,))
    return o


def create_order_core(customer_id: int, items: list[dict], order_date: str = "",
                      remark: str = "", username: str = "") -> dict:
    """开单核心逻辑。HTTP 路由与 AI 草稿确认共用，保证校验和扣库存只有一份实现。"""
    if not items:
        raise HTTPException(400, "至少需要一条明细")
    if not db.one("SELECT id FROM customers WHERE id=?", (customer_id,)):
        raise HTTPException(400, "客户不存在")

    total = round(sum(i["qty"] * i["price"] for i in items), 2)
    with db.db() as c:
        for i in items:
            p = c.execute("SELECT stock, name FROM products WHERE id=?", (i["product_id"],)).fetchone()
            if not p:
                raise HTTPException(400, f"商品 {i['product_id']} 不存在")
            if p["stock"] < i["qty"]:
                raise HTTPException(400, f"「{p['name']}」库存不足，剩 {p['stock']}")
        order_no = _order_no()
        cur = c.execute(
            "INSERT INTO sales_orders(order_no,customer_id,order_date,total_amount,status,remark,created_by) VALUES (?,?,?,?,'pending',?,?)",
            (order_no, customer_id, order_date or datetime.now().strftime("%Y-%m-%d"), total, remark, username),
        )
        oid = cur.lastrowid
        for i in items:
            c.execute(
                "INSERT INTO sales_items(order_id,product_id,qty,price,amount) VALUES (?,?,?,?,?)",
                (oid, i["product_id"], i["qty"], i["price"], round(i["qty"] * i["price"], 2)),
            )
            c.execute("UPDATE products SET stock=stock-? WHERE id=?", (i["qty"], i["product_id"]))
            c.execute(
                "INSERT INTO stock_logs(product_id,change,type,ref,remark) VALUES (?,?,'out',?,?)",
                (i["product_id"], -i["qty"], order_no, "销售出库"),
            )
    return {"id": oid, "order_no": order_no, "total_amount": total}


@router.post("")
def create_order(data: OrderIn, user=Depends(current_user)):
    return create_order_core(
        data.customer_id, [i.model_dump() for i in data.items], data.order_date, data.remark, user["u"]
    )


def pay_order_core(oid: int, amount: float) -> dict:
    """登记收款核心逻辑，手工收款与 AI 收款草稿确认共用"""
    o = db.one("SELECT * FROM sales_orders WHERE id=?", (oid,))
    if not o:
        raise HTTPException(404, "销售单不存在")
    if o["status"] == "cancelled":
        raise HTTPException(400, "已取消的单不能收款")
    received = round(o["received"] + amount, 2)
    if received > o["total_amount"] + 0.001:
        raise HTTPException(400, f"收款金额超出应收（应收 {o['total_amount']:.2f}，已收 {o['received']:.2f}）")
    status = "paid" if received >= o["total_amount"] - 0.001 else "pending"
    db.execute("UPDATE sales_orders SET received=?, status=? WHERE id=?", (received, status, oid))
    return {"received": received, "status": status}


@router.post("/{oid}/pay")
def pay_order(oid: int, data: PayIn, _=Depends(current_user)):
    return pay_order_core(oid, data.amount)


@router.post("/{oid}/cancel")
def cancel_order(oid: int, _=Depends(current_user)):
    """取消订单：回填库存，仅限未收款"""
    o = db.one("SELECT * FROM sales_orders WHERE id=?", (oid,))
    if not o:
        raise HTTPException(404, "销售单不存在")
    if o["status"] == "cancelled":
        raise HTTPException(400, "已经是取消状态")
    if o["received"] > 0:
        raise HTTPException(400, "已有收款记录，不能直接取消")
    items = db.rows("SELECT * FROM sales_items WHERE order_id=?", (oid,))
    with db.db() as c:
        for i in items:
            c.execute("UPDATE products SET stock=stock+? WHERE id=?", (i["qty"], i["product_id"]))
            c.execute(
                "INSERT INTO stock_logs(product_id,change,type,ref,remark) VALUES (?,?,'in',?,?)",
                (i["product_id"], i["qty"], o["order_no"], "订单取消退回"),
            )
        c.execute("UPDATE sales_orders SET status='cancelled' WHERE id=?", (oid,))
    return {"ok": True}
