from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import db
from ..auth import current_user

router = APIRouter(prefix="/api/customers", tags=["客户"])


class CustomerIn(BaseModel):
    name: str
    contact: str = ""
    phone: str = ""
    region: str = ""
    credit_limit: float = 0
    status: int = 0
    remark: str = ""


@router.get("")
def list_customers(keyword: str = "", page: int = 1, size: int = 20, _=Depends(current_user)):
    where, params = "1=1", []
    if keyword:
        where += " AND (name LIKE ? OR contact LIKE ? OR phone LIKE ?)"
        params += [f"%{keyword}%"] * 3
    total = db.one(f"SELECT COUNT(*) AS n FROM customers WHERE {where}", params)["n"]
    items = db.rows(
        f"""SELECT c.*,
              (SELECT COALESCE(SUM(total_amount - received),0) FROM sales_orders o
                WHERE o.customer_id=c.id AND o.status='pending') AS owe
            FROM customers c WHERE {where} ORDER BY c.id DESC LIMIT ? OFFSET ?""",
        params + [size, (page - 1) * size],
    )
    return {"total": total, "items": items}


@router.get("/stats")
def customer_stats(_=Depends(current_user)):
    """欠款排行（含授信额度与累计销售额），用于看板图"""
    return db.rows("""
        SELECT c.name, c.credit_limit,
               ROUND(COALESCE(SUM(CASE WHEN o.status='pending' THEN o.total_amount-o.received END),0),2) AS owe,
               ROUND(COALESCE(SUM(CASE WHEN o.status!='cancelled' THEN o.total_amount END),0),2) AS total_sales
        FROM customers c LEFT JOIN sales_orders o ON o.customer_id=c.id
        GROUP BY c.id ORDER BY owe DESC LIMIT 8
    """)


@router.post("")
def create_customer(data: CustomerIn, _=Depends(current_user)):
    cid = db.execute(
        "INSERT INTO customers(name,contact,phone,region,credit_limit,status,remark) VALUES (?,?,?,?,?,?,?)",
        (data.name, data.contact, data.phone, data.region, data.credit_limit, data.status, data.remark),
    )
    return {"id": cid}


@router.put("/{cid}")
def update_customer(cid: int, data: CustomerIn, _=Depends(current_user)):
    if not db.one("SELECT id FROM customers WHERE id=?", (cid,)):
        raise HTTPException(404, "客户不存在")
    db.execute(
        "UPDATE customers SET name=?,contact=?,phone=?,region=?,credit_limit=?,status=?,remark=? WHERE id=?",
        (data.name, data.contact, data.phone, data.region, data.credit_limit, data.status, data.remark, cid),
    )
    return {"ok": True}


@router.delete("/{cid}")
def delete_customer(cid: int, _=Depends(current_user)):
    if db.one("SELECT id FROM sales_orders WHERE customer_id=? LIMIT 1", (cid,)):
        raise HTTPException(400, "该客户已有销售单，不能删除")
    db.execute("DELETE FROM customers WHERE id=?", (cid,))
    return {"ok": True}
