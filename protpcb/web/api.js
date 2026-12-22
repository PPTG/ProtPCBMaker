// Thin REST / WebSocket client.

export class ApiError extends Error {}

async function handle(res) {
  if (res.status === 401 && !location.pathname.startsWith("/login")) {
    location.href = "/login";              // session ended (logged out, password changed)
    throw new ApiError("Login required");
  }
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const body = await res.json();
      msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch { /* not JSON */ }
    throw new ApiError(msg);
  }
  const type = res.headers.get("content-type") || "";
  return type.includes("application/json") ? res.json() : res.text();
}

export const api = {
  get: (url) => fetch(url).then(handle),
  send: (method, url, body) => fetch(url, {
    method,
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  }).then(handle),
  post(url, body) { return this.send("POST", url, body); },
  put(url, body) { return this.send("PUT", url, body); },
  patch(url, body) { return this.send("PATCH", url, body); },
  del(url) { return this.send("DELETE", url); },
  upload: (url, formData) => fetch(url, { method: "POST", body: formData }).then(handle),
};

// Auto-reconnecting event socket.
export function connectEvents(onEvent, onState) {
  let ws, timer;
  const open = () => {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${location.host}/api/ws`);
    ws.onopen = () => onState?.(true);
    ws.onmessage = (m) => onEvent(JSON.parse(m.data));
    ws.onclose = (e) => {
      if (e.code === 1008) { location.href = "/login"; return; }   // not logged in
      onState?.(false);
      clearTimeout(timer);
      timer = setTimeout(open, 1500);
    };
  };
  open();
}
