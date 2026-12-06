import React, { useEffect, useState } from "react";
import { api } from "../api";

const KIND_TONE = {
  池耗尽: "danger",
  止授: "warn",
  冲突: "warn",
  Request不符: "warn",
};

export default function Nak() {
  const [rows, setRows] = useState([]);
  const [q, setQ] = useState("");
  const [kind, setKind] = useState("全部");
  const [applied, setApplied] = useState({ q: "", kind: "全部" });
  const [loading, setLoading] = useState(false);

  const load = async (filters) => {
    setLoading(true);
    try {
      setRows(
        await api.naks({
          q: filters.q || undefined,
          kind: filters.kind === "全部" ? undefined : filters.kind,
        }),
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(applied).catch(console.error); }, [applied]);

  const applySearch = (nextQ = q, nextKind = kind) => {
    setApplied({ q: nextQ.trim(), kind: nextKind });
  };

  return (
    <div className="page">
      <h1>拒授壁</h1>
      <p className="lead">
        池耗尽（听法=当场拒授）、止授中、冲突后无空闲、Request 与 Offer 不符等，都会在这里留下拒授迹。
        「池耗尽」记录带池与落点分类，可按原因/主机名/MAC/客户端 ID 检索；排队等回收档的耗尽 Discover 不在这里落账。
      </p>
      <div className="panel">
        <div className="row">
          <label>检索（原因 / 主机名 / MAC / 客户端ID / 池）
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter") applySearch(); }}
              placeholder="例如：池耗尽"
              data-testid="nak-search"
            />
          </label>
          <label>分类
            <select
              value={kind}
              onChange={(e) => { setKind(e.target.value); applySearch(q, e.target.value); }}
              data-testid="nak-kind"
            >
              <option>全部</option>
              <option>池耗尽</option>
              <option>止授</option>
              <option>冲突</option>
              <option>Request不符</option>
            </select>
          </label>
          <button onClick={() => applySearch()}>检索</button>
          <button
            className="secondary"
            onClick={() => { setQ(""); setKind("全部"); setApplied({ q: "", kind: "全部" }); }}
          >
            清空
          </button>
          <button className="secondary" onClick={() => load(applied)}>刷新</button>
          {loading && <span className="toolbar-hint">读取中…</span>}
        </div>
        <div className="kpi">
          <div className="cell"><div className="n danger-text">{rows.filter((r) => r.kind === "池耗尽").length}</div><div className="l">当前结果内 · 池耗尽</div></div>
          <div className="cell"><div className="n warn-text">{rows.filter((r) => r.kind === "止授").length}</div><div className="l">止授拒授</div></div>
          <div className="cell"><div className="n">{rows.length}</div><div className="l">拒授记录数</div></div>
        </div>
      </div>
      <div className="panel">
        <table>
          <thead><tr><th>ID</th><th>客户端</th><th>池</th><th>分类</th><th>落点</th><th>原因</th><th>时间</th></tr></thead>
          <tbody>
            {rows.length === 0 && (
              <tr><td colSpan={7} className="seam-empty">拒授壁无记录</td></tr>
            )}
            {rows.map((r) => (
              <tr key={r.id} data-nak-id={r.id} data-kind={r.kind || ""}>
                <td>{r.id}</td>
                <td>{r.client_id}{r.client_hostname ? ` · ${r.client_hostname}` : ""}{r.client_mac ? <div className="sub">{r.client_mac}</div> : null}</td>
                <td>{r.pool_id ? `${r.pool_id} · ${r.pool_name || ""}` : "—"}</td>
                <td>{r.kind ? <span className={`qbadge ${KIND_TONE[r.kind] || ""}`}>{r.kind}</span> : "—"}</td>
                <td>{r.landing || "—"}</td>
                <td className={r.kind === "池耗尽" ? "danger-text" : ""}>{r.reason}</td>
                <td>{r.at}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
