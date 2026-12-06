const base = "/api";

async function req(path, opts) {
  const r = await fetch(base + path, {
    headers: { "Content-Type": "application/json", ...(opts?.headers || {}) },
    ...opts,
  });
  const text = await r.text();
  let data;
  try { data = text ? JSON.parse(text) : null; } catch { data = { raw: text }; }
  if (!r.ok) throw new Error((data && (data.detail || data.说明)) || r.statusText);
  return data;
}

function qs(params) {
  const usp = new URLSearchParams();
  Object.entries(params || {}).forEach(([k, v]) => {
    if (v !== null && v !== undefined && v !== "") usp.append(k, v);
  });
  const s = usp.toString();
  return s ? `?${s}` : "";
}

export const api = {
  pools: () => req("/网段池"),
  poolStatus: () => req("/网段池/池况"),
  setExhaustMode: (body) => req("/网段池/耗尽听法", { method: "POST", body: JSON.stringify(body) }),
  fixture: (name) => req(`/夹具/${encodeURIComponent(name)}`, { method: "POST" }),
  clients: () => req("/客户端签"),
  createClient: (body) => req("/客户端签", { method: "POST", body: JSON.stringify(body) }),
  switchClientPool: (body) => req("/客户端签/换池", { method: "POST", body: JSON.stringify(body) }),
  offers: () => req("/索址单"),
  discover: (body) => req("/索址单/discover", { method: "POST", body: JSON.stringify(body) }),
  request: (body) => req("/索址单/request", { method: "POST", body: JSON.stringify(body) }),
  leases: () => req("/授址簿"),
  renewals: () => req("/续租鼓"),
  renew: (body) => req("/续租鼓/续", { method: "POST", body: JSON.stringify(body) }),
  reclaim: (id) => req("/到期镰/回收", { method: "POST", body: JSON.stringify({ ID: id }) }),
  naks: (params) => req(`/拒授壁${qs(params)}`),
  queue: (params) => req(`/耗尽排队${qs(params)}`),
  queueWake: (body = {}) => req("/耗尽排队/推进", { method: "POST", body: JSON.stringify(body) }),
  half: () => req("/半协商"),
  halfAbort: (id) => req("/半协商/放弃", { method: "POST", body: JSON.stringify({ ID: id }) }),
  policy: () => req("/脉钉板"),
  setPolicy: (body) => req("/脉钉板", { method: "POST", body: JSON.stringify(body) }),
  occupancy: () => req("/占用映"),
  events: () => req("/脉迹卷"),
  verify: () => req("/授占合缝"),
  health: () => req("/健康"),
};
