"use strict";

const $ = id => document.getElementById(id);
const clone = value => JSON.parse(JSON.stringify(value));
let baseSet, manualPending = false, selectionOnly = false;
const placeholders = new WeakMap();
let schema, size, sets, active, selected, original, etag, drag;
let dirty = false, writing = false, conflict = false, timer, error = false;
let displayLocation;
let uploads = 0, savePending = false, flushPending = false, saved = false;
const windows = () => sets.get(active).windows;
const definition = w => schema.modules[w.module];
const label = w => {
  const m = definition(w);
  return [m.window.id, m.label].includes(w.id) ? m.label : m.label + " · " + w.id;
};

function element(tag, props = {}) {
  return Object.assign(document.createElement(tag), props);
}

function options(select, choices, value) {
  select.replaceChildren(...choices.map(choice => new Option(choice, choice)));
  select.value = value;
}

async function request(path, init) {
  const response = await fetch(path, init);
  if (!response.ok) {
    const message = response.headers.get("Content-Type")?.includes("application/json")
      ? (await response.json()).error : await response.text();
    throw Object.assign(new Error(message || "HTTP " + response.status), {status: response.status});
  }
  return response;
}

function status(message, failed = false) {
  const field = $("status");
  if (field.textContent !== message) field.textContent = message;
  field.classList.toggle("error", failed);
}

function notice(message = "") {
  $("notice").textContent = message;
  $("notice").hidden = !message;
}

function pause() {
  conflict = true;
  $("save").disabled = true;
  status("Layout changed elsewhere", true);
  notice("Reload to use the current receiver layout. Your edits have been paused.");
  document.querySelector("main").inert = true;
  $("retry").hidden = true;
}

let draftVisible = false;
function previewDraft() {
  draftVisible = true;
  $("frame").previewDraft?.(windows(), size);
}

function finishPreviewDraft() {
  const frame = $("frame");
  if (draftVisible && !drag && !dirty && !writing && !error && !conflict && frame.revision === etag) {
    draftVisible = false;
    frame.previewDraft?.(null);
  }
}

function change() {
  selectionOnly = false;
  previewDraft();
  dirty = true;
  saved = false;
  if (conflict) return;
  status(savePending ? "Saving…" : "Sending…");
  if (!timer && !writing) timer = setTimeout(send, drag ? 50 : 100);
}

function flushChanges() {
  clearTimeout(timer);
  if (writing) flushPending = dirty;
  else send();
}

// Serialize writes and keep only the latest draft while a request is in flight.
async function send() {
  timer = null;
  if (!dirty || writing || conflict || drag) return;
  dirty = false;
  writing = true;
  const persist = savePending;
  savePending = false;
  error = false;
  $("retry").hidden = true;
  const headers = {"Content-Type": "application/json", "If-Match": etag};
  const manual = manualPending, selectOnly = selectionOnly;
  manualPending = selectionOnly = false;
  if (persist) {
    baseSet = active;
    headers["X-Save-Layout"] = headers["X-Select-Set"] = "1";
  } else if (manual) {
    headers["X-Manual-Set"] = encodeURIComponent(active);
  }
  const snapshot = {active_set: baseSet, ...sets.get(baseSet),
    sets: Object.fromEntries([...sets].filter(([name]) => name !== baseSet))};
  try {
    const response = selectOnly
      ? await request("/inputs/scene", {method: "POST", headers})
      : await request("/layout", {method: "PUT", headers, body: JSON.stringify(snapshot, (key, value) =>
          key === "windows" && Array.isArray(value)
            ? value.filter(w => !placeholders.has(w) || placeholders.get(w) !== JSON.stringify(w)) : value)});
    etag = response.headers.get("ETag");
    notice();
    if (!dirty) {
      saved = persist;
      if (saved) original = clone(selected);
      status(saved ? "Saved" : "In sync");
    }
  } catch (e) {
    manualPending ||= manual;
    savePending ||= persist;
    if (e.status === 412) pause();
    else if (!dirty) {
      status(persist ? "Save failed" : "Edits pending", true);
      notice(e.message);
      error = true;
      $("retry").hidden = false;
    }
  } finally {
    writing = false;
    // The stream can deliver the matching scene before the PUT completes.
    finishPreviewDraft();
    if (flushPending) {
      flushPending = false;
      send();
    } else if (dirty) change();
  }
}

