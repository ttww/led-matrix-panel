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
  let pixels = action.pixels;
  $("overlayIcon").value = pixels ? "Custom PNG" : action.icon || "None";
  $("overlayDesign").value = action.design || "";
  $("overlayFit").checked = !!action.fit;
  $("overlayData").hidden = !action.overlay_source;
  $("overlayMeter").value = action.meter?.kind || "None";
  $("meterMin").value = action.meter?.min ?? 0;
  $("meterMax").value = action.meter?.max ?? 100;
  const samples = (action.sources || []).map((key,i) => {
    const label = element("label", {textContent: "Preview {value" + (i+2) + "}"});
    label.append(element("input", {value: liveValues.get(key) ?? "20"}));
    return label;
  });
  $("overlaySamples").replaceChildren(...samples);
  const formats = (action.formats || []).map(fmt => ({...fmt}));
  function showFormats() {
    $("formatNew").disabled = formats.length >= 16;
    $("overlayFormats").replaceChildren(...formats.map((fmt, index) => {
      const row = element("div", {className: "formatRow"});
      const op = element("select", {title: "Comparison"});
      options(op, ["=", ">=", "<="], fmt.op);
      op.oninput = () => fmt.op = op.value;
      const value = element("input", {value: fmt.value, placeholder: "Value", maxLength: 128});
      value.oninput = () => fmt.value = value.value;
      const text = element("input", {value: fmt.text || "", placeholder: "Replace text", maxLength: 128});
      text.oninput = () => fmt.text = text.value;
      const color = element("input", {type: "color", value: fmt.color || style.color, disabled: !fmt.color});
      const tint = element("input", {type: "checkbox", checked: !!fmt.color, title: "Override color"});
      tint.oninput = () => {
        color.disabled = !tint.checked;
        if (tint.checked) fmt.color = color.value;
        else delete fmt.color;
      };
      color.oninput = () => fmt.color = color.value;
      row.append(op, value, text, tint, color, element("button", {textContent: "×", title: "Remove format",
        onclick: () => { formats.splice(index, 1); showFormats(); update(); }}));
      return row;
    }));
  }
  $("formatNew").onclick = () => {
    formats.push({op: "=", value: sample.value, color: $("overlayColor").value});
    showFormats();
    update();
  };
  showFormats();
  $("iconFile").value = "";
  $("iconFile").onchange = async e => {
    const file = e.target.files[0];
    if (!file) return;
    try {
      if (file.type !== "image/png" || file.size > 4194304) throw Error("Choose a PNG up to 4 MiB.");
      const bitmap = await createImageBitmap(file);
      const canvas = element("canvas", {width: 16, height: 16});
      const ctx = canvas.getContext("2d");
      const ratio = bitmap.width / bitmap.height;
      const count = Number.isInteger(ratio) && ratio >= 2 && ratio <= 4 ? ratio : 1;
      const frameWidth = bitmap.width / count;
      const scale = 16 / Math.max(frameWidth, bitmap.height);
      const w = Math.max(1, Math.round(frameWidth * scale)), h = Math.max(1, Math.round(bitmap.height * scale));
      ctx.imageSmoothingEnabled = scale < 1;
      let frames = "";
      for (let i = 0; i < count; i++) {
        ctx.clearRect(0, 0, 16, 16);
        ctx.drawImage(bitmap, i * frameWidth, 0, frameWidth, bitmap.height,
          Math.floor((16-w)/2), Math.floor((16-h)/2), w, h);
        frames += Array.from(ctx.getImageData(0,0,16,16).data, n => n.toString(16).padStart(2, "0")).join("");
      }
      bitmap.close();
      if (!dialog.open || $("iconFile").files[0] !== file) return;
      pixels = frames;
      update();
    } catch (error) { feedback.textContent = error.message; }
  };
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
    if (next.icon === "Custom PNG") {
      if (!pixels) throw Error("Choose a PNG file.");
      next.pixels = pixels;
      next.icon = "None";
    } else delete next.pixels;
    if ($("overlayFit").checked) next.fit = true;
    else delete next.fit;
    const design = $("overlayDesign").value.trim();
    if (design) next.design = design;
    else delete next.design;
    if (formats.length) next.formats = formats;
    else delete next.formats;
    const kind = $("overlayMeter").value;
    if (kind !== "None") next.meter = {kind, min: $("meterMin").valueAsNumber, max: $("meterMax").valueAsNumber};
    else delete next.meter;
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
        body: JSON.stringify({action: draft(), sample: value, phase,
          samples: samples.map(label => {
            const v = label.lastChild.value;
            return /^-?\d+(\.\d+)?$/.test(v) ? Number(v) : v;
          })})});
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
    $("iconFileLabel").hidden = $("overlayIcon").value !== "Custom PNG";
    $("overlayRange").hidden = $("overlayMeter").value === "None";
    $("meterHint").hidden = $("overlayRange").hidden;
    $("overlayMotion").disabled = $("overlayFit").checked;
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
  $("overlayMeter").onchange = () => {
    const strip = {Bar: 4, Battery: 8, Trend: 10}[$("overlayMeter").value];
    if (!strip) return;
    const minHeight = Math.min(128, $("overlaySize").valueAsNumber + strip + 3);
    if (coords[3] < minHeight) {
      coords[3] = minHeight;
      coords[1] = Math.min(128 - minHeight, coords[1]);
      update();
    }
  };
  $("overlaySize").onchange = e => { e.target.value = clamp(Math.round(Number(e.target.value)), 1, 64); update(); };
  $("overlayPlay").onclick = () => { clearTimeout(timer); renderDraft(++revision, performance.now()); };
  $("overlayApply").onclick = () => { if (apply(draft()) !== false) dialog.close(); };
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
