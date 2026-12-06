from __future__ import annotations
from app.db import (
    MODE_NAK,
    MODE_QUEUE,
    Q_ACKED,
    Q_ADVANCED,
    Q_WAITING,
    db,
)
from app.services.common import add_seconds, ip_from_pool, now, row, rows


def log(conn, kind: str, detail: str) -> None:
    conn.execute("INSERT INTO events(kind, detail, at) VALUES (?,?,?)", (kind, detail, now()))


def policy(conn) -> dict:
    return row(conn.execute("SELECT * FROM policy WHERE id=1").fetchone())


def list_pools() -> list[dict]:
    with db() as conn:
        return rows(conn.execute("SELECT * FROM pools ORDER BY id").fetchall())


def get_pool(pool_id: int) -> dict:
    with db() as conn:
        pool = row(conn.execute("SELECT * FROM pools WHERE id=?", (pool_id,)).fetchone())
    if not pool:
        raise ValueError("无此网段池")
    return pool


def list_clients() -> list[dict]:
    with db() as conn:
        return rows(conn.execute("SELECT * FROM clients ORDER BY id").fetchall())


def create_client(mac: str, hostname: str, preferred_pool_id: int | None = None, note: str = "") -> dict:
    mac = (mac or "").strip()
    hostname = (hostname or "").strip()
    if not mac or not hostname:
        raise ValueError("MAC 与主机名不能为空")
    with db() as conn:
        if conn.execute("SELECT 1 FROM clients WHERE mac=?", (mac,)).fetchone():
            raise ValueError(f"MAC 已登记：{mac}")
        if preferred_pool_id is not None:
            if not conn.execute("SELECT 1 FROM pools WHERE id=?", (preferred_pool_id,)).fetchone():
                raise ValueError("首选池不存在")
        cur = conn.execute(
            "INSERT INTO clients(mac, hostname, preferred_pool_id, note) VALUES (?,?,?,?)",
            (mac, hostname, preferred_pool_id, note or "页面登记"),
        )
        cid = cur.lastrowid
        log(conn, "客户端签", f"登记 client={cid} {hostname} mac={mac} 首选池={preferred_pool_id}")
        return row(conn.execute("SELECT * FROM clients WHERE id=?", (cid,)).fetchone())


def switch_client_pool(client_id: int, pool_id: int) -> dict:
    with db() as conn:
        client = row(conn.execute("SELECT * FROM clients WHERE id=?", (client_id,)).fetchone())
        if not client:
            raise ValueError("无此客户端")
        pool = row(conn.execute("SELECT * FROM pools WHERE id=?", (pool_id,)).fetchone())
        if not pool:
            raise ValueError("无此网段池")
        conn.execute("UPDATE clients SET preferred_pool_id=? WHERE id=?", (pool_id, client_id))
        log(
            conn,
            "客户端签",
            f"client={client_id} {client['hostname']} 首选池 {client['preferred_pool_id']}→{pool_id}（{pool['name']}）",
        )
        return row(conn.execute("SELECT * FROM clients WHERE id=?", (client_id,)).fetchone())


def list_offers() -> list[dict]:
    with db() as conn:
        return rows(conn.execute("SELECT * FROM offers ORDER BY id DESC").fetchall())


def list_leases() -> list[dict]:
    with db() as conn:
        return rows(conn.execute("SELECT * FROM leases ORDER BY id DESC").fetchall())


def list_renewals() -> list[dict]:
    with db() as conn:
        return rows(conn.execute("SELECT * FROM renewals ORDER BY id DESC").fetchall())


def list_naks(q: str | None = None, kind: str | None = None) -> list[dict]:
    sql = (
        "SELECT n.*, c.hostname AS client_hostname, c.mac AS client_mac, "
        "p.name AS pool_name FROM naks n "
        "LEFT JOIN clients c ON c.id=n.client_id "
        "LEFT JOIN pools p ON p.id=n.pool_id WHERE 1=1"
    )
    args: list = []
    if kind and kind != "全部":
        sql += " AND n.kind=?"
        args.append(kind)
    if q:
        like = f"%{q.strip()}%"
        sql += (
            " AND (n.reason LIKE ? OR c.hostname LIKE ? OR c.mac LIKE ? "
            "OR CAST(n.client_id AS TEXT) LIKE ? OR COALESCE(p.name,'') LIKE ?)"
        )
        args.extend([like, like, like, like, like])
    sql += " ORDER BY n.id DESC"
    with db() as conn:
        return rows(conn.execute(sql, args).fetchall())