$("save").onclick = () => {
  savePending = true;
  change();
  flushChanges();
};
window.addEventListener("keydown", e => {
  if ($("displayDialog").open || $("outputDialog").open || $("alarmDialog").open || $("rulesDialog").open || $("linksDialog").open || $("topicsDialog").open) return;
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
    e.preventDefault();
    $("save").click();
  }
});
$("retry").onclick = change;
$("reload").onclick = () => location.reload();
window.addEventListener("beforeunload", e => {
  if (dirty || writing || error || uploads) {
    e.preventDefault();
    e.returnValue = true;
  }
});

function showSet(name) {
  active = name;
  options($("sets"), [...sets.keys()].sort((a, b) => a.localeCompare(b)), active);
  const list = windows();
  for (const m of Object.values(schema.modules)) {
    if (list.some(w => w.module === m.window.module)) continue;
    const w = clone(m.window);
    while (list.some(other => other.id === w.id)) w.id += "-new";
    w.visible = false;
    // Visiting a scene must not add the editor's unused modules to the shared library.
    placeholders.set(w, JSON.stringify(w));
    list.push(w);
  }
  if (drag) {
    cancelAnimationFrame(drag.frame);
    clearTimeout(drag.timer);
  }
  drag = null;
  select([...list].reverse().find(w => w.visible) || list[0]);
}

$("sets").onchange = e => {
  const clean = !dirty && !writing && !error;
  manualPending = true;
  showSet(e.target.value);
  change();
  selectionOnly = clean;
  flushChanges();
};

function nameSet(copy) {
  const entered = prompt(copy ? "Name for the new copy" : "Rename layout set", copy ? "" : active);
  if (entered === null) return;
  const name = entered.replace(/^[\s\u200b]+|[\s\u200b]+$/gu, "");
  if (!copy && name === active) return;
  // Match Python's str.isprintable() before changing the active set.
  if (!name || sets.has(name) || [...name].length > 64 || /[^\p{L}\p{M}\p{N}\p{P}\p{S} ]/u.test(name)) {
    notice("Choose a unique, printable set name of up to 64 characters.");
    return;
  }
  sets.set(name, copy ? clone(sets.get(active)) : sets.get(active));
  if (!copy) {
    if (active === baseSet) baseSet = name;
    sets.delete(active);
    for (const set of sets.values()) {
      for (const w of set.windows) {
        for (const binding of Object.values(w.events || {})) {
          if (binding.action === "scene" && binding.target === active) binding.target = name;
        }
      }
    }
  }
  manualPending = name !== baseSet;
  showSet(name);
  change();
  flushChanges();
}
$("copy").onclick = () => nameSet(true);
$("rename").onclick = () => nameSet(false);

function select(w) {
  if (selected !== w) original = clone(w);
  selected = w;
  layers();
  properties();
  outline();
}

function layers() {
  const stack = windows();
  $("up").disabled = selected === stack.at(-1);
  $("down").disabled = selected === stack[0];
  $("layers").replaceChildren();
  for (const w of [...stack].reverse()) {
    const row = element("div", {className: "layer" + (w === selected ? " active" : "")});
    const check = element("input", {type: "checkbox", checked: w.visible});
    check.setAttribute("aria-label", "Show " + label(w));
    check.onchange = () => {
      const before = selected === w ? original : clone(w);
      w.visible = check.checked;
      select(w);
      original = before;
      change();
    };
    const button = element("button", {textContent: label(w), title: label(w)});
    button.setAttribute("aria-pressed", w === selected);
    button.onclick = () => select(w);
    row.append(check, button);
    $("layers").append(row);
  }
}

function moveLayer(step) {
  const list = windows(), from = list.indexOf(selected), to = from + step;
  if (from < 0 || !list[to]) return;
  [list[from], list[to]] = [list[to], list[from]];
  layers();
  change();
}
$("up").onclick = () => moveLayer(1);
$("down").onclick = () => moveLayer(-1);
$("revert").onclick = () => {
  Object.assign(selected, clone(original));
  select(selected);
  change();
};

