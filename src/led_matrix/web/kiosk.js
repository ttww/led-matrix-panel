"use strict";

if (kiosk) {
  document.body.classList.add("kiosk");
  const mouse = previewParams.get("mouse") !== "0";
  const feedback = previewParams.get("feedback") !== "0";
  document.body.classList.toggle("hide-mouse", !mouse);
  const ring = document.querySelector("#ring"), notice = document.querySelector("#notice");
  const snooze = document.querySelector("#snooze"), stop = document.querySelector("#stop");
  const display = previewParams.get("display");
  const headers = {"Content-Type": "application/json"};
  if (display) headers["X-Display"] = encodeURIComponent(display);
  let state, start, pending, dismiss, hover, busy = false;

  function updateCursor() {
    const active = hover && state?.taps?.some(([left, top, right, bottom]) =>
      hover.x >= left && hover.x < right && hover.y >= top && hover.y < bottom);
    frame.classList.toggle("clickable", Boolean(active));
  }

  function trace(point, e) {
    if (!point.dot) return;
    const dx = e.clientX - point.left, dy = e.clientY - point.top;
    const distance = Math.hypot(dx, dy), dot = point.dot;
    dot.classList.toggle("swipe", !point.ring && distance > 36);
    dot.classList.toggle("hold", distance < 16);
    dot.style.setProperty("--length", distance + "px");
    dot.style.setProperty("--angle", Math.atan2(dy, dx) + "rad");
  }

  function contact(point, e) {
    if (!feedback) return;
    const dot = point.dot = document.createElement("span");
    dot.className = "touch-mark";
    dot.setAttribute("aria-hidden", "true");
    dot.style.left = point.left + "px";
    dot.style.top = point.top + "px";
    document.body.append(dot);
    trace(point, e);
    function progress() {
      if (start !== point) return;
      const fraction = Math.min(1, (performance.now() - point.time) / 600);
      dot.style.setProperty("--progress", 100 * fraction + "%");
      if (fraction < 1) requestAnimationFrame(progress);
    }
    progress();
  }

  function mark(point, accepted) {
    if (!point?.dot) return;
    const dot = point.dot;
    dot.classList.add(accepted ? "hit" : "miss");
    dot.textContent = accepted ? "✓" : "×";
    setTimeout(() => dot.remove(), 650);
  }

  function message(text) {
    clearTimeout(dismiss);
    notice.textContent = text;
    dismiss = setTimeout(() => { notice.textContent = ""; }, 3000);
  }

  function applyStatus(next) {
    if (state?.ring?.id !== next.ring?.id) {
      clearTimeout(pending?.timer);
      pending?.dot?.remove();
      start?.dot?.remove();
      pending = start = null;
    }
    state = next;
    ring.hidden = !state.ring;
    document.querySelector("#sun").style.opacity = state.sunrise * .85;
    if (state.ring) {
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
      const response = await fetch("/kiosk/status", {headers, signal: AbortSignal.timeout(3000)});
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
    if (busy) return mark(point, false);
    busy = true;
    try {
      const response = await fetch("/kiosk/" + action, {method: "POST",
        headers, body: JSON.stringify(data),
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
      if (!e.detail && state?.ring) send(button.id, {id: state.ring.id});
    };
  }
  const touch = (point, gesture) => send("touch", {scene: point.scene, etag: point.etag,
    event: {gesture, x: point.x, y: point.y}}, point);
  function position(e) {
    const rect = frame.getBoundingClientRect();
    return {x: (e.clientX - rect.left) / rect.width, y: (e.clientY - rect.top) / rect.height};
  }
  ring.onpointermove = frame.onpointermove = e => {
    if (start?.id === e.pointerId) trace(start, e);
    if (mouse && e.currentTarget === frame && e.pointerType !== "touch") {
      hover = position(e);
      updateCursor();
    }
  };
  frame.onpointerleave = () => { hover = null; updateCursor(); };
  ring.oncontextmenu = frame.oncontextmenu = e => e.preventDefault();
  ring.onpointerdown = frame.onpointerdown = e => {
    if (!state || Boolean(state.ring) !== (e.currentTarget === ring) || !e.isPrimary || e.button !== 0 || busy) return;
    start = {id: e.pointerId, time: performance.now(), left: e.clientX, top: e.clientY,
      ...position(e), scene: state.scene, etag: state.etag, ring: state.ring?.id, stop: e.target === stop};
    contact(start, e);
    e.currentTarget.setPointerCapture(e.pointerId);
  };
  ring.onpointercancel = ring.onlostpointercapture = frame.onpointercancel = frame.onlostpointercapture = e => {
    if (e.pointerId === start?.id) {
      start.dot?.remove();
      start = null;
    }
  };
  ring.onpointerup = frame.onpointerup = e => {
    if (e.pointerId !== start?.id) return;
    const point = start;
    trace(point, e);
    start = null;
    const dx = e.clientX - point.left, dy = e.clientY - point.top;
    const distance = Math.hypot(dx, dy);
    const hold = performance.now() - point.time >= 600;
    if (point.dot) {
      point.dot.classList.toggle("hold", hold && distance < 16);
      point.dot.style.setProperty("--progress", "100%");
    }
    if (point.ring) {
      if (distance < 16 && point.ring === state?.ring?.id) {
        send(hold || point.stop ? "stop" : "snooze", {id: point.ring}, point);
      } else point.dot?.remove();
    } else if (distance > 36) {
      touch(point, Math.abs(dx) > Math.abs(dy) ? (dx > 0 ? "right" : "left") : (dy > 0 ? "down" : "up"));
    } else if (distance < 16) {
      if (hold) touch(point, "hold");
      else if (pending && Math.hypot(point.left - pending.left, point.top - pending.top) < 28) {
        clearTimeout(pending.timer);
        pending.dot?.remove();
        pending = null;
        touch(point, "double");
      } else {
        point.timer = setTimeout(() => {
          if (pending === point) pending = null;
          touch(point, "tap");
        }, 280);
        pending = point;
      }
    } else point.dot?.remove();
  };
  // Give the stream a chance to deliver its initial status before polling older receivers.
  setTimeout(pollKiosk, 800);
}
