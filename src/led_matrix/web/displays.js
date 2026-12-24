"use strict";

const displayTitle = id => id === "@matrix" ? "LED matrix" : id;
let editorId, editorDevices, receiverId, sourcePending = false;
let followSource = previewParams.has("display");
const sceneOwner = id => editorDevices[id].source === "Room" ? id : "@matrix";

function canSwitchDisplay() {
  return !sourcePending && !dirty && !writing && !drag && !uploads && !error && !conflict &&
    !document.querySelector("dialog[open]");
}

function openDisplay(id, replace = false) {
  const owner = sceneOwner(id);
  const url = new URL("/editor", location.href);
  if (owner !== receiverId) {
    const port = editorDevices[owner]?.http_port;
    if (!port) {
      notice("The selected display’s editor is unavailable.");
      return;
    }
    url.port = port;
  }
  url.searchParams.set("display", id);
  if (replace) location.replace(url);
  else location.assign(url);
}

$("editorDisplay").onchange = e => {
  const id = e.target.value;
  e.target.value = editorId;
  if (canSwitchDisplay()) openDisplay(id);
  else notice("Finish syncing your edits before switching displays.");
};

$("switchSource").onclick = async () => {
  if (!canSwitchDisplay()) return notice("Finish syncing your edits before switching sources.");
  const source = editorDevices[editorId].source === "Room" ? "Mirror" : "Room";
  sourcePending = true;
  document.querySelector("main").inert = true;
  try {
    // Power and calibration can change the revision between editor polls.
    const {devices} = await (await request("/displays")).json();
    const {revision} = devices[editorId];
    await request("/displays", {method: "PUT", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({id: editorId, revision, source})});
    editorDevices[editorId].source = source;
    openDisplay(editorId);
  } catch (e) { notice(e.message); }
  finally {
    sourcePending = false;
    document.querySelector("main").inert = false;
  }
};

function showDisplay(state) {
  const initial = !editorId;
  receiverId = state.display;
  editorDevices = state.devices;
  editorId ??= previewParams.get("display") || receiverId;
  const record = editorDevices[editorId];
  if (!Object.hasOwn(editorDevices, editorId)) throw new Error("Unknown display. Open /editor to choose another display.");
  const list = $("editorDisplay"), ids = Object.keys(editorDevices);
  if (initial || list.length !== ids.length) {
    list.replaceChildren(...ids.map(id => new Option(displayTitle(id), id)));
    list.value = editorId;
    document.title = displayTitle(editorId) + " · Matrix editor";
  }
  const matrix = editorId === "@matrix", mirror = !matrix && receiverId === "@matrix";
  // A direct Room bookmark can still edit Room scenes while the panel mirrors the matrix.
  followSource ||= record.source === "Room";
  if (followSource && canSwitchDisplay() && sceneOwner(editorId) !== receiverId) {
    openDisplay(editorId, true);
    return false;
  }
  const inactive = !mirror && record.source === "Mirror";
  const others = ids.filter(id => id !== editorId && editorDevices[id].status?.scene === state.scene);
  const scope = mirror ? "Mirror · Scene changes also affect the LED matrix." :
    inactive ? "Room · Currently showing the matrix scene." : "Independent selection";
  const shared = others.length ? " · Also on " + others.map(displayTitle).join(", ") : "";
  $("sceneSource").hidden = false;
  $("sceneScope").textContent = scope + " · Startup: " + state.start_scene + shared +
    (!matrix && !record.status ? " · Offline" : "");
  $("save").title = "Save the shared library and set the startup scene for " + displayTitle(receiverId) + " (Ctrl/⌘ + S)";
  $("switchSource").hidden = !record.source;
  $("switchSource").textContent = record.source === "Room" ? "Switch to Mirror" : "Switch to Room";
  return true;
}