def list_half() -> list[dict]:
    with db() as conn:
        return rows(conn.execute("SELECT * FROM half_nego ORDER BY id DESC").fetchall())


def list_occupancy() -> list[dict]:
    with db() as conn:
        return rows(conn.execute("SELECT * FROM occupancy ORDER BY ip").fetchall())


def list_events() -> list[dict]:
    with db() as conn:
        return rows(conn.execute("SELECT * FROM events ORDER BY id DESC LIMIT 200").fetchall())


def get_policy() -> dict:
    with db() as conn:
        return policy(conn)


def set_policy(fields: dict) -> dict:
    allowed = {"lease_sec", "t1_ratio", "t2_ratio", "early_renew", "sticky_ip", "conflict_probe", "stop_grant"}
    vals = {k: v for k, v in fields.items() if k in allowed}
    if not vals:
        raise ValueError("无有效字段")
    sets = ", ".join(f"{k}=?" for k in vals)
    with db() as conn:
        conn.execute(f"UPDATE policy SET {sets} WHERE id=1", tuple(vals.values()))
        log(conn, "脉钉", str(vals))
        return policy(conn)


# ---------------------------------------------------------------- 池况旁读

def _active_lease_states() -> tuple[str, ...]:
    return ("绑定", "续租中", "将到期")


def _used_hosts(conn, pool_id: int) -> set[int]:
    used = set()
    placeholders = ",".join("?" for _ in _active_lease_states())
    for r in conn.execute(
        f"SELECT ip FROM leases WHERE pool_id=? AND state IN ({placeholders})",
        (pool_id, *_active_lease_states()),
    ):
        used.add(int(r["ip"].rsplit(".", 1)[-1]))
    for r in conn.execute(
        "SELECT ip FROM offers WHERE pool_id=? AND state='待确认'",
        (pool_id,),
    ):
        used.add(int(r["ip"].rsplit(".", 1)[-1]))
    return used


def _occupied_hosts(conn, pool_id: int) -> set[int]:
    """占用映里仍标占用/冲突的主机号（夹具填充与空闲旁读的兜底口径）。"""
    pool = row(conn.execute("SELECT network FROM pools WHERE id=?", (pool_id,)).fetchone())
    if not pool:
        return set()
    prefix = pool["network"] + "."
    hosts: set[int] = set()
    for r in conn.execute(
        "SELECT ip FROM occupancy WHERE state IN ('占用','冲突')"
    ):
        ip = r["ip"]
        if ip.startswith(prefix):
            try:
                hosts.add(int(ip.rsplit(".", 1)[-1]))
            except ValueError:
                continue
    return hosts


def _bound_ips(conn, pool_id: int) -> list[str]:
    placeholders = ",".join("?" for _ in _active_lease_states())
    ips = [
        r["ip"]
        for r in conn.execute(
            f"SELECT ip FROM leases WHERE pool_id=? AND state IN ({placeholders})",
            (pool_id, *_active_lease_states()),
        )
    ]
    return sorted(ips, key=lambda ip: int(ip.rsplit(".", 1)[-1]))


