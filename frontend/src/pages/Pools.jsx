import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { formatResult } from "../format";

const MODE_QUEUE = "排队等回收";
const MODE_NAK = "当场拒授";
const MODES = [MODE_QUEUE, MODE_NAK];

function IpChips({ ips, tone = "" }) {
  if (!ips || ips.length === 0) return <span className="seam-empty">无</span>;
  return (
    <div className={`ip-chips ${tone}`}>
      {ips.map((ip) => (
        <span key={ip} className="chip">{ip}</span>
      ))}
    </div>
  );
}

function PoolCard({ row, draft, onDraft, onSave, onReset, notice, busy, onFixture }) {
  const dirty = draft !== row.exhaust_mode;
  const isJia = row.name === "甲段" || row.network === "10.33.0";
  return (
    <section className="panel pool-card" data-pool-id={row.id} data-pool-name={row.name}>
      <div className="pool-head">
        <div>
          <h2 className="pool-title">
            <span className="pool-id">#{row.id}</span> {row.name}
            {isJia && <span className="tag tag-jia">甲段主袋</span>}
          </h2>
          <div className="pool-meta">
            网段 {row.network}.0 · 主机号 {row.start_host}–{row.end_host}（共 {row["主机总数"]} 个） · 网关 {row.gateway} · {row.note}
          </div>
        </div>
        <div className="kpi pool-kpi">
          <div className="cell"><div className="n">{row["主机总数"]}</div><div className="l">主机号总数</div></div>
          <div className="cell"><div className="n">{row["已用主机"]}</div><div className="l">已用</div></div>
          <div className="cell"><div className={`n ${row["空闲主机"] === 0 ? "danger-text" : "mint-text"}`}>{row["空闲主机"]}</div><div className="l">空闲旁读</div></div>
          <div className="cell"><div className={`n ${row["排队中"] > 0 ? "warn-text" : ""}`}>{row["排队中"]}</div><div className="l">排队中</div></div>
        </div>
      </div>

      <div className="pool-ips">
        <div className="ip-block">
          <div className="seam-title">已绑定 IP 列表（授址簿在绑集合）</div>
          <IpChips ips={row["已绑定IP"]} />
        </div>
        <div className="ip-block">
          <div className="seam-title">当前空闲主机号</div>
          <IpChips ips={row["空闲IP"]} tone="free" />
        </div>
      </div>

      <div className="mode-box" data-testid={`exhaust-mode-box-${row.id}`}>
        <div className="mode-head">
          <div>
            <div className="mode-title">耗尽落点听法（本池专用 · 唯一耗尽裁决）</div>
            <div className="mode-desc">
              池已耗尽时，一次 Discover 只走这一枚听法：{MODE_QUEUE}＝不发池耗尽 NAK，客户端进耗尽排队口，到期镰回收腾号后推进为可 Ack 的 Offer；
              {MODE_NAK}＝当场明确拒授并落拒授壁池耗尽记录，不产生排队项，回收后也不补 Offer。
              脉钉板的「止授」与「冲突换号」是另外两种落点，不能代替本听法。
            </div>
          </div>
          <div className="mode-current">
            当前生效：<span className={`mode-badge ${row.exhaust_mode === MODE_QUEUE ? "queue" : "nak"}`}>{row.exhaust_mode}</span>
          </div>
        </div>
        <div className="mode-controls">
          <div className="mode-seg" role="radiogroup" aria-label={`${row.name}耗尽落点听法`}>
            {MODES.map((m) => (
              <label key={m} className={`mode-opt ${draft === m ? "on" : ""} ${m === MODE_QUEUE ? "opt-queue" : "opt-nak"}`}>
                <input
                  type="radio"
                  name={`exhaust-mode-${row.id}`}
                  value={m}
                  checked={draft === m}
                  onChange={() => onDraft(row.id, m)}
                  data-testid={`mode-radio-${row.id}-${m}`}
                />
                <span className="mode-opt-label">{m}</span>
                <span className="mode-opt-hint">{m === MODE_QUEUE ? "排队等回收 → 回收后推进 Ack" : "当场拒授 → 拒授壁留痕"}</span>
              </label>
            ))}
          </div>
          <div className="mode-actions">
            <button
              onClick={() => onSave(row.id)}
              disabled={!dirty || busy}
              data-testid={`save-mode-${row.id}`}
              className={dirty ? "" : "secondary"}
            >
              保存听法
            </button>
            <button className="secondary" onClick={() => onReset(row.id)} disabled={!dirty || busy}>
              退回已生效档
            </button>
            {dirty && <span className="dirty-hint">● 已拨到「{draft}」但未保存；离开本页将退回「{row.exhaust_mode}」</span>}
            <Link className="queue-link" to={`/queue?pool=${row.id}`}>排队读口 →</Link>
          </div>
        </div>
        {notice && <div className={`msg ${notice.ok ? "ok-msg" : "err-msg"}`}>{notice.text}</div>}
      </div>

      <div className="fixture-box">
        <div className="fixture-info">
          <div className="seam-title">耗尽夹具</div>
          <div className="mode-desc">
            {isJia
              ? "产品自带夹具 empty-jia：把甲段范围内所有空闲主机号用夹具租约+占用映一次性授满（只动甲段，不碰乙段，不改听法）；可重复执行。"
              : "耗尽夹具 empty-jia 只针对甲段（10.33.0）；本池不提供该夹具。"}
          </div>
        </div>
        {isJia && (
          <button
            className="fixture-btn"
            onClick={() => onFixture(row.id)}
            disabled={busy}
            data-testid="fixture-empty-jia"
          >
            启用耗尽夹具 empty-jia
          </button>
        )}
      </div>
    </section>
  );
}