const geometry = {x: "X", y: "Y", width: "Width", height: "Height"};
const clamp = (n, min, max) => Math.max(min, Math.min(n, max));
function resize(w, width, height) {
  w.width = clamp(width, 1, size - w.x);
  w.height = clamp(height, 1, size - w.y);
}
function move(w, x, y) {
  w.x = clamp(x, 0, size - w.width);
  w.y = clamp(y, 0, size - w.height);
}
function outline() {
  const box = $("selection"), w = selected;
  box.hidden = !w.visible;
  const percent = n => n * 100 / size + "%";
  Object.assign(box.style, {left: percent(w.x), top: percent(w.y),
    width: percent(w.width), height: percent(w.height)});
  for (const key in geometry) $(key).value = w[key];
}

const stage = $("stage");
let previewUrl, stopPreview;
function updatePreview() {
  const panel = editorDevices[editorId];
  const remote = editorId !== "@matrix";
  // Edit in logical coordinates, before the physical panel rotation.
  let [width, height] = remote ? panel.size ?? [size, size] : [previewWidth, previewHeight];
  if (remote && Number(panel.settings.rotation) % 180) [width, height] = [height, width];
  const query = width && height ? "?width=" + width + "&height=" + height +
    (remote ? "&display=" + encodeURIComponent(editorId) : "") : "";
  const enabled = $("previewEnabled").checked;
  const url = enabled ? "/frame.png" + (query || "?live") : "";
  if (url === previewUrl) return;
  previewUrl = url;
  stopPreview?.();
  stage.hidden = $("live").hidden = $("resolution").hidden = !enabled;
  $("live").classList.remove("on");
  stage.style.aspectRatio = query ? width + "/" + height : "";
  stage.style.width = query ? "min(calc(100% - 32px), max(320px, 100vh - 374px) * " + (width / height) + ")" : "";
  $("fullScreen").href = "/" + query;
  $("openKiosk").href = "/kiosk" + query;
  if (!enabled) return;
  const frame = $("frame");
  stopPreview = watchPreview(frame, url, live => {
    $("live").classList.toggle("on", live);
    if (live) $("resolution").textContent = frame.width + " × " + frame.height;
    if (live) finishPreviewDraft();
  });
}

stage.onpointerdown = e => {
  if (e.button !== 0 || !e.isPrimary || drag) return;
  const rect = stage.getBoundingClientRect();
  const scaleX = size / rect.width, scaleY = size / rect.height;
  const x = Math.floor((e.clientX - rect.left) * scaleX);
  const y = Math.floor((e.clientY - rect.top) * scaleY);
  if (e.target !== $("resize") && e.target !== $("move")) {
    const hit = [...windows()].reverse().find(w => w.visible &&
      x >= w.x && y >= w.y && x < w.x + w.width && y < w.y + w.height);
    if (!hit) return;
    if (selected !== hit) select(hit);
  }
  stage.setPointerCapture(e.pointerId);
  drag = {x: e.clientX, y: e.clientY, scaleX, scaleY, widget: selected,
    start: {...selected}, resize: e.target === $("resize"), id: e.pointerId};
};

// Send only the latest geometry. A stationary pointer renews the short preview lease.
function queueDrag(d) {
  d.pending = true;
  if (d.sending || conflict) return;
  clearTimeout(d.timer);
  d.timer = setTimeout(() => sendDrag(d), Math.max(0, (d.next || 0) - performance.now()));
}

async function sendDrag(d) {
  if (drag !== d || conflict) return;
  if (writing) {
    d.timer = setTimeout(() => sendDrag(d), 50);
    return;
  }
  const {id, x, y, width, height} = d.widget;
  d.next = performance.now() + 50;
  d.pending = false;
  d.sending = writing = true;
  try {
    await request("/layout/preview", {
      method: "PUT", headers: {"Content-Type": "application/json", "If-Match": etag},
      body: JSON.stringify({scene: active, widget: {id, x, y, width, height}}),
      signal: AbortSignal.timeout(1500)
    });
  } catch (e) {
    // The final layout write still works if a preview packet fails.
    if (e.status === 412) pause();
  } finally {
    d.sending = writing = false;
    if (drag === d && !conflict) {
      if (d.pending) queueDrag(d);
      else d.timer = setTimeout(() => sendDrag(d), 750);
    } else if (flushPending || dirty) {
      flushPending = false;
      send();
    }
  }
}

