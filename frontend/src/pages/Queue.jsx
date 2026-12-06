import React, { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api";
import { formatResult } from "../format";

const STATUS_TONE = {
  排队中: "wait",
  已推进: "advance",
  已Ack: "ok",
  已取消: "dead",
};

export default function Queue() {
  const [params, setParams] = useSearchParams();
  const poolFilter = params.get("pool") || "全部";
  const statusFilter = "全部";
  const [rows, setRows] = useState([]);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const q = {};
    if (poolFilter !== "全部") q.池ID = poolFilter;
    if (statusFilter !== "全部") q.状态 = statusFilter;
    setRows(await api.queue(q));
  }, [poolFilter, statusFilter]);

  useEffect(() => {
    load().catch(console.error);
    const t = setInterval(() => { load().catch(() => {}); }, 4000);
    return () => clearInterval(t);
  }, [load]);

  const waiting = rows.filter((r) => r.status === "排队中").length;
  const advanced = rows.filter((r) => r.status === "已推进").length;
  const acked = rows.filter((r) => r.status === "已Ack").length;

  return (
    <div className="page">
      <h1>耗尽排队</h1>
      <p className="lead">
        网段池耗尽且该池听法拨到「排队等回收」时，未绑定客户端的 Discover 落在这里，状态为「排队中」，授址簿暂不新增绑定。
        到期镰回收本池任一地址后，队首自动推进为「已推进」并生成可 Ack 的 Offer；Request/Ack 后变「已Ack」，占用映出现其绑定。
      </p>
      <div className="panel">
        <div className="row">
          <label>池筛选
            <select value={poolFilter} onChange={(e) => setParams(e.target.value === "全部" ? {} : { pool: e.target.value })}>
              <option value="全部">全部池</option>
              <option value="1">1 · 甲段</option>
              <option value="2">2 · 乙段</option>
            </select>
          </label>
          <button className="secondary" onClick={load}>刷新排队口</button>
          <button
            onClick={async () => {
              setBusy(true);
              try {
                const body = poolFilter === "全部" ? {} : { 池ID: +poolFilter };
                const r = await api.queueWake(body);
                setMsg(formatResult(r));
                await load();
              } catch (e) {
                setMsg(`唤醒失败：${e.message || e}`);
              } finally {
                setBusy(false);
              }
            }}
            disabled={busy}
          >
            唤醒队首（手动推进）
          </button>
          {msg && <div className="msg">{msg}</div>}
        </div>
        <div className="kpi">
          <div className="cell"><div className="n warn-text">{waiting}</div><div className="l">排队中</div></div>
          <div className="cell"><div className="n">{advanced}</div><div className="l">已推进待Ack</div></div>
          <div className="cell"><div className="n mint-text">{acked}</div><div className="l">已Ack绑定</div></div>
          <div className="cell"><div className="n">{rows.length}</div><div className="l">排队记录总数</div></div>
        </div>
      </div>
      <div className="panel">
        <table>
          <thead>
            <tr>
              <th>队列ID</th><th>池</th><th>客户端</th><th>MAC</th><th>事务号</th><th>位</th>
              <th>状态</th><th>推进Offer</th><th>分配IP</th><th>入队时间</th><th>推进/Ack时间</th>
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 && (
              <tr><td colSpan={11} className="seam-empty">无排队记录（听法为当场拒授时，耗尽 Discover 只进拒授壁，不产生排队项）</td></tr>
            )}
            {rows.map((r) => (
              <tr key={r.id} data-queue-id={r.id} data-status={r.status}>
                <td>{r.id}</td>
                <td>{r.pool_id} · {r.pool_name}</td>
                <td>{r.client_id} · {r.client_hostname}</td>
                <td>{r.client_mac}</td>
                <td>{r.xid}</td>
                <td>#{r.position}</td>
                <td><span className={`qbadge ${STATUS_TONE[r.status] || ""}`} data-status={r.status}>{r.status}</span></td>
                <td data-offer-id={r.offer_id ?? ""}>{r.offer_id ?? "—"}</td>
                <td data-ip={r.ip ?? ""}>{r.ip ?? "—"}</td>
                <td>{r.created_at}</td>
                <td>{r.advanced_at || r.acked_at || "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
