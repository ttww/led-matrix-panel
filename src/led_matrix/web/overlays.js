"use strict";

function designOverlay(action, apply) {
  const dialog = $("overlayDialog"), stage = $("overlayCanvas"), box = $("overlayBox");
  const sample = $("overlaySample"), feedback = $("overlayFeedback"), preview = $("overlayImage");
  const coords = action.box?.slice() || [0, action.position === "top" ? 0 : 111, 128, 17];
  const style = {font_preset: "IBM Plex Mono", size: 14, color: "#ffffff", background: "#000000bc",
    motion: "Center", opacity: 100, ...action.appearance};
  let timer, url, revision = 0, drag;
  const clamp = (v, min, max) => Math.min(max, Math.max(min, v));
  const controls = ["X", "Y", "Width", "Height"].map((name, i) => {
    const label = element("label", {textContent: name});
    const input = element("input", {type: "number", min: i < 2 ? 0 : 1});
    label.append(input);
    input.oninput = () => {
      if (Number.isInteger(input.valueAsNumber)) {
        coords[i] = input.valueAsNumber;
        update(i);
      }
    };
    input.onblur = () => input.value = coords[i];
    return label;
  });
  $("overlayCoords").replaceChildren(...controls);
  const fonts = schema.modules.ticker.fields.font_preset.choices.filter(v => !["Custom file", "Built-in / custom"].includes(v));
  options($("overlayFont"), fonts, style.font_preset);
  $("overlaySize").value = style.size;
  $("overlayMotion").value = style.motion;
  $("overlayIcon").value = action.icon || "None";
  $("overlayAnimation").value = action.animation || "None";
  $("overlayTransition").value = action.transition || "None";
  $("overlayColor").value = style.color;
  $("overlayOpacity").value = style.opacity;
  $("overlayBackground").value = style.background.slice(0, 7);
  $("overlayAlpha").value = parseInt(style.background.slice(7), 16);
  $("sampleLabel").hidden = !action.overlay_source;
  sample.value = liveValues.get(action.overlay_source) ?? "42.5";

  function draft() {
    const next = {...action, box: [...coords], appearance: {
      font_preset: $("overlayFont").value, motion: $("overlayMotion").value,
      size: $("overlaySize").valueAsNumber, color: $("overlayColor").value,
      opacity: $("overlayOpacity").valueAsNumber,
      background: $("overlayBackground").value + Number($("overlayAlpha").value).toString(16).padStart(2, "0")
    }};
    next.icon = $("overlayIcon").value;
    next.animation = $("overlayAnimation").value;
    next.transition = $("overlayTransition").value;
    delete next.position;
    return next;
  }

  async function renderDraft(id, start) {
    try {
      let value = sample.value;
      if (/^-?\d+(\.\d+)?$/.test(value)) value = Number(value);
      const phase = start === undefined ? undefined : (performance.now() - start) / 1000;
      const response = await request("/automations/overlay.png", {method: "POST",
        body: JSON.stringify({action: draft(), sample: value, phase})});
      const image = await response.blob();
      if (id !== revision || !dialog.open) return;
      if (url) URL.revokeObjectURL(url);
      preview.src = url = URL.createObjectURL(image);
      feedback.textContent = "Save rules to publish your changes.";
      $("overlayApply").disabled = false;
      if (start !== undefined) timer = setTimeout(() => renderDraft(id, phase < 2 ? start : undefined), 60);
    } catch (e) {
      if (id === revision) feedback.textContent = e.message;
    }
  }

  function update(i) {
    for (let k = 0; k < 2; k++) {
      if (i === k) coords[k] = clamp(coords[k], 0, 128 - coords[k+2]);
      coords[k+2] = clamp(coords[k+2], 1, 128 - coords[k]);
    }
    const [left, top, width, height] = coords.map(n => n * 100 / 128 + "%");
    Object.assign(box.style, {left, top, width, height});
    controls.forEach((label, k) => {
      label.lastChild.value = coords[k];
      label.lastChild.max = 128 - coords[(k+2)%4];
    });
    const noIcon = $("overlayIcon").value === "None";
    $("overlayAnimation").querySelector('[value="Bounce"]').disabled = noIcon;
    if (noIcon && $("overlayAnimation").value === "Bounce") $("overlayAnimation").value = "None";
    $("textPercent").value = $("overlayOpacity").value + "%";
    $("bgPercent").value = Math.round($("overlayAlpha").value * 100 / 255) + "%";
    $("overlayApply").disabled = true;
    clearTimeout(timer);
    const id = ++revision;
    timer = setTimeout(() => renderDraft(id), 75);
  }

  for (const id of ["overlayTop", "overlayMiddle", "overlayBottom", "overlayFull"]) {
    $(id).onclick = () => {
      if (id === "overlayFull") { coords[0] = 0; coords[2] = 128; }
      else coords[1] = Math.floor((128 - coords[3]) * ["overlayTop", "overlayMiddle", "overlayBottom"].indexOf(id) / 2);
      update();
    };
  }
  $("overlayBody").oninput = e => { if (!$("overlayCoords").contains(e.target)) update(); };
  box.onpointerdown = e => {
    box.setPointerCapture(e.pointerId);
    drag = {x: e.clientX, y: e.clientY, start: [...coords], offset: e.target === box ? 0 : 2};
  };
  box.onpointermove = e => {
    if (!drag) return;
    const scale = 128 / stage.getBoundingClientRect().width, k = drag.offset;
    coords[k] = clamp(drag.start[k] + Math.round((e.clientX - drag.x) * scale), k ? 1 : 0, 128 - coords[2-k]);
    coords[k+1] = clamp(drag.start[k+1] + Math.round((e.clientY - drag.y) * scale), k ? 1 : 0, 128 - coords[3-k]);
    update();
  };
  box.onlostpointercapture = () => drag = null;
  box.onkeydown = e => {
    if (!e.key.startsWith("Arrow")) return;
    e.preventDefault();
    const i = (e.shiftKey ? 2 : 0) + Number(["ArrowUp", "ArrowDown"].includes(e.key));
    coords[i] += ["ArrowDown", "ArrowRight"].includes(e.key) ? 1 : -1;
    update(i);
  };
  $("overlaySize").onchange = e => { e.target.value = clamp(Math.round(Number(e.target.value)), 1, 64); update(); };
  $("overlayPlay").onclick = () => { clearTimeout(timer); renderDraft(++revision, performance.now()); };
  $("overlayApply").onclick = () => { apply(draft()); dialog.close(); };
  $("overlayCancel").onclick = () => dialog.close();
  dialog.onclose = () => {
    clearTimeout(timer);
    revision++;
    if (url) URL.revokeObjectURL(url);
    preview.removeAttribute("src");
  };
  dialog.showModal();
  update();
}