function positionDrag(e) {
  const {widget: w, start, x, y, scaleX, scaleY} = drag;
  const dx = Math.round((e.clientX - x) * scaleX);
  const dy = Math.round((e.clientY - y) * scaleY);
  const {x: oldX, y: oldY, width, height} = w;
  if (drag.resize) {
    resize(w, start.width + dx, start.height + dy);
  } else {
    move(w, start.x + dx, start.y + dy);
  }
  if (w.x === oldX && w.y === oldY && w.width === width && w.height === height) return;
  if (w === selected) outline();
  drag.changed = true;
  previewDraft();
  queueDrag(drag);
}

stage.onpointermove = e => {
  if (drag?.id !== e.pointerId) return;
  drag.latest = e;
  if (drag.frame != null) return;
  drag.frame = requestAnimationFrame(() => {
    drag.frame = null;
    positionDrag(drag.latest);
  });
};

function finishDrag(e) {
  if (drag?.id !== e.pointerId) return;
  cancelAnimationFrame(drag.frame);
  const last = e.type === "pointerup" ? e : drag.latest;
  if (last) positionDrag(last);
  const changed = drag.changed;
  clearTimeout(drag.timer);
  drag = null;
  if (changed) change();
  if (changed || dirty) flushChanges();
}
stage.onpointerup = stage.onpointercancel = stage.onlostpointercapture = finishDrag;

function slider(parent, name, value, limits, unit, update, step = 1) {
  const format = n => step === 1 ? n + " " + unit : n.toFixed(2);
  const row = element("div", {className: "range"});
  const input = element("input", {type: "range", min: limits[0], max: limits[1], step, value});
  input.setAttribute("aria-label", name);
  const output = element("output", {textContent: format(value)});
  input.oninput = () => {
    output.textContent = format(input.valueAsNumber);
    update(input.valueAsNumber);
  };
  row.append(input, output);
  parent.append(row);
}

