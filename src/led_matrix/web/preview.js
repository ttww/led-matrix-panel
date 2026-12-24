"use strict";

const previewParams = new URLSearchParams(location.search);
const previewWidth = Number(previewParams.get("width"));
const previewHeight = Number(previewParams.get("height"));
const previewQuery = previewWidth && previewHeight ? "?width=" + previewWidth + "&height=" + previewHeight +
  (previewParams.has("display") ? "&display=" + encodeURIComponent(previewParams.get("display")) : "") : "";

async function decodeTile(blob, image) {
  if (!image && typeof createImageBitmap === "function") return createImageBitmap(blob);
  image ??= new Image();
  const url = URL.createObjectURL(blob);
  try {
    image.src = url;
    await image.decode();
    return image;
  } finally {
    URL.revokeObjectURL(url);
  }
}

// Do not replace the live scene until every changed tile has decoded.
async function readLayers(bytes, previous) {
  const end = bytes.indexOf(10);
  if (end < 0) throw new Error("Missing layer manifest");
  const scene = JSON.parse(new TextDecoder().decode(bytes.subarray(0, end)));
  const tiles = scene.drop ? new Map(previous) : new Map();
  for (const token of scene.drop || []) tiles.delete(token);
  const pending = [];
  let offset = end + 1;
  for (const {token, length} of scene.layers) {
    if (length) {
      const png = bytes.subarray(offset, offset + length);
      tiles.set(token, null);
      pending.push(decodeTile(new Blob([png], {type: "image/png"})).then(image => tiles.set(token, image)));
      offset += length;
    } else if (!tiles.has(token)) {
      if (!previous.has(token)) throw new Error("Missing layer");
      tiles.set(token, previous.get(token));
    }
  }
  if (offset !== bytes.length) throw new Error("Invalid layer packet size");
  await Promise.all(pending);
  return {...scene, tiles};
}

async function readFrame(response, target) {
  const image = await decodeTile(await response.blob(), target);
  const width = image.naturalWidth || image.width, height = image.naturalHeight || image.height;
  return {width, height, tiles: new Map([["frame", image]]), filters: [100, 100, 100],
    layers: [{x: 0, y: 0, width, height, opacity: 100, token: "frame"}]};
}

function paintScene(frame, scene, draft) {
  const {width, height, tiles, filters, layers} = scene;
  if (frame.width !== width) frame.width = width;
  if (frame.height !== height) frame.height = height;
  const ctx = frame.getContext("2d");
  ctx.fillStyle = "black";
  ctx.fillRect(0, 0, width, height);
  function paint(layer) {
    ctx.globalAlpha = layer.opacity / 100;
    ctx.drawImage(tiles.get(layer.token), layer.x, layer.y, layer.width, layer.height);
    ctx.globalAlpha = 1;
  }
  const widgets = layers.filter(layer => layer.role !== "feedback");
  if (draft) {
    const byId = new Map(widgets.map(layer => [layer.id, layer]));
    const edge = (value, pixels) => Math.round(value * pixels / draft.size);
    for (const w of draft.windows) {
      const layer = byId.get(w.id);
      if (!layer) continue;
      byId.delete(w.id);
      if (!w.visible) continue;
      const x = edge(w.x, width), y = edge(w.y, height);
      paint({...layer, x, y, opacity: w.opacity ?? 100,
        width: edge(w.x + w.width, width) - x, height: edge(w.y + w.height, height) - y});
    }
    // Automation overlays are not part of the editor's saved windows.
    byId.forEach(paint);
  } else widgets.forEach(paint);
  const brightness = scene.calibration ? 100 : filters[2];
  if (filters[0] !== 100 || filters[1] !== 100 || brightness !== 100) {
    ctx.filter = "saturate(" + filters[0] + "%) contrast(" + filters[1] + "%) brightness(" + brightness + "%)";
    ctx.drawImage(frame, 0, 0);
    ctx.filter = "none";
  }
  if (scene.calibration) {
    // Match the panel's RGB curves and apply the brightness limit last.
    const table = Uint8Array.from(atob(scene.calibration), c => c.charCodeAt(0) * filters[2] / 100);
    const image = ctx.getImageData(0, 0, width, height), pixels = image.data;
    for (let i = 0; i < pixels.length; i += 4) {
      pixels[i] = table[pixels[i]];
      pixels[i+1] = table[256 + pixels[i+1]];
      pixels[i+2] = table[512 + pixels[i+2]];
    }
    ctx.putImageData(image, 0, 0);
  }
  for (const layer of layers) if (layer.role === "feedback") paint(layer);
}

