"""SQLite 访问层：连接 + 建表 + 种子数据。"""

import sqlite3
from contextlib import contextmanager

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL UNIQUE,
  password TEXT NOT NULL,
  nickname TEXT NOT NULL,
  role TEXT NOT NULL,              -- admin | staff
  status INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS customers (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  contact TEXT,
  phone TEXT,
  region TEXT,
  credit_limit REAL NOT NULL DEFAULT 0,
  status INTEGER NOT NULL DEFAULT 0,
  remark TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS products (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  sku TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  category TEXT,
  unit TEXT NOT NULL DEFAULT '件',
  purchase_price REAL NOT NULL DEFAULT 0,
  sale_price REAL NOT NULL DEFAULT 0,
  stock INTEGER NOT NULL DEFAULT 0,
  warn_stock INTEGER NOT NULL DEFAULT 0,
  status INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS sales_orders (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  order_no TEXT NOT NULL UNIQUE,
  customer_id INTEGER NOT NULL,
  order_date TEXT NOT NULL,
  total_amount REAL NOT NULL DEFAULT 0,
  received REAL NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'pending',  -- pending | paid | cancelled
  remark TEXT,
  created_by TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS sales_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  order_id INTEGER NOT NULL,
  product_id INTEGER NOT NULL,
  qty INTEGER NOT NULL,
  price REAL NOT NULL,
  amount REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS stock_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  product_id INTEGER NOT NULL,
  change INTEGER NOT NULL,
  type TEXT NOT NULL,             -- in | out | adjust
  ref TEXT,
  remark TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS ai_sessions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  title TEXT NOT NULL DEFAULT '新对话',
  created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS ai_messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id INTEGER NOT NULL,
  role TEXT NOT NULL,
  content TEXT NOT NULL,
  meta TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS ai_tool_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  scene TEXT NOT NULL,
  title TEXT NOT NULL,
  user_input TEXT,
  output TEXT NOT NULL,
  facts TEXT,
  model TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE INDEX IF NOT EXISTS idx_sales_customer ON sales_orders(customer_id);
CREATE INDEX IF NOT EXISTS idx_items_order ON sales_items(order_id);
CREATE INDEX IF NOT EXISTS idx_msg_session ON ai_messages(session_id);
CREATE INDEX IF NOT EXISTS idx_tool_runs_user ON ai_tool_runs(user_id, id DESC);
"""


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def db():
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def rows(sql: str, params=()) -> list[dict]:
    with db() as c:
        return [dict(r) for r in c.execute(sql, params).fetchall()]


def one(sql: str, params=()) -> dict | None:
    with db() as c:
        r = c.execute(sql, params).fetchone()
        return dict(r) if r else None


def execute(sql: str, params=()) -> int:
    with db() as c:
        cur = c.execute(sql, params)
        return cur.lastrowid


def init_db(seed: bool = True):
    with db() as c:
        c.executescript(SCHEMA)
    if seed and not one("SELECT id FROM users LIMIT 1"):
        _seed()


def _seed():
    """演示数据：便于第一次打开就有东西可看"""
    from .auth import hash_password

    users = [
        ("admin", hash_password("admin123"), "管理员", "admin"),
        ("sales", hash_password("123456"), "业务员小李", "staff"),
    ]
    customers = [
        ("杭州宏远五金有限公司", "王经理", "13800001111", "浙江杭州", 500000, 0, "老客户，账期 30 天"),
        ("宁波顺发建材有限公司", "陈总", "13800002222", "浙江宁波", 300000, 0, ""),
        ("苏州金诚机电有限公司", "刘采购", "13800003333", "江苏苏州", 200000, 0, "新客户"),
        ("上海众合贸易有限公司", "赵经理", "13800004444", "上海", 800000, 1, "已停合作"),
        ("合肥天成装饰有限公司", "孙经理", "13800005555", "安徽合肥", 150000, 0, ""),
    ]
    products = [
        ("SKU-1001", "不锈钢螺丝 M8", "五金件", "盒", 18, 32, 1200, 200, 0),
        ("SKU-1002", "镀锌钢管 DN50", "管材", "根", 55, 89, 380, 100, 0),
        ("SKU-1003", "PVC 弯头 110", "管件", "个", 4.5, 8, 240, 300, 0),
        ("SKU-1004", "电动扳手 220V", "工具", "台", 320, 499, 15, 20, 0),
        ("SKU-1005", "防水卷材 3mm", "建材", "卷", 78, 128, 150, 50, 0),
        ("SKU-1006", "PPR 热水管 25", "管材", "根", 12, 22, 900, 150, 0),
    ]
    with db() as c:
        c.executemany("INSERT INTO users(username,password,nickname,role) VALUES (?,?,?,?)", users)
        c.executemany(
            "INSERT INTO customers(name,contact,phone,region,credit_limit,status,remark) VALUES (?,?,?,?,?,?,?)",
            customers,
        )
        c.executemany(
            "INSERT INTO products(sku,name,category,unit,purchase_price,sale_price,stock,warn_stock,status) VALUES (?,?,?,?,?,?,?,?,?)",
            products,
        )
        # 近 8 个月的历史单，保证看板/趋势图有数
        import random
        from datetime import date, timedelta

        rnd = random.Random(20260101)
        today = date.today()
        order_id = 0
        for m in range(7, -1, -1):
            month_first = (today.replace(day=1) - timedelta(days=30 * m)).replace(day=1)
            for n in range(rnd.randint(4, 9)):
                order_id += 1
                d = month_first + timedelta(days=rnd.randint(0, 26))
                if d > today:
                    d = today
                cust = rnd.randint(1, 5)
                status = "paid" if m > 1 or rnd.random() < 0.5 else "pending"
                if m == 0 and rnd.random() < 0.2:
                    status = "pending"
                no = f"SO{d.strftime('%Y%m%d')}{order_id:03d}"
                c.execute(
                    "INSERT INTO sales_orders(order_no,customer_id,order_date,status,remark,created_by) VALUES (?,?,?,?,?,'admin')",
                    (no, cust, d.isoformat(), status, ""),
                )
                oid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
                total = 0.0
                for _ in range(rnd.randint(1, 3)):
                    pid = rnd.randint(1, 6)
                    qty = rnd.choice([10, 20, 30, 50, 80, 100])
                    price = c.execute("SELECT sale_price FROM products WHERE id=?", (pid,)).fetchone()[0]
                    amt = round(qty * price, 2)
                    total += amt
                    c.execute(
                        "INSERT INTO sales_items(order_id,product_id,qty,price,amount) VALUES (?,?,?,?,?)",
                        (oid, pid, qty, price, amt),
                    )
                received = total if status == "paid" else round(total * rnd.choice([0, 0, 0.3]), 2)
                c.execute(
                    "UPDATE sales_orders SET total_amount=?, received=? WHERE id=?",
                    (round(total, 2), received, oid),
                )
        # 一张取消单，演示状态
        c.execute(
            "INSERT INTO sales_orders(order_no,customer_id,order_date,total_amount,received,status,remark,created_by) "
            "VALUES (?,?,?,?,0,'cancelled','客户取消','admin')",
            (f"SO{today.strftime('%Y%m%d')}999", 5, today.isoformat(), 640.0),
        )
        cid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
        c.execute("INSERT INTO sales_items(order_id,product_id,qty,price,amount) VALUES (?,?,20,32,640)", (cid, 1))