def pool_status() -> list[dict]:
    """网段池页的「池空闲旁读」：范围、已绑定 IP 列表、已用/空闲、排队数、听法。"""
    out: list[dict] = []
    with db() as conn:
        for p in conn.execute("SELECT * FROM pools ORDER BY id").fetchall():
            p = dict(p)
            start, end = p["start_host"], p["end_host"]
            total = end - start + 1
            used = _used_hosts(conn, p["id"]) & set(range(start, end + 1))
            bound = _bound_ips(conn, p["id"])
            waiting = conn.execute(
                "SELECT COUNT(*) AS c FROM exhaust_queue WHERE pool_id=? AND status=?",
                (p["id"], Q_WAITING),
            ).fetchone()["c"]
            advanced = conn.execute(
                "SELECT COUNT(*) AS c FROM exhaust_queue WHERE pool_id=? AND status=?",
                (p["id"], Q_ADVANCED),
            ).fetchone()["c"]
            used_ips = [ip_from_pool(p["network"], h) for h in sorted(used)]
            free_hosts = [h for h in range(start, end + 1) if h not in used]
            out.append(
                {
                    **p,
                    "主机总数": total,
                    "已用主机": len(used),
                    "空闲主机": len(free_hosts),
                    "已用尽": len(free_hosts) == 0,
                    "已绑定IP": bound,
                    "已用IP": used_ips,
                    "空闲IP": [ip_from_pool(p["network"], h) for h in free_hosts],
                    "排队中": waiting,
                    "待Ack推进": advanced,
                }
            )
    return out


def set_exhaust_mode(pool_id: int, mode: str) -> dict:
    if mode not in (MODE_QUEUE, MODE_NAK):
        raise ValueError(f"未知耗尽落点听法：{mode}")
    with db() as conn:
        pool = row(conn.execute("SELECT * FROM pools WHERE id=?", (pool_id,)).fetchone())
        if not pool:
            raise ValueError("无此网段池")
        old = pool["exhaust_mode"] or MODE_NAK
        conn.execute("UPDATE pools SET exhaust_mode=? WHERE id=?", (mode, pool_id))
        log(
            conn,
            "耗尽听法",
            f"{pool['name']} 耗尽落点听法 {old}→{mode}（仅作用于本池 Discover 耗尽裁决）",
        )
        return row(conn.execute("SELECT * FROM pools WHERE id=?", (pool_id,)).fetchone())


# ---------------------------------------------------------------- 耗尽夹具

FIXTURE_EMPTY_JIA = "empty-jia"
FIXTURE_CLIENT_MAC = "aa:33:00:ea:01:01"