// Network chunks can split the length prefix, a PNG or a sequence of packets.
async function* layerPackets(reader) {
  let chunk = new Uint8Array();
  async function take(count) {
    const bytes = new Uint8Array(count);
    let offset = 0;
    while (offset < count) {
      if (!chunk.length) {
        // The receiver sends a heartbeat every five seconds, even on a static scene.
        const timeout = setTimeout(() => reader.cancel().catch(() => {}), 15000);
        try {
          const {value, done} = await reader.read();
          if (done) throw new Error("Layer stream closed");
          chunk = value;
        } finally {
          clearTimeout(timeout);
        }
      }
      const n = Math.min(chunk.length, count - offset);
      bytes.set(chunk.subarray(0, n), offset);
      offset += n;
      chunk = chunk.subarray(n);
    }
    return bytes;
  }
  for (;;) {
    const length = new DataView((await take(4)).buffer).getUint32(0);
    if (length > 80 * 1024 * 1024) throw new Error("Oversized layer packet");
    if (length) yield await take(length);
  }
}

// Keep the last complete image visible while the next request is in flight.
function watchPreview(frame, url, onLive = () => {}) {
  const legacy = frame.tagName === "IMG";
  let layered = !legacy && previewParams.get("driver") !== "frame";
  const layerUrl = url.replace("/frame.png", "/layers");
  const kioskView = location.pathname === "/kiosk";
  let timer, controller, tag, scene, draft, unchanged = 0;
  if (layered) frame.previewDraft = (windows, size) => {
    draft = windows ? {windows, size} : null;
    if (scene) paintScene(frame, scene, draft);
  };

  function commit(next, signal) {
    if (signal.aborted) return;
    if (!legacy) paintScene(frame, next, draft);
    for (const [token, image] of scene?.tiles || []) {
      if (next.tiles.get(token) !== image) image.close?.();
    }
    scene = next;
    frame.revision = scene.revision;
    frame.style.imageRendering = scene.width > 128 ? "auto" : "pixelated";
    frame.dataset.ready = "1";
    if (scene.kiosk) {
      frame.kioskStatus = scene.kiosk;
      frame.dispatchEvent(new Event("kioskstatus"));
    }
    onLive(true);
    if (!legacy) frame.dispatchEvent(new Event("load"));
  }

  async function refresh() {
    if (document.hidden) return;
    controller = new AbortController();
    const {signal} = controller;
    const start = performance.now();
    try {
      const headers = tag ? {"If-None-Match": tag} : {};
      if (kioskView || layered) headers["X-Layer-Stream"] = kioskView ? "kiosk" : "preview";
      if (layered) {
        if (scene) headers["X-Layer-Cache"] = [...scene.tiles.keys()].slice(0, 128).join(",");
      }
      let response = await fetch(layered ? layerUrl : url, {signal, headers});
      if (response.headers.get("Content-Type") === "application/vnd.ledi.layers") {
        let tiles = new Map();
        for await (const packet of layerPackets(response.body.getReader())) {
          const next = await readLayers(packet, tiles);
          if (signal.aborted) return;
          commit(next, signal);
          tiles = next.tiles;
        }
        return;
      }
      // Older receivers still answer with one scene per request.
      if (layered && [404, 413].includes(response.status)) {
        layered = false;
        draft = null;
        delete frame.previewDraft;
        response = await fetch(url, {signal, headers: kioskView ? {"X-Layer-Stream": "kiosk"} : {}});
      }
      if (response.status !== 304) {
        if (!response.ok) throw new Error("Preview unavailable");
        const next = layered ? await readLayers(new Uint8Array(await response.arrayBuffer()), scene?.tiles || new Map())
          : await readFrame(response, legacy ? frame : undefined);
        if (signal.aborted) return;
        commit(next, signal);
        tag = response.headers.get("ETag");
      } else onLive(true);
      unchanged = response.status === 304 ? unchanged + 1 : 0;
      const interval = unchanged >= 5 ? 250 : scene.width <= 256 && unchanged < 3 ? 40 : 100;
      timer = setTimeout(refresh, Math.max(0, interval - (performance.now() - start)));
    } catch {
      if (signal.aborted) return;
      controller.abort();
      tag = null;
      frame.kioskStatus = null;
      onLive(false);
      timer = setTimeout(refresh, 1000);
    }
  }

  function pause() {
    clearTimeout(timer);
    controller?.abort();
    frame.kioskStatus = null;
    tag = null;
  }
  function visibility() {
    pause();
    if (!document.hidden) refresh();
  }
  document.addEventListener("visibilitychange", visibility);
  refresh();
  return () => {
    pause();
    document.removeEventListener("visibilitychange", visibility);
    for (const image of scene?.tiles.values() || []) image.close?.();
    delete frame.previewDraft;
  };
}
