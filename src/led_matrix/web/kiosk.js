"use strict";

if (kiosk) {
  document.body.classList.add("kiosk");
  const mouse = previewParams.get("mouse") !== "0";
  const feedback = previewParams.get("feedback") !== "0";
  document.body.classList.toggle("hide-mouse", !mouse);
  const ring = document.querySelector("#ring"), notice = document.querySelector("#notice");
  const snooze = document.querySelector("#snooze"), stop = document.querySelector("#stop");
  let state, start, pending, dismiss, hover, busy = false;

  function updateCursor() {
    const active = hover && state?.taps?.some(([left, top, right, bottom]) =>
      hover.x >= left && hover.x < right && hover.y >= top && hover.y < bottom);
    frame.classList.toggle("clickable", Boolean(active));
  }

  function mark(point, accepted) {
    if (!feedback || !point) return;
    const dot = document.createElement("span");
    dot.className = accepted ? "touch-mark" : "touch-mark miss";
    dot.textContent = accepted ? "✓" : "×";
    dot.setAttribute("aria-hidden", "true");
    dot.style.left = point.left + "px";
    dot.style.top = point.top + "px";
    document.body.append(dot);
    setTimeout(() => dot.remove(), 650);
  }

  function message(text) {
    clearTimeout(dismiss);
    notice.textContent = text;
    dismiss = setTimeout(() => { notice.textContent = ""; }, 3000);
  }

  function applyStatus(next) {
    state = next;
    ring.hidden = !state.ring;
    document.querySelector("#sun").style.opacity = state.sunrise * .85;
    if (state.ring) {
      clearTimeout(pending?.timer);
      pending = start = null;
      document.querySelector("#name").textContent = state.ring.name;
      ring.querySelector("strong").textContent = state.ring.time;
      snooze.textContent = "Snooze · " + state.ring.snooze + " min";
      if (state.audio) message(state.audio);
    }
    updateCursor();
  }

  frame.addEventListener("kioskstatus", () => applyStatus(frame.kioskStatus));
  if (frame.kioskStatus) applyStatus(frame.kioskStatus);

  async function refresh() {
    try {
      const response = await fetch("/kiosk/status", {signal: AbortSignal.timeout(3000)});
      if (!response.ok) throw new Error();
      const next = await response.json();
      if (!frame.kioskStatus || busy) applyStatus(next);
    } catch {
      if (!frame.kioskStatus) {
        state = null;
        message("Waiting for receiver…");
        updateCursor();
      }
    }
  }

  async function pollKiosk() {
    if (!busy && !document.hidden && !frame.kioskStatus) await refresh();
    setTimeout(pollKiosk, 800);
  }

  async function send(action, data, point) {
    if (busy) return;
    busy = true;
    try {
      const response = await fetch("/kiosk/" + action, {method: "POST",
        headers: {"Content-Type": "application/json"}, body: JSON.stringify(data),
        signal: AbortSignal.timeout(4000)});
      mark(point, response.ok && response.headers.get("X-Kiosk-Hit") === "1");
      if (!response.ok) message(await response.text() || "Action unavailable");
      await refresh();
    } catch {
      mark(point, false);
      message("Receiver unavailable");
    }
    finally { busy = false; }
  }

  for (const button of [stop, snooze]) {
    button.onclick = e => {
      if (state?.ring) send(button.id, {id: state.ring.id}, e.detail ? {left: e.clientX, top: e.clientY} : null);
    };
  }
  const touch = (point, gesture) => send("touch", {scene: point.scene, etag: point.etag,
    event: {gesture, x: point.x, y: point.y}}, point);
  function position(e) {
    const rect = frame.getBoundingClientRect();
    return {x: (e.clientX - rect.left) / rect.width, y: (e.clientY - rect.top) / rect.height};
  }
  if (mouse) {
    frame.onpointermove = e => {
      if (e.pointerType === "touch") return;
      hover = position(e);
      updateCursor();
    };
    frame.onpointerleave = () => { hover = null; updateCursor(); };
  }
  frame.oncontextmenu = e => e.preventDefault();
  frame.onpointerdown = e => {
    if (!state || state.ring || !e.isPrimary || e.button !== 0 || busy) return;
    start = {id: e.pointerId, time: performance.now(), left: e.clientX, top: e.clientY,
      ...position(e), scene: state.scene, etag: state.etag};
    frame.setPointerCapture(e.pointerId);
  };
  frame.onpointercancel = frame.onlostpointercapture = () => { start = null; };
  frame.onpointerup = e => {
    if (e.pointerId !== start?.id) return;
    const point = start;
    start = null;
    const dx = e.clientX - point.left, dy = e.clientY - point.top;
    const distance = Math.hypot(dx, dy);
    if (distance > 36) {
      touch(point, Math.abs(dx) > Math.abs(dy) ? (dx > 0 ? "right" : "left") : (dy > 0 ? "down" : "up"));
    } else if (distance < 16) {
      if (performance.now() - point.time >= 600) touch(point, "hold");
      else if (pending && Math.hypot(point.left - pending.left, point.top - pending.top) < 28) {
        clearTimeout(pending.timer);
        pending = null;
        touch(point, "double");
      } else {
        point.timer = setTimeout(() => {
          if (pending === point) pending = null;
          touch(point, "tap");
        }, 280);
        pending = point;
      }
    }
  };
  // Give the stream a chance to deliver its initial status before polling older receivers.
  setTimeout(pollKiosk, 800);
}