def fill_fixture(name: str) -> dict:
    """产品自带耗尽夹具：empty-jia 把甲段范围内所有空闲主机号用夹具租约+占用映填满。

    只动甲段（按名称/网段定位），不写耗尽听法，可重复执行（已占号跳过）。
    """
    if name != FIXTURE_EMPTY_JIA:
        raise ValueError(f"未知耗尽夹具：{name}")
    with db() as conn:
        pool = row(
            conn.execute(
                "SELECT * FROM pools WHERE name='甲段' OR network='10.33.0' ORDER BY id LIMIT 1"
            ).fetchone()
        )
        if not pool:
            raise ValueError("找不到甲段网段池")
        fx = row(
            conn.execute("SELECT * FROM clients WHERE mac=?", (FIXTURE_CLIENT_MAC,)).fetchone()
        )
        if not fx:
            cur = conn.execute(
                "INSERT INTO clients(mac, hostname, preferred_pool_id, note) VALUES (?,?,?,?)",
                (FIXTURE_CLIENT_MAC, "夹具-empty-jia", pool["id"], "耗尽夹具 empty-jia 专用填充端"),
            )
            fx_id = cur.lastrowid
        else:
            fx_id = fx["id"]
        pol = policy(conn)
        lease_sec = int(pol["lease_sec"])
        t0 = now()
        t1 = int(lease_sec * float(pol["t1_ratio"]))
        t2 = int(lease_sec * float(pol["t2_ratio"]))
        used = _used_hosts(conn, pool["id"])
        used |= _occupied_hosts(conn, pool["id"])
        filled: list[str] = []
        for host in range(pool["start_host"], pool["end_host"] + 1):
            if host in used:
                continue
            ip = ip_from_pool(pool["network"], host)
            xid = f"fixture-{FIXTURE_EMPTY_JIA}-{pool['id']}-{host}"
            cur = conn.execute(
                """INSERT INTO leases(client_id, pool_id, ip, state, bound_at, t1_at, t2_at, expire_at, xid)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (
                    fx_id,
                    pool["id"],
                    ip,
                    "绑定",
                    t0,
                    add_seconds(t0, t1),
                    add_seconds(t0, t2),
                    add_seconds(t0, lease_sec),
                    xid,
                ),
            )
            lid = cur.lastrowid
            conn.execute(
                "INSERT OR REPLACE INTO occupancy(ip, lease_id, client_mac, state, at) VALUES (?,?,?,?,?)",
                (ip, lid, FIXTURE_CLIENT_MAC, "占用", t0),
            )
            filled.append(ip)
        bound = _bound_ips(conn, pool["id"])
        free = pool["end_host"] - pool["start_host"] + 1 - len(
            set(int(x.rsplit(".", 1)[-1]) for x in bound)
        )
        mode = pool["exhaust_mode"] or MODE_NAK
        log(
            conn,
            "耗尽夹具",
            f"{FIXTURE_EMPTY_JIA} 填满{pool['name']}：本次新增 {len(filled)} 条夹具绑定 "
            f"{filled[0] + '..' + filled[-1] if filled else '无新号'}，现绑定 {len(bound)} 个，听法保持 {mode}",
        )
        return {
            "结果": "完成",
            "夹具": FIXTURE_EMPTY_JIA,
            "池ID": pool["id"],
            "池名": pool["name"],
            "网段": pool["network"],
            "范围": f"{ip_from_pool(pool['network'], pool['start_host'])}–{ip_from_pool(pool['network'], pool['end_host'])}",
            "主机总数": pool["end_host"] - pool["start_host"] + 1,
            "本次新增绑定": len(filled),
            "新增IP": filled,
            "已绑定IP": bound,
            "空闲主机": max(free, 0),
            "已用尽": max(free, 0) == 0,
            "听法": mode,
        }


# ---------------------------------------------------------------- 选址与 Discover

def _pick_ip(conn, pool: dict, client: dict) -> str | None:
    pol = policy(conn)
    used = _used_hosts(conn, pool["id"])
    if pol.get("sticky_ip") == "是":
        last = row(
            conn.execute(
                "SELECT ip FROM leases WHERE client_id=? AND pool_id=? ORDER BY id DESC LIMIT 1",
                (client["id"], pool["id"]),
            ).fetchone()
        )
        if last:
            host = int(last["ip"].rsplit(".", 1)[-1])
            if host not in used and pool["start_host"] <= host <= pool["end_host"]:
                return last["ip"]
    for host in range(pool["start_host"], pool["end_host"] + 1):
        if host not in used:
            return ip_from_pool(pool["network"], host)
    return None


def _insert_nak(
    conn,
    client_id: int,
    reason: str,
    *,
    pool_id: int | None = None,
    kind: str = "",
    landing: str = "",
) -> int:
    cur = conn.execute(
        "INSERT INTO naks(client_id, reason, at, pool_id, kind, landing) VALUES (?,?,?,?,?,?)",
        (client_id, reason, now(), pool_id, kind, landing),
    )
    return cur.lastrowid


def _enqueue_exhausted(conn, pool: dict, client: dict, xid: str) -> dict:
    """耗尽且听法=排队：同一客户端同池已有排队中项则复用，保证一次 Discover 只有一种落点。"""
    existing = row(
        conn.execute(
            "SELECT * FROM exhaust_queue WHERE client_id=? AND pool_id=? AND status=? ORDER BY id LIMIT 1",
            (client["id"], pool["id"], Q_WAITING),
        ).fetchone()
    )
    if existing:
        return dict(existing)
    pos = conn.execute(
        "SELECT COALESCE(MAX(position),0)+1 AS p FROM exhaust_queue WHERE pool_id=?",
        (pool["id"],),
    ).fetchone()["p"]
    cur = conn.execute(
        "INSERT INTO exhaust_queue(pool_id, client_id, xid, position, status, reason, created_at) "
        "VALUES (?,?,?,?,?,?,?)",
        (pool["id"], client["id"], xid, pos, Q_WAITING, "池耗尽", now()),
    )
    qid = cur.lastrowid
    # 半协商卷里留一枚「耗尽排队」迹（无 Offer、不占地址），与排队读口同真源。
    conn.execute(
        "INSERT INTO half_nego(client_id, offer_id, stage, state, at) VALUES (?,?,?,?,?)",
        (client["id"], None, "耗尽排队", Q_WAITING, now()),
    )
    log(
        conn,
        "耗尽排队",
        f"队列#{qid} 位{pos} client={client['id']} {client['hostname']} 对 {pool['name']} "
        f"Discover xid={xid} 池耗尽→排队等回收（不写 NAK、不建 Offer）",
    )
    return row(conn.execute("SELECT * FROM exhaust_queue WHERE id=?", (qid,)).fetchone())


def discover(client_id: int, xid: str) -> dict:
    with db() as conn:
        pol = policy(conn)
        client = row(conn.execute("SELECT * FROM clients WHERE id=?", (client_id,)).fetchone())
        if not client:
            raise ValueError("无此客户端")
        pool_id = client["preferred_pool_id"] or 1
        pool = row(conn.execute("SELECT * FROM pools WHERE id=?", (pool_id,)).fetchone())
        if not pool:
            raise ValueError("客户端首选池不存在")

        # 止授是脉钉板上的独立开关，不得冒充耗尽落点。
        if pol.get("stop_grant") == "是":
            _insert_nak(
                conn, client_id, "止授中拒 Discover", pool_id=pool["id"], kind="止授", landing="止授"
            )
            log(conn, "拒授", f"client={client_id} 止授（独立开关）")
            return {"结果": "拒授", "说明": "止授中", "落点": "止授", "池ID": pool["id"], "池名": pool["name"]}

        ip = _pick_ip(conn, pool, client)
        if not ip:
            mode = pool["exhaust_mode"] or MODE_NAK
            if mode == MODE_QUEUE:
                q = _enqueue_exhausted(conn, pool, client, xid)
                return {
                    "结果": Q_WAITING,
                    "说明": f"{pool['name']}池已耗尽：已进入回收等待队列（排队中），到期镰回收任一地址后将推进为可 Ack 的 Offer",
                    "落点": MODE_QUEUE,
                    "听法": MODE_QUEUE,
                    "队列ID": q["id"],
                    "队列位": q["position"],
                    "队列状态": Q_WAITING,
                    "池ID": pool["id"],
                    "池名": pool["name"],
                }
            # 听法=当场拒授：拒授壁落一枚可检索的池耗尽记录，不建排队项。
            nak_id = _insert_nak(
                conn,
                client_id,
                "池耗尽",
                pool_id=pool["id"],
                kind="池耗尽",
                landing=MODE_NAK,
            )
            log(
                conn,
                "拒授",
                f"池耗尽当场拒授 nak={nak_id} client={client_id} pool={pool['name']} xid={xid}",
            )
            return {
                "结果": "拒授",
                "说明": "池耗尽（耗尽落点：当场拒授）",
                "原因": "池耗尽",
                "NAKID": nak_id,
                "落点": MODE_NAK,
                "听法": MODE_NAK,
                "池ID": pool["id"],
                "池名": pool["name"],
            }

        if pol.get("conflict_probe") == "是":
            # demo: host ending with 9 treated as conflict
            if ip.endswith(".9"):
                # mark .9 used fictively by inserting a phantom occupancy without lease
                conn.execute(
                    "INSERT OR REPLACE INTO occupancy(ip, lease_id, client_mac, state, at) VALUES (?,?,?,?,?)",
                    (ip, None, "冲突探测", "冲突", now()),
                )
                used = _used_hosts(conn, pool["id"])
                used.add(int(ip.rsplit(".", 1)[-1]))
                ip = None
                for host in range(pool["start_host"], pool["end_host"] + 1):
                    if host not in used:
                        ip = ip_from_pool(pool["network"], host)
                        break
                if not ip:
                    nak_id = _insert_nak(
                        conn,
                        client_id,
                        "冲突后无空闲",
                        pool_id=pool["id"],
                        kind="冲突",
                        landing="冲突换号",
                    )
                    log(conn, "拒授", f"冲突换号后无空闲 nak={nak_id} client={client_id}")
                    return {"结果": "拒授", "说明": "冲突后无空闲", "落点": "冲突"}
        cur = conn.execute(
            "INSERT INTO offers(client_id, pool_id, ip, xid, state, at) VALUES (?,?,?,?,?,?)",
            (client_id, pool["id"], ip, xid, "待确认", now()),
        )
        oid = cur.lastrowid
        conn.execute(
            "INSERT INTO half_nego(client_id, offer_id, stage, state, at) VALUES (?,?,?,?,?)",
            (client_id, oid, "已Offer待Request", "进行中", now()),
        )
        log(conn, "索址", f"Discover→Offer {ip} xid={xid}")
        return {"结果": "完成", "OfferID": oid, "IP": ip, "XID": xid, "池ID": pool["id"], "池名": pool["name"]}


def request_ack(offer_id: int, requested_ip: str | None = None) -> dict:
    with db() as conn:
        pol = policy(conn)
        if pol.get("stop_grant") == "是":
            return {"结果": "拒授", "说明": "止授中"}
        off = row(conn.execute("SELECT * FROM offers WHERE id=?", (offer_id,)).fetchone())
        if not off or off["state"] != "待确认":
            raise ValueError("无有效 Offer")
        req_ip = requested_ip or off["ip"]
        if req_ip != off["ip"]:
            _insert_nak(
                conn,
                off["client_id"],
                f"Request地址{req_ip}与Offer不符",
                pool_id=off["pool_id"],
                kind="Request不符",
                landing="Request不符",
            )
            conn.execute("UPDATE offers SET state='作废' WHERE id=?", (offer_id,))
            conn.execute(
                "UPDATE half_nego SET state='失败' WHERE offer_id=? AND state='进行中'",
                (offer_id,),
            )
            log(conn, "拒授", f"NAK offer={offer_id}")
            return {"结果": "拒授", "说明": "Request与Offer不符"}
        lease_sec = int(pol["lease_sec"])
        t1 = int(lease_sec * float(pol["t1_ratio"]))
        t2 = int(lease_sec * float(pol["t2_ratio"]))
        t0 = now()
        cur = conn.execute(
            """INSERT INTO leases(client_id, pool_id, ip, state, bound_at, t1_at, t2_at, expire_at, xid)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                off["client_id"],
                off["pool_id"],
                off["ip"],
                "绑定",
                t0,
                add_seconds(t0, t1),
                add_seconds(t0, t2),
                add_seconds(t0, lease_sec),
                off["xid"],
            ),
        )
        lid = cur.lastrowid
        client = row(conn.execute("SELECT * FROM clients WHERE id=?", (off["client_id"],)).fetchone())
        conn.execute(
            "INSERT OR REPLACE INTO occupancy(ip, lease_id, client_mac, state, at) VALUES (?,?,?,?,?)",
            (off["ip"], lid, client["mac"], "占用", t0),
        )
        conn.execute("UPDATE offers SET state='已Ack' WHERE id=?", (offer_id,))
        conn.execute(
            "UPDATE half_nego SET state='完成' WHERE offer_id=? AND state='进行中'",
            (offer_id,),
        )
        q = row(
            conn.execute(
                "SELECT * FROM exhaust_queue WHERE offer_id=? AND status=?",
                (offer_id, Q_ADVANCED),
            ).fetchone()
        )
        qid = q["id"] if q else None
        if q:
            conn.execute(
                "UPDATE exhaust_queue SET status=?, acked_at=? WHERE id=?",
                (Q_ACKED, t0, q["id"]),
            )
        log(conn, "授址", f"Ack lease={lid} ip={off['ip']} qid={qid}")
        return {"结果": "完成", "租约ID": lid, "IP": off["ip"], "队列ID": qid}