(() => {
  const dialog = $("displayDialog"), list = $("displayList"), revert = $("displayRevert");
  const fields = $("deviceFields"), message = $("displayMessage"), preview = $("displayPreview");
  const light = ["mode", "brightness", "minimum", "location", "lux_smoothing", "full_lux"];
  let devices, draft, original, curve, timer, selectedId, pending, writing, failed;
  let generation = 0, opened = 0;
  const definitions = () => schema.display;
  // Keep the controls responsive and coalesce slider events while a write is in flight.
  function changed() {
    failed = false;
    revert.disabled = false;
    message.textContent = "Applying…";
    pending = true;
    writing ??= apply();
  }

  async function apply() {
    while (pending) {
      await new Promise(resolve => setTimeout(resolve, 100));
      pending = false;
      const {settings, follow, power, source, revision} = draft;
      const update = {id: selectedId, settings: clone(settings), follow, power, source, revision};
      try {
        const response = await request("/displays", {method: "PUT", headers: {"Content-Type": "application/json"},
          body: JSON.stringify(update)});
        draft.revision = JSON.parse(response.headers.get("ETag"));
        Object.assign(devices[selectedId], update, {revision: draft.revision});
        generation++;
        failed = false;
        if (!pending) message.textContent = "Saved automatically";
        live();
      } catch (e) {
        failed = true;
        message.textContent = e.message;
      }
    }
    writing = null;
  }

  function field(parent, settings, key, update) {
    const def = definitions()[key], value = settings[key] ?? def.default;
    const group = element("div", {className: "field"});
    group.dataset.setting = key;
    const label = element("label", {textContent: def.label});
    const apply = next => { settings[key] = next; update(); };
    group.append(label);
    if (def.choices.length) {
      const select = element("select");
      options(select, def.choices, value);
      select.onchange = () => apply(select.value);
      label.append(select);
    } else if (def.bounds?.length) {
      slider(group, def.label, value, def.bounds, def.unit, apply, key === "gamma" ? .01 : 1);
    } else {
      const input = element("input", {value});
      input.onchange = () => apply(input.value);
      label.append(input);
    }
    parent.append(group);
  }

  $("sceneOutput").onclick = () => {
    const set = sets.get(active), panel = $("sceneFields");
    $("outputTitle").textContent = "Scene output · " + active;
    panel.replaceChildren(element("small", {textContent: "Brightness, contrast and saturation multiply each display’s own settings."}));
    set.output ??= {};
    for (const key of ["factor", "contrast", "saturation", "render_resolution", "downscale_filter", "preview_resolution"])
      field(panel, set.output, key, change);
    $("outputDialog").showModal();
  };
  $("outputClose").onclick = () => $("outputDialog").close();

  const reference = $("colorReference");
  $("showReference").onclick = () => {
    reference.replaceChildren(...schema.calibration_colors.map(color => {
      const patch = element("div");
      patch.style.backgroundColor = "#" + color;
      return patch;
    }));
    reference.hidden = false;
    reference.focus();
    // Keep the viewport-sized chart if the browser blocks full screen.
    reference.requestFullscreen?.().catch(() => {});
  };
  function hideReference() {
    reference.hidden = true;
    $("showReference").focus();
  }
  reference.onfullscreenchange = () => {
    if (!document.fullscreenElement) hideReference();
  };
  reference.onclick = () => {
    if (document.fullscreenElement === reference) document.exitFullscreen();
    else hideReference();
  };

  function build() {
    const settings = draft.settings;
    fields.replaceChildren();
    curve = null;
    const heading = textContent => fields.append(element("h2", {textContent}));
    const power = element("input", {type: "checkbox", checked: draft.power});
    power.onchange = () => { draft.power = power.checked; changed(); };
    const label = element("label", {className: "toggle"});
    label.append(power, "Display on");
    fields.append(label);
    if (draft.source) {
      const field = element("div", {className: "field"});
      const label = element("label", {textContent: "Content source"});
      const select = element("select", {id: "displaySource"});
      options(select, ["Mirror", "Room"], draft.source);
      select.onchange = () => { draft.source = select.value; changed(); };
      label.append(select);
      field.append(label, element("small", {textContent: "Mirror shows the matrix scene. Room uses its own scenes and alarms."}));
      fields.append(field);
    }
    heading("Brightness");
    if (list.value !== "@matrix") {
      const follow = element("input", {type: "checkbox", checked: draft.follow});
      follow.onchange = () => { draft.follow = follow.checked; changed(); };
      const label = element("label", {className: "toggle"});
      label.append(follow, "Follow matrix brightness in Mirror only");
      fields.append(label);
    }
    field(fields, settings, "mode", () => { changed(); build(); });
    const mode = settings.mode ?? "manual";
    if (mode === "lux") curve = luxCurve(fields, settings, definitions(), devices[list.value].status?.lux, changed);
    for (const key of light.slice(1, mode === "manual" ? 2 : mode === "solar" ? 4 : undefined))
      field(curve?.options ?? fields, settings, key, () => { changed(); curve?.refresh(); });
    heading("Panel");
    for (const key of ["rotation", "pattern", "contrast", "saturation"]) field(fields, settings, key, changed);
    heading("Color calibration");
    const channels = ["red", "green", "blue", "gamma"];
    for (const key of channels) field(fields, settings, key, changed);
    fields.append(element("small", {textContent: "Gamma above 1.00 brightens midtones. The preview ignores RGB and gamma."}),
      element("button", {textContent: "Reset RGB and gamma", onclick: () => {
        for (const key of channels) delete settings[key];
        build();
        changed();
      }}));
  }

  function live() {
    const record = devices[selectedId], status = record?.status;
    const info = $("displayStatus");
    info.replaceChildren(element("strong", {textContent: status ? "Online · " + status.source : "Offline"}));
    if (record?.size) info.append(element("div", {textContent: record.size.join(" × ") + " px"}));
    preview.hidden = !status;
    $("displayNote").textContent = draft.source ? "Selected · " + draft.source : "";
    curve?.read(status?.lux);
    systemReadings(status?.system, $("displaySystem"));
    if (!status) return;
    info.append(element("div", {textContent: status.scene}),
      element("div", {textContent: status.brightness + "%" + (status.lux == null ? "" : " · " + status.lux + " lx")}));
    if (status.brightness_source) {
      const target = status.target == null ? "" : " · Target " + status.target + "%";
      info.append(element("div", {textContent: status.brightness_source + target}));
    }
    const url = new URL("/display.png", location.href);
    url.port = status.port;
    url.searchParams.set("id", selectedId);
    url.searchParams.set("revision", draft.revision);
    if (preview.complete || preview.src !== url.href) preview.src = url.href;
    $("displayNote").textContent = draft.source && draft.source !== status.source ?
      "Waiting for " + draft.source + "…" : draft.settings.pattern === "color calibration" ?
      "Reference · Original colors" : status.modern ? "Preview · No RGB or gamma correction" :
      "Older client. Update for rotation, local light sensing and offline profiles.";
  }

  function selectDevice() {
    selectedId = list.value;
    draft = clone(devices[selectedId]);
    $("hardware").hidden = selectedId !== "@matrix" || !schema.hardware.length;
    original = clone(draft);
    failed = false;
    revert.disabled = true;
    message.textContent = "Changes are saved automatically";
    build();
    live();
  }

  async function refresh(initial = false) {
    const start = generation, dialogId = opened;
    try {
      const result = await (await request("/displays")).json();
      if (!dialog.open || dialogId !== opened || start !== generation) return;
      devices = result.devices;
      initial ||= !list.length;
      const selected = initial ? editorId : list.value;
      const names = Object.keys(devices);
      if (initial || list.length !== names.length) {
        list.replaceChildren(...names.map(id => new Option(displayTitle(id), id)));
        list.value = selected;
      }
      if (initial || (!writing && !failed && (devices[selectedId].revision !== draft.revision ||
          devices[selectedId].source !== draft.source)))
        selectDevice();
      else live();
    } catch (e) {
      message.textContent = e.message;
      systemReadings(undefined, $("displaySystem"));
    } finally { if (dialog.open && dialogId === opened) timer = setTimeout(refresh, 800); }
  }

  revert.onclick = () => {
    draft.settings = clone(original.settings);
    draft.follow = original.follow;
    draft.power = original.power;
    draft.source = original.source;
    build();
    changed();
    revert.disabled = true;
  };

  async function leave(next) {
    if (writing) {
      fields.inert = list.disabled = revert.disabled = true;
      await writing;
      fields.inert = list.disabled = false;
    }
    if (!failed || confirm("Discard the change that could not be saved?")) next();
    else revert.disabled = false;
  }
  list.onchange = () => {
    const next = list.value;
    list.value = selectedId;
    leave(() => { list.value = next; selectDevice(); });
  };
  $("displays").onclick = () => {
    fields.replaceChildren();
    $("displayStatus").replaceChildren();
    $("displaySystem").replaceChildren();
    $("displayNote").textContent = "";
    preview.hidden = true;
    list.replaceChildren();
    $("hardware").hidden = true;
    revert.disabled = true;
    message.textContent = "Loading…";
    opened++;
    dialog.showModal();
    refresh(true);
  };
  dialog.oncancel = e => {
    e.preventDefault();
    if (!reference.hidden) reference.click();
    else leave(() => dialog.close());
  };
  dialog.onclose = () => { clearTimeout(timer); preview.removeAttribute("src"); };
  $("displayClose").onclick = () => { leave(() => dialog.close()); };
})();
