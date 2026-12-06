/** 把接口结果收成一句人话，禁止吐原始 JSON。 */
export function formatResult(x) {
  if (x == null) return "";
  if (typeof x === "string") return x;
  if (typeof x !== "object") return String(x);
  if (Array.isArray(x)) return `共 ${x.length} 条`;

  const 结果 = x.结果 ?? x.result;
  const 说明 = x.说明 ?? x.detail ?? x.Detail;
  const parts = [];
  if (结果) parts.push(String(结果));
  if (说明) parts.push(String(说明));
  if (x.落点) parts.push(`落点 ${x.落点}`);
  if (x.听法) parts.push(`听法 ${x.听法}`);
  if (x.队列ID != null) parts.push(`排队#${x.队列ID}`);
  if (x.队列位 != null) parts.push(`队位列第 ${x.队列位}`);
  if (x.队列状态) parts.push(x.队列状态);
  if (x.OfferID != null) parts.push(`Offer ${x.OfferID}`);
  if (x.IP) parts.push(`IP ${x.IP}`);
  if (x.XID) parts.push(`事务 ${x.XID}`);
  if (x.租约ID != null) parts.push(`租约 ${x.租约ID}`);
  if (x.到期) parts.push(`到期 ${x.到期}`);
  if (x.夹具) parts.push(`夹具 ${x.夹具}`);
  if (x.本次新增绑定 != null) parts.push(`新增绑定 ${x.本次新增绑定}`);
  if (x.主机总数 != null) parts.push(`主机号 ${x.主机总数}`);
  if (x.空闲主机 != null) parts.push(`空闲 ${x.空闲主机}`);
  if (x.已用尽 !== undefined) parts.push(x.已用尽 ? "池已耗尽" : "池有余号");
  if (x.推进队列ID != null) parts.push(`排队#${x.推进队列ID}→Offer#${x.推进OfferID} ${x.推进IP}`);
  if (x.排队推进 && x.推进队列ID == null) parts.push(x.排队推进);
  if (x.推进数 != null) parts.push(`推进 ${x.推进数} 笔`);
  if (x.lease_sec != null) {
    parts.push(
      `租约${x.lease_sec}秒 · T1 ${x.t1_ratio} · T2 ${x.t2_ratio} · 提前续${x.early_renew} · 粘滞${x.sticky_ip} · 冲突${x.conflict_probe} · 止授${x.stop_grant}`,
    );
  }
  if (x.对齐 != null) {
    parts.push(x.对齐 ? "授址与占用合缝" : "授址与占用撕裂");
    if (x.授址绑定数 != null) parts.push(`绑定${x.授址绑定数}`);
    if (x.占用数 != null) parts.push(`占用${x.占用数}`);
  }
  if (parts.length) return parts.join(" · ");
  const keys = Object.keys(x);
  if (!keys.length) return "完成";
  return keys.map((k) => `${k} ${x[k]}`).join(" · ");
}