def renew(lease_id: int, kind: str = "T1") -> dict:
    with db() as conn:
        pol = policy(conn)
        lease = row(conn.execute("SELECT * FROM leases WHERE id=?", (lease_id,)).fetchone())
        if not lease or lease["state"] in ("已回收",):
            raise ValueError("无有效租约")
        if pol.get("early_renew") == "否" and kind == "提前":
            conn.execute(
                "INSERT INTO renewals(lease_id, kind, result, detail, at) VALUES (?,?,?,?,?)",
                (lease_id, kind, "拒绝", "禁止提前续租", now()),
            )
            log(conn, "续租", f"拒提前 lease={lease_id}")
            return {"结果": "拒绝", "说明": "禁止提前续租"}
        lease_sec = int(pol["lease_sec"])
        t1 = int(lease_sec * float(pol["t1_ratio"]))
        t2 = int(lease_sec * float(pol["t2_ratio"]))
        t0 = now()
        conn.execute(
            "UPDATE leases SET state='续租中', bound_at=?, t1_at=?, t2_at=?, expire_at=? WHERE id=?",
            (t0, add_seconds(t0, t1), add_seconds(t0, t2), add_seconds(t0, lease_sec), lease_id),
        )
        conn.execute(
            "UPDATE leases SET state='绑定' WHERE id=?",
            (lease_id,),
        )
        conn.execute(
            "INSERT INTO renewals(lease_id, kind, result, detail, at) VALUES (?,?,?,?,?)",
            (lease_id, kind, "成功", f"新到期 {add_seconds(t0, lease_sec)}", t0),
        )
        log(conn, "续租", f"lease={lease_id} kind={kind}")
        return {"结果": "完成", "租约ID": lease_id, "到期": add_seconds(t0, lease_sec)}