export default function Pools() {
  const [rows, setRows] = useState([]);
  const [drafts, setDrafts] = useState({});
  const [notices, setNotices] = useState({});
  const [busy, setBusy] = useState(false);
  const [loadErr, setLoadErr] = useState("");

  const load = useCallback(async () => {
    try {
      const data = await api.poolStatus();
      setRows(data);
      setDrafts((prev) => {
        const next = { ...prev };
        data.forEach((r) => {
          if (next[r.id] === undefined) next[r.id] = r.exhaust_mode;
        });
        return next;
      });
      setLoadErr("");
    } catch (e) {
      setLoadErr(String(e.message || e));
    }
  }, []);

  useEffect(() => { load().catch(console.error); }, [load]);

  const setNotice = (id, text, ok = true) => setNotices((prev) => ({ ...prev, [id]: { text, ok } }));

  const onDraft = (id, mode) => setDrafts((prev) => ({ ...prev, [id]: mode }));

  const onReset = (id) => {
    const row = rows.find((r) => r.id === id);
    if (row) setDrafts((prev) => ({ ...prev, [id]: row.exhaust_mode }));
  };

  const onSave = async (id) => {
    const mode = drafts[id];
    setBusy(true);
    try {
      const r = await api.setExhaustMode({ 池ID: id, 听法: mode });
      setNotice(id, `听法已保存并持久化：${r.池名} → ${r.听法}（整页重进仍在）`, true);
      await load();
    } catch (e) {
      setNotice(id, `保存失败：${e.message || e}`, false);
    } finally {
      setBusy(false);
    }
  };

  const onFixture = async () => {
    setBusy(true);
    try {
      const r = await api.fixture("empty-jia");
      setNotice(
        1,
        "夹具执行：" + formatResult(r) + `；范围 ${r.范围}；已绑定 ${r["已绑定IP"].length} 个`,
        true,
      );
      await load();
    } catch (e) {
      setNotice(1, `夹具执行失败：${e.message || e}`, false);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="page">
      <h1>网段池</h1>
      <p className="lead">
        可分配主机号段、网关与已绑定 IP 旁读。每个池各有一枚「耗尽落点听法」：池满时排队等回收，或当场拒授进拒授壁——两档互斥，一次耗尽 Discover 只有一种落点。
      </p>
      <div className="panel toolbar-panel">
        <button className="secondary" onClick={load} disabled={busy}>刷新池况</button>
        <span className="toolbar-hint">
          先抄甲段范围与已绑定 IP，再用现有客户端授满或启用 <code>empty-jia</code> 夹具，然后让未绑定客户端 Discover。
        </span>
        {loadErr && <span className="err-text">网段池读取失败：{loadErr}</span>}
      </div>
      {rows.map((r) => (
        <PoolCard
          key={r.id}
          row={r}
          draft={drafts[r.id] ?? r.exhaust_mode}
          onDraft={onDraft}
          onSave={onSave}
          onReset={onReset}
          notice={notices[r.id]}
          busy={busy}
          onFixture={onFixture}
        />
      ))}
    </div>
  );
}
