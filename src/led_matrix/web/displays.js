"use strict";

(() => {
  const dialog = $("displayDialog"), list = $("displayList"), revert = $("displayRevert");
  const fields = $("deviceFields"), message = $("displayMessage"), preview = $("displayPreview");
  const light = ["mode", "brightness", "minimum", "location", "lux_smoothing", "full_lux"];
  let devices, draft, original, curve, timer, selectedId, pending, writing, failed;
  let generation = 0, opened = 0;
  const title = id => id === "@matrix" ? "LED matrix" : id;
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
      const {settings, follow, power, revision} = draft;
      const update = {id: selectedId, settings: clone(settings), follow, power, revision};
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
    } else if (def.bounds?.length) slider(group, def.label, value, def.bounds, def.unit, apply);
    else {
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
  }

  function live() {
    const record = devices[selectedId], status = record?.status;
    const info = $("displayStatus");
    info.replaceChildren(element("strong", {textContent: status ? "Online · " + status.source : "Offline"}));
    if (record?.size) info.append(element("div", {textContent: record.size.join(" × ") + " px"}));
    preview.hidden = !status;
    $("displayNote").textContent = "";
    curve?.read(status?.lux);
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
    $("displayNote").textContent = status.modern ? "Live preview" :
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
      const selected = initial ? result.local : list.value;
      const names = Object.keys(devices);
      if (initial || list.length !== names.length) {
        list.replaceChildren(...names.map(id => new Option(title(id), id)));
        list.value = selected;
      }
      if (initial || (!writing && !failed && devices[selectedId].revision !== draft.revision))
        selectDevice();
      else live();
    } catch (e) { message.textContent = e.message; }
    finally { if (dialog.open && dialogId === opened) timer = setTimeout(refresh, 800); }
  }

  revert.onclick = () => {
    draft.settings = clone(original.settings);
    draft.follow = original.follow;
    draft.power = original.power;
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
  dialog.oncancel = e => { e.preventDefault(); leave(() => dialog.close()); };
  dialog.onclose = () => { clearTimeout(timer); preview.removeAttribute("src"); };
  $("displayClose").onclick = () => { leave(() => dialog.close()); };
})();