# ---------------------------------------------------------------- 到期镰回收 + 队列推进

def _promote_head(conn, pool_id: int) -> dict | None:
    """把本池队首「排队中」项推进成可 Ack 的 Offer（复用刚腾出的地址）。每次回收只推进一笔。"""
    q = row(
        conn.execute(
            "SELECT * FROM exhaust_queue WHERE pool_id=? AND status=? ORDER BY id LIMIT 1",
            (pool_id, Q_WAITING),
        ).fetchone()
    )
    if not q:
        return None
    pool = row(conn.execute("SELECT * FROM pools WHERE id=?", (pool_id,)).fetchone())
    client = row(conn.execute("SELECT * FROM clients WHERE id=?", (q["client_id"],)).fetchone())
    if not pool or not client:
        return None
    ip = _pick_ip(conn, pool, client)
    if not ip:
        log(conn, "排队推进", f"队列#{q['id']} 池{pool_id} 仍无空闲，保持排队中")
        return {"队列ID": q["id"], "推进": False}
    cur = conn.execute(
        "INSERT INTO offers(client_id, pool_id, ip, xid, state, at) VALUES (?,?,?,?,?,?)",
        (q["client_id"], pool_id, ip, q["xid"], "待确认", now()),
    )
    oid = cur.lastrowid
    conn.execute(
        "INSERT INTO half_nego(client_id, offer_id, stage, state, at) VALUES (?,?,?,?,?)",
        (q["client_id"], oid, "排队推进已Offer", "进行中", now()),
    )
    conn.execute(
        "UPDATE exhaust_queue SET status=?, offer_id=?, ip=?, advanced_at=? WHERE id=?",
        (Q_ADVANCED, oid, ip, now(), q["id"]),
    )
    log(
        conn,
        "排队推进",
        f"队列#{q['id']} client={q['client_id']} 回收腾出 {ip} → 推进 Offer#{oid}，等待 Request/Ack",
    )
    return {
        "队列ID": q["id"],
        "推进": True,
        "OfferID": oid,
        "IP": ip,
        "客户端ID": q["client_id"],
        "XID": q["xid"],
    }