// CSS handles named colors. The text field preserves the original Pillow value.
function hexColor(value) {
  if (/^#[0-9a-f]{8}$/i.test(value)) return value;
  if (/^#[0-9a-f]{6}$/i.test(value)) return value + "ff";
  const ctx = document.createElement("canvas").getContext("2d");
  ctx.fillStyle = value;
  ctx.fillRect(0, 0, 1, 1);
  return "#" + [...ctx.getImageData(0, 0, 1, 1).data].map(c => c.toString(16).padStart(2, "0")).join("");
}

function colorField(parent, field, value, fallback, update) {
  const row = element("div", {className: "color"});
  let hex = value === field.default && fallback ? fallback : hexColor(value);
  const picker = element("input", {type: "color", value: hex.slice(0, 7)});
  picker.setAttribute("aria-label", field.label + " picker");
  const text = element("input", {type: "text", value});
  text.setAttribute("aria-label", field.label);
  const reset = element("button", {textContent: field.default === "auto" ? "Auto" : "Reset"});
  const commit = color => {
    hex = color;
    text.value = field.alpha ? hex : hex.slice(0, 7);
    update(text.value);
  };
  picker.oninput = () => commit(picker.value + hex.slice(7));
  text.onchange = () => { update(text.value.trim()); properties(); };
  reset.onclick = () => { update(field.default); properties(); };
  row.append(picker, text, reset);
  parent.append(row);
  if (field.alpha) {
    slider(parent, field.label + " opacity", Math.round(parseInt(hex.slice(7), 16) * 100 / 255),
      [0, 100], "%", n => commit(hex.slice(0, 7) + Math.round(n * 255 / 100).toString(16).padStart(2, "0")));
  }
}

function fontField(parent, value, update) {
  const row = element("div", {className: "file"});
  const input = element("input", {type: "file", accept: ".ttf,.otf,.ttc"});
  input.setAttribute("aria-label", "Upload font");
  const clear = element("button", {textContent: "Clear", disabled: !value});
  clear.onclick = () => { update(""); properties(); };
  input.onchange = async () => {
    const file = input.files[0];
    if (!file) return;
    if (file.size > schema.max_asset) return notice("Choose a file up to 32 MiB.");
    uploads++;
    $("save").disabled = true;
    input.disabled = true;
    try {
      const response = await request("/assets/font", {method: "POST", body: file});
      const {path} = await response.json();
      if (input.isConnected) {
        update(path);
        properties();
      } else notice("Selection changed. Choose the file again to apply it.");
    } catch (e) { notice(e.message); }
    finally { input.disabled = false; uploads--; $("save").disabled = conflict || uploads > 0; }
  };
  row.append(input, clear);
  parent.append(row);
  if (value) parent.append(element("small", {textContent: "Linked · " + value.slice(-12), title: value}));
}

function languageChoices(group, languages, selectedCodes, update) {
  const choices = element("div", {className: "languages"});
  choices.setAttribute("role", "group");
  choices.setAttribute("aria-label", "Languages");
  const inputs = [];
  function keepOne() {
    const active = inputs.filter(input => input.checked);
    for (const input of inputs) input.disabled = input.checked && active.length === 1;
    return active.map(input => input.value);
  }
  for (const [code, name] of Object.entries(languages)) {
    const label = element("label");
    const input = element("input", {type: "checkbox", value: code, checked: selectedCodes.includes(code)});
    inputs.push(input);
    input.onchange = () => update(keepOne());
    label.append(input, name);
    choices.append(label);
  }
  keepOne();
  group.append(choices);
}

function properties() {
  const w = selected, m = definition(w);
  $("title").textContent = m.label;
  $("geometry").replaceChildren();
  for (const [key, title] of Object.entries(geometry)) {
    const item = element("label", {textContent: title});
    const input = element("input", {type: "number", id: key, value: w[key], min: 0, max: size});
    input.onchange = () => {
      if (Number.isInteger(input.valueAsNumber)) {
        w[key] = input.valueAsNumber;
        if (key === "x" || key === "y") move(w, w.x, w.y);
        else resize(w, w.width, w.height);
        change();
      }
      outline();
    };
    item.append(input);
    $("geometry").append(item);
  }
  const fields = $("fields");
  fields.replaceChildren();
  if ("opacity" in w) {
    const group = element("div", {className: "field"});
    group.append(element("label", {textContent: "Layer opacity"}));
    slider(group, "Layer opacity", w.opacity ?? 100, [0, 100], "%", value => {
      w.opacity = value;
      change();
    });
    fields.append(group);
  }
  const style = w.settings.style ?? m.fields.style?.default;
  const conditional = Object.values(m.styles).flat();
  let preset = w.settings.font_preset ?? m.fields.font_preset?.default;
  if (preset === "Built-in / custom") preset = w.settings.font ? "Custom file" : "Built-in";
  const entries = Object.entries(m.fields);
  if (w.module === "ticker" && style === "Custom text") {
    entries.splice(1, 0, ["content", {label: "Message"}]);
  }
  for (const [key, field] of entries) {
    if (w.module === "gallery") {
      const playback = w.settings.playback ?? m.fields.playback.default;
      if (key === "collections") galleryFields(fields, w, m);
      if (["collections", "photos", "image"].includes(key)
          || (key === "weighting" && playback !== "Random")
          || (key === "interval" && playback === "Single Image")) continue;
    }
    if (conditional.includes(key) && !m.styles[style]?.includes(key)) continue;
    if (key === "font" && preset !== "Custom file") continue;
    const owner = key === "content" ? w : w.settings;
    const value = key === "font_preset" ? preset : owner[key] ?? field.default;
    const update = next => {
      owner[key] = next;
      change();
      if (key === "style" || key === "font_preset" || key === "playback") properties();
    };
    const group = element("div", {className: "field"});
    const title = element("label", {textContent: field.label});
    group.append(title);
    fields.append(group);
    if (w.module === "ticker" && key === "languages") {
      languageChoices(group, m.languages, value, update);
    } else if (field.is_color) {
      colorField(group, field, value, m.palettes[style]?.[key], update);
    } else if (key === "font") {
      fontField(group, value, update);
    } else if (field.choices?.length) {
      const select = element("select");
      options(select, field.choices.filter(x => x !== "Built-in / custom"), value);
      select.onchange = () => update(select.value);
      title.append(select);
      if (key === "antialias" && m.fields.font_preset) {
        group.append(element("small", {textContent: "Above 128 × 128, Smooth replaces pixel fonts. Choose Pixel to keep them."}));
      }
    } else if (field.bounds?.length) {
      slider(group, field.label, value, field.bounds, field.unit, update);
    } else if (typeof value === "boolean") {
      const check = element("input", {type: "checkbox", checked: value});
      check.onchange = () => update(check.checked);
      title.className = "toggle";
      title.prepend(check);
    } else {
      const input = element("input", {type: "text", value});
      input.oninput = () => update(input.value);
      title.append(input);
    }
  }
  touchFields(fields, w);
}

$("hardware").onclick = async () => {
  const button = $("hardware");
  button.disabled = true;
  try {
    const state = await (await request("/hardware")).json();
    $("options").replaceChildren();
    for (const field of schema.hardware) {
      const key = field.key;
      const label = element("label", {textContent: field.label, title: field.hint});
      const inherited = state.cli[key] ?? state.defaults[key] ?? "Driver default";
      const input = element(field.boolean ? "select" : "input", {name: key});
      if (field.boolean) {
        input.append(new Option(String(inherited), ""), new Option("On", "true"), new Option("Off", "false"));
      } else {
        input.placeholder = inherited;
        if (field.bounds) {
          input.type = "number";
          [input.min, input.max] = field.bounds;
        }
      }
      input.value = state.overrides[key] ?? "";
      label.append(input);
      $("options").append(label);
    }
    $("hardwareError").textContent = "";
    if ($("displayDialog").open && !button.hidden) $("settings").showModal();
  } catch (e) { $("displayMessage").textContent = e.message; }
  finally { button.disabled = false; }
};
$("reset").onclick = () => $("profile").reset();
$("close").onclick = () => $("settings").close();
$("profile").onsubmit = async e => {
  e.preventDefault();
  const values = new FormData(e.target);
  const profile = {};
  for (const {key, bounds, boolean} of schema.hardware) {
    const value = values.get(key);
    if (value !== "") profile[key] = boolean ? value === "true" : bounds ? Number(value) : value;
  }
  $("apply").disabled = true;
  $("hardwareError").textContent = "Applying…";
  try {
    await request("/hardware", {method: "PUT", headers: {"Content-Type": "application/json"},
      body: JSON.stringify(profile)});
    $("settings").close();
  } catch (e) { $("hardwareError").textContent = e.message; }
  finally { $("apply").disabled = false; }
};

function systemReadings(stats = {}, panel = $("receiverSystem")) {
  const reading = (value, decimals, unit) => Number.isFinite(value) ? value.toFixed(decimals) + unit : "—";
  const flags = stats.throttle_flags;
  const statuses = [
    [0x1, "Undervoltage"], [0xe, "Limited"],
    [0x10000, "Low V before"], [0xe0000, "Limited before"],
  ];
  const power = flags == null ? "—" :
    (statuses.find(([mask]) => flags & mask)?.[1] ?? "OK");
  const values = [
    ["Temperature", reading(stats.temperature_c, 1, " °C")],
    ["Core voltage", reading(stats.core_voltage_v, 3, " V")],
    ["CPU usage", reading(stats.cpu_percent, 0, "%")],
    ["RAM usage", reading(stats.ram_percent, 0, "%")],
    ["Root disk free", reading(stats.disk_free_gb, 2, " GB")],
    ["Power / throttle", power],
  ];
  panel.replaceChildren(...values.map(([label, value]) => {
    const row = element("div", {textContent: label});
    row.append(element("strong", {textContent: value}));
    return row;
  }));
}

function readings(state) {
  showConnections(state.connections, state);
  const automation = state.automations;
  const running = automation.active.map(r => (r.test ? "Test · " : "") + r.name + (r.remaining ? " (" + Math.ceil(r.remaining) + "s)" : ""));
  $("running").textContent = automation.error || (running.length ? "Active · " + running.join(", ") : "");
  const owners = Object.entries(automation.sources).map(([field, name]) =>
    field + " ← " + (field === "Set" && state.manual_seconds > 0 ? "Manual" : name));
  if (automation.queued?.length) owners.unshift("Queued · " + automation.queued.join(", "));
  $("rulesLive").textContent = [$("running").textContent || "No rules active", ...owners].join("\n");
  const seconds = Math.ceil(state.manual_seconds || 0);
  $("manual").textContent = seconds && state.scene !== automation.automatic_set ? `Back to ${automation.automatic_set} in ${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}` : "";
  const slide = state.gallery;
  $("galleryCaption").hidden = !slide;
  if (slide) {
    $("galleryTitle").textContent = slide.title;
    $("galleryKind").textContent = slide.style ? "Style" : slide.theme ? "Theme" : "Collection";
    $("galleryCategory").textContent = slide.style ?? slide.theme ?? "My Photos";
  }
  displayLocation = state.display_location;
  const panel = editorDevices[editorId];
  const mirror = editorId !== state.display;
  const live = panel.status;
  const lux = mirror ? live?.lux : state.lux;
  const b = mirror ? {current: live?.brightness, target: live?.target, source: live?.brightness_source ?? "offline"}
    : state.brightness;
  $("lux").textContent = lux == null ? "—" : lux + " lx";
  $("brightness").textContent = b.current == null ? "—" : b.current + "%";
  $("target").textContent = b.target == null ? "—" : b.target + "%";
  $("readingDisplay").textContent = displayTitle(editorId);
  $("source").textContent = b.source;
  systemReadings(mirror ? live?.system : state.system);
  $("power").setAttribute("aria-pressed", panel.power);
  const event = !mirror && state.events.at(-1);
  $("event").textContent = event ? event.source + " · " + event.message : "";
}

function loadScenes(snapshot, tag, scene) {
  etag = tag;
  baseSet = snapshot.active_set;
  sets = new Map(Object.entries(snapshot.sets));
  sets.set(baseSet, {windows: snapshot.windows, output: snapshot.output});
  showSet(sets.has(scene) ? scene : baseSet);
  saved = false;
}

async function poll() {
  const before = etag;
  try {
    const state = await (await request("/inputs?editor")).json();
    if (!showDisplay(state)) return;
    updatePreview();
    readings(state);
    if (canSwitchDisplay() && before === etag) {
      if (state.etag !== etag) {
        const response = await request("/layout");
        const snapshot = await response.json();
        if (canSwitchDisplay() && before === etag)
          loadScenes(snapshot, response.headers.get("ETag"), state.scene);
      } else {
        if (state.scene !== active) {
          showSet(state.scene);
          saved = false;
        }
        status(saved ? "Saved" : "In sync");
      }
    }
  } catch (e) {
    $("galleryCaption").hidden = true;
    for (const id of ["lux", "brightness", "target", "source"]) $(id).textContent = "—";
    systemReadings();
    if (!conflict) status("Receiver offline", true);
  }
  setTimeout(poll, document.hidden ? 4000 : 800);
}

for (const button of document.querySelectorAll("[data-action]")) {
  button.onclick = async () => {
    button.disabled = true;
    try {
      await request("/inputs/" + button.dataset.action, {method: "POST",
        headers: {"X-Display": encodeURIComponent(editorId)}});
    } catch (e) { notice(e.message); }
    finally { button.disabled = false; }
  };
}

async function start() {
  const [meta, layout, inputs] = await Promise.all(["/modules", "/layout", "/inputs?editor"].map(path => request(path)));
  schema = await meta.json();
  size = schema.size;
  $("resolution").title = "Layout grid: " + size + " × " + size;
  const state = await inputs.json();
  if (!showDisplay(state)) return;
  $("alarms").disabled = editorId !== receiverId;
  if (editorId === receiverId) {
    try { alarmChoices = (await (await request("/alarms")).json()).alarms; }
    catch (e) { notice(e.message); }
  }
  loadScenes(await layout.json(), layout.headers.get("ETag"), state.scene);
  readings(state);
  $("automations").disabled = $("displays").disabled = false;
  $("save").disabled = false;
  document.querySelector("main").hidden = false;
  const toggle = $("previewEnabled");
  try { toggle.checked = localStorage.getItem("previewEnabled") !== "false"; } catch {}
  toggle.onchange = () => {
    try { localStorage.setItem("previewEnabled", toggle.checked); } catch {}
    updatePreview();
  };
  updatePreview();
  poll();
}
document.addEventListener("DOMContentLoaded", () => {
  start().catch(e => { status("Cannot open editor", true); notice(e.message); });
});
