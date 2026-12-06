from __future__ import annotations
import sqlite3
from contextlib import contextmanager
from app.config import DB_PATH


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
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


# 耗尽落点听法的两档 canonical 值（同时是界面文案，核验脚本按这两个字串核对）
MODE_QUEUE = "排队等回收"
MODE_NAK = "当场拒授"
EXHAUST_MODES = (MODE_QUEUE, MODE_NAK)
DEFAULT_EXHAUST_MODE = MODE_NAK

# 排队状态机
Q_WAITING = "排队中"
Q_ADVANCED = "已推进"
Q_ACKED = "已Ack"
Q_CANCELED = "已取消"


def init_schema() -> None:
    with db() as conn:
        conn.executescript(
            '''
            CREATE TABLE IF NOT EXISTS pools(
              id INTEGER PRIMARY KEY,
              name TEXT NOT NULL,
              network TEXT NOT NULL,
              start_host INTEGER NOT NULL,
              end_host INTEGER NOT NULL,
              gateway TEXT NOT NULL,
              note TEXT NOT NULL DEFAULT '',
              exhaust_mode TEXT NOT NULL DEFAULT '当场拒授'
            );
            CREATE TABLE IF NOT EXISTS clients(
              id INTEGER PRIMARY KEY,
              mac TEXT NOT NULL UNIQUE,
              hostname TEXT NOT NULL,
              preferred_pool_id INTEGER REFERENCES pools(id),
              note TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS offers(
              id INTEGER PRIMARY KEY,
              client_id INTEGER NOT NULL REFERENCES clients(id),
              pool_id INTEGER NOT NULL REFERENCES pools(id),
              ip TEXT NOT NULL,
              xid TEXT NOT NULL,
              state TEXT NOT NULL,
              at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS leases(
              id INTEGER PRIMARY KEY,
              client_id INTEGER NOT NULL REFERENCES clients(id),
              pool_id INTEGER NOT NULL REFERENCES pools(id),
              ip TEXT NOT NULL,
              state TEXT NOT NULL,
              bound_at TEXT NOT NULL,
              t1_at TEXT NOT NULL,
              t2_at TEXT NOT NULL,
              expire_at TEXT NOT NULL,
              xid TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS renewals(
              id INTEGER PRIMARY KEY,
              lease_id INTEGER NOT NULL REFERENCES leases(id),
              kind TEXT NOT NULL,
              result TEXT NOT NULL,
              detail TEXT NOT NULL,
              at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS naks(
              id INTEGER PRIMARY KEY,
              client_id INTEGER NOT NULL REFERENCES clients(id),
              reason TEXT NOT NULL,
              at TEXT NOT NULL,
              pool_id INTEGER REFERENCES pools(id),
              kind TEXT NOT NULL DEFAULT '',
              landing TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS half_nego(
              id INTEGER PRIMARY KEY,
              client_id INTEGER NOT NULL REFERENCES clients(id),
              offer_id INTEGER REFERENCES offers(id),
              stage TEXT NOT NULL,
              state TEXT NOT NULL,
              at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS policy(
              id INTEGER PRIMARY KEY CHECK(id=1),
              lease_sec INTEGER NOT NULL,
              t1_ratio REAL NOT NULL,
              t2_ratio REAL NOT NULL,
              early_renew TEXT NOT NULL,
              sticky_ip TEXT NOT NULL,
              conflict_probe TEXT NOT NULL,
              stop_grant TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS occupancy(
              id INTEGER PRIMARY KEY,
              ip TEXT NOT NULL UNIQUE,
              lease_id INTEGER,
              client_mac TEXT,
              state TEXT NOT NULL,
              at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS events(
              id INTEGER PRIMARY KEY,
              kind TEXT NOT NULL,
              detail TEXT NOT NULL,
              at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS exhaust_queue(
              id INTEGER PRIMARY KEY,
              pool_id INTEGER NOT NULL REFERENCES pools(id),
              client_id INTEGER NOT NULL REFERENCES clients(id),
              xid TEXT NOT NULL,
              position INTEGER NOT NULL,
              status TEXT NOT NULL,
              offer_id INTEGER REFERENCES offers(id),
              ip TEXT,
              reason TEXT NOT NULL DEFAULT '池耗尽',
              created_at TEXT NOT NULL,
              advanced_at TEXT,
              acked_at TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_exhaust_queue_head
              ON exhaust_queue(pool_id, status, id);
            CREATE INDEX IF NOT EXISTS idx_naks_kind ON naks(kind, id DESC);
            '''
        )
        _migrate(conn)


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def _migrate(conn: sqlite3.Connection) -> None:
    """给早期快照库补耗尽落点听法与拒授壁分类列（新库 DDL 已含，这里只做旧库升级）。"""
    pool_cols = _columns(conn, "pools")
    if "exhaust_mode" not in pool_cols:
        conn.execute(
            "ALTER TABLE pools ADD COLUMN exhaust_mode TEXT NOT NULL DEFAULT '当场拒授'"
        )
    nak_cols = _columns(conn, "naks")
    if "pool_id" not in nak_cols:
        conn.execute("ALTER TABLE naks ADD COLUMN pool_id INTEGER REFERENCES pools(id)")
    if "kind" not in nak_cols:
        conn.execute("ALTER TABLE naks ADD COLUMN kind TEXT NOT NULL DEFAULT ''")
    if "landing" not in nak_cols:
        conn.execute("ALTER TABLE naks ADD COLUMN landing TEXT NOT NULL DEFAULT ''")
    # 旧的池耗尽 NAK 补上分类，保证拒授壁按「池耗尽」可检索
    conn.execute(
        "UPDATE naks SET kind='池耗尽', landing='当场拒授' "
        "WHERE kind='' AND reason LIKE '%池耗尽%'"
    )