def expire_reclaim(lease_id: int) -> dict:
    with db() as conn:
        lease = row(conn.execute("SELECT * FROM leases WHERE id=?", (lease_id,)).fetchone())
        if not lease:
            raise ValueError("无此租约")
        if lease["state"] == "已回收":
            raise ValueError("该租约已回收")
        conn.execute("UPDATE leases SET state='已回收' WHERE id=?", (lease_id,))
        conn.execute("DELETE FROM occupancy WHERE lease_id=?", (lease_id,))
        log(conn, "回收", f"lease={lease_id} ip={lease['ip']} pool={lease['pool_id']}")
        result: dict = {"结果": "完成", "IP": lease["ip"], "租约ID": lease_id}
        promo = _promote_head(conn, lease["pool_id"])
        if promo and promo.get("推进"):
            result.update(
                {
                    "排队推进": "已推进为Offer",
                    "推进队列ID": promo["队列ID"],
                    "推进OfferID": promo["OfferID"],
                    "推进IP": promo["IP"],
                    "推进客户端ID": promo["客户端ID"],
                }
            )
        elif promo and promo.get("推进") is False:
            result["排队推进"] = "仍耗尽，继续排队"
        else:
            result["排队推进"] = "本池无排队项"
        return result


def wake_queue(pool_id: int | None = None) -> dict:
    """手动唤醒口：为指定池（或所有有排队项的池）推进一个队首。回收钩子是主唤醒路径。"""
    advanced: list[dict] = []
    with db() as conn:
        if pool_id is not None:
            pools = [row(conn.execute("SELECT * FROM pools WHERE id=?", (pool_id,)).fetchone())]
            if not pools[0]:
                raise ValueError("无此网段池")
        else:
            pools = rows(
                conn.execute(
                    "SELECT DISTINCT p.* FROM pools p JOIN exhaust_queue q ON q.pool_id=p.id "
                    "WHERE q.status=? ORDER BY p.id",
                    (Q_WAITING,),
                ).fetchall()
            )
        for p in pools:
            promo = _promote_head(conn, p["id"])
            if promo and promo.get("推进"):
                advanced.append(promo)
    return {"结果": "完成", "本次推进": advanced, "推进数": len(advanced)}


