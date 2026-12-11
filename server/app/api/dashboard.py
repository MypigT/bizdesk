from fastapi import APIRouter, Depends

from .. import db
from ..auth import current_user

router = APIRouter(prefix="/api/dashboard", tags=["经营看板"])


@router.get("")
def overview(months: int = 6, _=Depends(current_user)):
    kpi = db.one("""
        SELECT
          (SELECT COUNT(*) FROM customers WHERE status=0) AS customers,
          (SELECT COUNT(*) FROM products WHERE status=0) AS products,
          (SELECT COALESCE(SUM(stock*purchase_price),0) FROM products) AS stock_value,
          (SELECT COUNT(*) FROM products WHERE stock<=warn_stock) AS low_stock,
          (SELECT COALESCE(SUM(total_amount),0) FROM sales_orders WHERE status!='cancelled') AS sales_total,
          (SELECT COALESCE(SUM(received),0) FROM sales_orders WHERE status!='cancelled') AS received_total,
          (SELECT COALESCE(SUM(total_amount),0) FROM sales_orders
             WHERE status!='cancelled' AND strftime('%Y-%m',order_date)=strftime('%Y-%m','now','localtime')) AS month_sales
    """)
    kpi["unreceived"] = round(kpi["sales_total"] - kpi["received_total"], 2)

    trend = db.rows("""
        SELECT strftime('%Y-%m', o.order_date) AS month, ROUND(SUM(o.total_amount),2) AS amount, COUNT(*) AS orders
        FROM sales_orders o
        WHERE o.status!='cancelled' AND o.order_date >= date('now','localtime',?)
        GROUP BY month ORDER BY month
    """, (f"-{months} months",))

    top_customers = db.rows("""
        SELECT c.name, ROUND(SUM(o.total_amount),2) AS amount
        FROM sales_orders o JOIN customers c ON c.id=o.customer_id
        WHERE o.status!='cancelled' GROUP BY c.id ORDER BY amount DESC LIMIT 8
    """)

    top_products = db.rows("""
        SELECT p.name, SUM(i.qty) AS qty, ROUND(SUM(i.amount),2) AS amount
        FROM sales_items i JOIN products p ON p.id=i.product_id
        JOIN sales_orders o ON o.id=i.order_id
        WHERE o.status!='cancelled' GROUP BY p.id ORDER BY amount DESC LIMIT 8
    """)

    receivables = db.rows("""
        SELECT o.id, o.order_no, o.order_date, c.name AS customer_name,
               ROUND(o.total_amount-o.received,2) AS unreceived
        FROM sales_orders o JOIN customers c ON c.id=o.customer_id
        WHERE o.status='pending' ORDER BY o.order_date ASC LIMIT 10
    """)

    low_stock_list = db.rows(
        "SELECT sku, name, stock, warn_stock, unit FROM products WHERE stock<=warn_stock ORDER BY stock LIMIT 10")

    category_share = db.rows("""
        SELECT COALESCE(NULLIF(p.category,''),'未分类') AS name, ROUND(SUM(i.amount),2) AS amount
        FROM sales_items i JOIN products p ON p.id=i.product_id
        JOIN sales_orders o ON o.id=i.order_id
        WHERE o.status!='cancelled' AND o.order_date >= date('now','localtime',?)
        GROUP BY name ORDER BY amount DESC
    """, (f"-{months} months",))

    # 毛利按商品当前进价估算，历史进价未单独留存
    margin_trend = db.rows("""
        SELECT strftime('%Y-%m', o.order_date) AS month,
               ROUND(SUM(i.amount),2) AS amount,
               ROUND(SUM(i.amount - i.qty*p.purchase_price),2) AS profit
        FROM sales_items i JOIN products p ON p.id=i.product_id
        JOIN sales_orders o ON o.id=i.order_id
        WHERE o.status!='cancelled' AND o.order_date >= date('now','localtime',?)
        GROUP BY month ORDER BY month
    """, (f"-{months} months",))

    return {
        "kpi": kpi, "trend": trend, "top_customers": top_customers,
        "top_products": top_products, "receivables": receivables, "low_stock": low_stock_list,
        "category_share": category_share, "margin_trend": margin_trend,
    }
