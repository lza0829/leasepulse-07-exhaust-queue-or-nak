import React, { useEffect, useState } from "react";
import { api } from "../api";
import { formatResult } from "../format";

export default function Clients() {
  const [rows, setRows] = useState([]);
  const [pools, setPools] = useState([]);
  const [mac, setMac] = useState("");
  const [hostname, setHostname] = useState("");
  const [poolId, setPoolId] = useState(1);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  const load = async () => {
    const [cs, ps] = await Promise.all([api.clients(), api.pools()]);
    setRows(cs);
    setPools(ps);
  };
  useEffect(() => { load().catch(console.error); }, []);

  const poolName = (id) => {
    const p = pools.find((x) => x.id === id);
    return p ? `${p.id} · ${p.name}` : id ?? "未指定";
  };

  return (
    <div className="page">
      <h1>客户端签</h1>
      <p className="lead">MAC 与主机名。索址单要先认到客户端，再走 Discover；每行可切首选池（签切乙再回甲，甲段的耗尽排队/拒授结论按池保留）。</p>
      <div className="panel">
        <div className="row">
          <label>MAC<input value={mac} onChange={(e) => setMac(e.target.value)} placeholder="aa:33:01:00:00:99" data-testid="client-mac" /></label>
          <label>主机名<input value={hostname} onChange={(e) => setHostname(e.target.value)} placeholder="端甲-排队客" data-testid="client-host" /></label>
          <label>首选池
            <select value={poolId} onChange={(e) => setPoolId(+e.target.value)} data-testid="client-pool">
              {pools.map((p) => <option key={p.id} value={p.id}>{p.id} · {p.name}（{p.start_host}–{p.end_host}）</option>)}
            </select>
          </label>
          <button
            disabled={busy}
            data-testid="client-create"
            onClick={async () => {
              setBusy(true);
              try {
                const r = await api.createClient({ MAC: mac, 主机名: hostname, 首选池ID: poolId });
                setMsg("已登记：" + formatResult(r));
                setMac(""); setHostname("");
                await load();
              } catch (e) {
                setMsg(`登记失败：${e.message || e}`);
              } finally {
                setBusy(false);
              }
            }}
          >登记客户端</button>
          <button className="secondary" onClick={load}>刷新</button>
        </div>
        {msg && <div className="msg">{msg}</div>}
      </div>
      <div className="panel">
        <table>
          <thead><tr><th>ID</th><th>MAC</th><th>主机名</th><th>首选池（可切）</th><th>备注</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id} data-client-id={r.id}>
                <td>{r.id}</td>
                <td>{r.mac}</td>
                <td>{r.hostname}</td>
                <td>
                  <select
                    defaultValue={r.preferred_pool_id ?? ""}
                    key={`${r.id}-${r.preferred_pool_id}`}
                    data-testid={`client-pool-switch-${r.id}`}
                    onChange={async (e) => {
                      const next = +e.target.value;
                      try {
                        await api.switchClientPool({ 客户端ID: r.id, 首选池ID: next });
                        setMsg(`${r.hostname} 首选池已切到 ${poolName(next)}；原池耗尽结论仍保留在排队口/拒授壁`);
                        await load();
                      } catch (err) {
                        setMsg(`切池失败：${err.message || err}`);
                        await load();
                      }
                    }}
                  >
                    {pools.map((p) => <option key={p.id} value={p.id}>{p.id} · {p.name}</option>)}
                    {r.preferred_pool_id == null && <option value="">未指定</option>}
                  </select>
                </td>
                <td>{r.note}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