def list_queue(pool_id: int | None = None, status: str | None = None) -> list[dict]:
    sql = (
        "SELECT q.*, c.hostname AS client_hostname, c.mac AS client_mac, "
        "p.name AS pool_name, p.network AS pool_network, p.exhaust_mode AS exhaust_mode "
        "FROM exhaust_queue q "
        "JOIN clients c ON c.id=q.client_id "
        "JOIN pools p ON p.id=q.pool_id WHERE 1=1"
    )
    args: list = []
    if pool_id is not None:
        sql += " AND q.pool_id=?"
        args.append(pool_id)
    if status and status != "全部":
        sql += " AND q.status=?"
        args.append(status)
    sql += " ORDER BY q.id DESC"
    with db() as conn:
        return rows(conn.execute(sql, args).fetchall())


def abandon_half(half_id: int) -> dict:
    with db() as conn:
        h = row(conn.execute("SELECT * FROM half_nego WHERE id=?", (half_id,)).fetchone())
        if not h or h["state"] != "进行中":
            raise ValueError("无进行中半协商")
        if h["offer_id"]:
            conn.execute("UPDATE offers SET state='作废' WHERE id=?", (h["offer_id"],))
        conn.execute("UPDATE half_nego SET state='已放弃' WHERE id=?", (half_id,))
        log(conn, "半协商", f"放弃 half={half_id}")
        return {"结果": "完成"}


def verify_snapshot() -> dict:
    with db() as conn:
        leases = rows(
            conn.execute(
                "SELECT id, ip, state, client_id FROM leases WHERE state IN ('绑定','续租中','将到期')"
            ).fetchall()
        )
        occ = rows(conn.execute("SELECT * FROM occupancy").fetchall())
        occ_ips = {o["ip"] for o in occ if o["state"] == "占用"}
        lease_ips = {l["ip"] for l in leases}
        return {
            "授址绑定数": len(leases),
            "占用数": len(occ_ips),
            "仅授址有": sorted(lease_ips - occ_ips),
            "仅占用有": sorted(occ_ips - lease_ips),
            "对齐": lease_ips == occ_ips,
        }
