from __future__ import annotations
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from app.services import lease as svc

router = APIRouter()


class PolicyBody(BaseModel):
    租约秒: int | None = None
    T1比例: float | None = None
    T2比例: float | None = None
    允许提前续: str | None = None
    粘滞地址: str | None = None
    冲突探测: str | None = None
    止授: str | None = None


class DiscoverBody(BaseModel):
    客户端ID: int
    事务号: str = "xid-demo"


class RequestBody(BaseModel):
    OfferID: int
    请求IP: str | None = None


class RenewBody(BaseModel):
    租约ID: int
    种类: str = "T1"


class IdBody(BaseModel):
    ID: int


class ClientCreateBody(BaseModel):
    MAC: str
    主机名: str
    首选池ID: int | None = None
    备注: str = ""


class ClientPoolBody(BaseModel):
    客户端ID: int
    首选池ID: int


class ExhaustModeBody(BaseModel):
    池ID: int
    听法: str


class QueueWakeBody(BaseModel):
    池ID: int | None = None


@router.get("/网段池")
def pools():
    return svc.list_pools()


@router.get("/网段池/池况")
def pool_status():
    return svc.pool_status()


@router.post("/网段池/耗尽听法")
def set_exhaust_mode(body: ExhaustModeBody):
    try:
        pool = svc.set_exhaust_mode(body.池ID, body.听法)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"结果": "已保存", "池ID": pool["id"], "池名": pool["name"], "听法": pool["exhaust_mode"]}


@router.post("/夹具/{name}")
def fixture(name: str):
    try:
        return svc.fill_fixture(name)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/客户端签")
def clients():
    return svc.list_clients()


@router.post("/客户端签")
def create_client(body: ClientCreateBody):
    try:
        return svc.create_client(body.MAC, body.主机名, body.首选池ID, body.备注)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/客户端签/换池")
def switch_client_pool(body: ClientPoolBody):
    try:
        return svc.switch_client_pool(body.客户端ID, body.首选池ID)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/索址单")
def offers():
    return svc.list_offers()


@router.post("/索址单/discover")
def discover(body: DiscoverBody):
    try:
        return svc.discover(body.客户端ID, body.事务号)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/索址单/request")
def request_ack(body: RequestBody):
    try:
        return svc.request_ack(body.OfferID, body.请求IP)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/授址簿")
def leases():
    return svc.list_leases()


@router.get("/续租鼓")
def renewals():
    return svc.list_renewals()


@router.post("/续租鼓/续")
def renew(body: RenewBody):
    try:
        return svc.renew(body.租约ID, body.种类)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/到期镰")
def expire_view():
    return svc.list_leases()


@router.post("/到期镰/回收")
def reclaim(body: IdBody):
    try:
        return svc.expire_reclaim(body.ID)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/拒授壁")
def naks(
    q: str | None = Query(None, description="按原因/主机名/MAC/客户端ID/池名检索"),
    kind: str | None = Query(None, description="分类：池耗尽/止授/冲突/Request不符"),
):
    return svc.list_naks(q=q, kind=kind)


@router.get("/耗尽排队")
def queue(
    池ID: int | None = Query(None),
    状态: str | None = Query(None),
):
    return svc.list_queue(pool_id=池ID, status=状态)


@router.post("/耗尽排队/推进")
def queue_wake(body: QueueWakeBody):
    try:
        return svc.wake_queue(body.池ID)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/半协商")
def half():
    return svc.list_half()


@router.post("/半协商/放弃")
def half_abort(body: IdBody):
    try:
        return svc.abandon_half(body.ID)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/脉钉板")
def policy_get():
    return svc.get_policy()


@router.post("/脉钉板")
def policy_set(body: PolicyBody):
    mapping = {
        "租约秒": "lease_sec",
        "T1比例": "t1_ratio",
        "T2比例": "t2_ratio",
        "允许提前续": "early_renew",
        "粘滞地址": "sticky_ip",
        "冲突探测": "conflict_probe",
        "止授": "stop_grant",
    }
    fields = {}
    for zh, en in mapping.items():
        v = getattr(body, zh)
        if v is not None:
            fields[en] = v
    try:
        return svc.set_policy(fields)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/占用映")
def occupancy():
    return svc.list_occupancy()


@router.get("/脉迹卷")
def events():
    return svc.list_events()


@router.get("/授占合缝")
def verify():
    return svc.verify_snapshot()
