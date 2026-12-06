import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { formatResult } from "../format";

export default function Solicit() {
  const [clients, setClients] = useState([]);
  const [offers, setOffers] = useState([]);
  const [cid, setCid] = useState(2);
  const [xid, setXid] = useState("xid-" + Date.now().toString().slice(-6));
  const [oid, setOid] = useState("");
  const [reqIp, setReqIp] = useState("");
  const [msg, setMsg] = useState("");
  const [queueHint, setQueueHint] = useState(null);
  const load = async () => {
    setClients(await api.clients());
    setOffers(await api.offers());
  };
  useEffect(() => { load().catch(console.error); }, []);
  return (
    <div className="page">
      <h1>索址单</h1>
      <p className="lead">Discover 出 Offer，再 Request 才能 Ack 进授址簿。只走到 Offer 会留在半协商；池耗尽且听法为排队时，Discover 落耗尽排队口，回收推进后这里会出现可 Ack 的新 Offer。</p>
      <div className="panel">
        <div className="row">
          <label>客户端ID
            <select value={cid} onChange={(e) => setCid(+e.target.value)} data-testid="solicit-client">
              {clients.map((c) => <option key={c.id} value={c.id}>{c.id} · {c.hostname}（首选池 {c.preferred_pool_id ?? "?"}）</option>)}
            </select>
          </label>
          <label>事务号<input value={xid} onChange={(e) => setXid(e.target.value)} data-testid="solicit-xid" /></label>
          <button
            data-testid="discover-btn"
            onClick={async () => {
              const r = await api.discover({ 客户端ID: cid, 事务号: xid });
              setMsg(formatResult(r));
              if (r.结果 === "排队中") {
                setQueueHint({ 队列ID: r.队列ID, 队列位: r.队列位, 池名: r.池名 });
                setOid(""); setReqIp("");
              } else {
                setQueueHint(null);
                if (r.OfferID) setOid(String(r.OfferID));
                if (r.IP) setReqIp(r.IP);
              }
              await load();
            }}
          >Discover</button>
          <button className="secondary" onClick={load}>刷新</button>
        </div>
        {queueHint && (
          <div className="msg queue-msg" data-testid="queue-hint">
            <b>排队中</b>：该客户端已进入{queueHint.池名}耗尽回收队列（排队#{queueHint.队列ID}，第 {queueHint.队列位} 位）。
            本次 Discover 不以池耗尽 NAK 收场，授址簿暂不新增绑定。
            去 <Link to="/queue">耗尽排队</Link> 核态；到期镰回收后回本页对新 Offer 点 Request / Ack。
          </div>
        )}
        <div className="row">
          <label>OfferID<input value={oid} onChange={(e) => setOid(e.target.value)} data-testid="offer-id" /></label>
          <label>请求IP（可空=跟 Offer）<input value={reqIp} onChange={(e) => setReqIp(e.target.value)} /></label>
          <button
            data-testid="request-btn"
            onClick={async () => { setMsg(formatResult(await api.request({ OfferID: +oid, 请求IP: reqIp || null }))); setQueueHint(null); await load(); }}
          >Request / Ack</button>
        </div>
        {msg && <div className="msg" data-testid="discover-msg">{msg}</div>}
      </div>
      <div className="panel">
        <table>
          <thead><tr><th>ID</th><th>客户端</th><th>池</th><th>IP</th><th>XID</th><th>态</th><th>时间</th></tr></thead>
          <tbody>
            {offers.map((r) => (
              <tr key={r.id} data-offer-id={r.id} data-state={r.state}>
                <td>{r.id}</td><td>{r.client_id}</td><td>{r.pool_id}</td><td>{r.ip}</td><td>{r.xid}</td><td>{r.state}</td><td>{r.at}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
