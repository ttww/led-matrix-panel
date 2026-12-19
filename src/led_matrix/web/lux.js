"use strict";

// Keep the plotted target and the initial value for a new point in sync with auto_brightness.
function luxTarget(lux, points, minimum, maximum, full) {
  if (!points.length) {
    const floor = Math.min(minimum, maximum);
    return floor + (maximum - floor) * Math.min(1, Math.log1p(lux) / Math.log1p(full));
  }
  const i = points.findIndex(([x]) => x >= lux);
  if (i < 0) return points.at(-1)[1];
  if (!i) return points[0][1];
  const [a, start] = points[i - 1], [b, end] = points[i];
  return start + (end - start) * ((lux - a) / (b - a));
}

function luxCurve(parent, display, fields) {
  const maxLux = 1000000;
  const settings = display.settings;
  const panel = element("div", {className: "lux-curve"});
  const label = element("label", {htmlFor: "luxBrightness"});
  const level = element("output");
  const header = element("div", {className: "lux-header"});
  header.append(label, level);
  const slider = element("input", {id: "luxBrightness", type: "range", min: 0, max: 100});
  const hint = element("small");
  const undo = element("button", {textContent: "Undo", disabled: true, title: "Undo last curve edit"});
  const curve = element("details");
  const summary = element("summary");
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 320 164");
  svg.setAttribute("aria-label", "Target brightness by ambient light in lux");
  const caption = element("small", {className: "lux-caption"});
  const rows = element("div", {className: "lux-points"});
  const add = element("form", {className: "lux-point"});
  const luxInput = numberField("Light in lux", maxLux, "any");
  const percentInput = numberField("Brightness in percent", 100, 1);
  luxInput.placeholder = "Lux";
  percentInput.placeholder = "%";
  add.append(luxInput, percentInput, element("button", {textContent: "Set point"}));
  curve.append(summary, svg, caption, rows, add);
  panel.append(header, slider, hint, undo, curve);

  const options = element("details", {className: "lux-options"});
  const fallback = element("small", {textContent: "Minimum and maximum apply only if the light sensor is unavailable."});
  options.append(element("summary", {textContent: "Sensor settings"}), fallback);
  parent.append(panel, options);

  const value = key => settings[key] ?? fields[key].default;
  const target = lx => luxTarget(lx, points, value("minimum"), value("brightness"), value("full_lux"));
  let points = value("lux_curve"), live, gesture = null, previous = null, plot;
  let selectedIndex = null, limit;

  function numberField(name, max, step) {
    const input = element("input", {type: "number", min: 0, max, step, required: true});
    input.setAttribute("aria-label", name);
    return input;
  }

  function mark(tag, attrs, text = "") {
    const node = document.createElementNS(svg.namespaceURI, tag);
    for (const [key, val] of Object.entries(attrs)) node.setAttribute(key, val);
    node.textContent = text;
    svg.append(node);
    return node;
  }

  function draw(lux) {
    // Leave room to drag the rightmost point and keep the scale stable for small edits.
    const extent = Math.max(1, lux, points.at(-1)?.[0] ?? value("full_lux"));
    if (!points.length) limit = extent;
    else if (!limit || extent > limit * .95 || extent < limit * .5)
      limit = Math.min(maxLux, Math.ceil(extent * 1.15));
    const x = lx => 40 + 260 * (lx / limit), y = percent => 136 - 1.2 * percent;
    svg.replaceChildren();
    for (const p of [0, 25, 50, 75, 100]) {
      mark("line", {x1: 40, x2: 300, y1: y(p), y2: y(p)});
      mark("text", {x: 34, y: y(p) + 4, "text-anchor": "end"}, p + "%");
    }
    for (const lx of [0, limit / 2, limit]) {
      mark("text", {x: x(lx), y: 155, "text-anchor": lx === limit ? "end" : "middle"},
        +lx.toFixed(2) + (lx === limit ? " lx" : ""));
    }
    const line = mark("polyline", {});
    if (!points.length) {
      line.setAttribute("points", Array.from({length: 131}, (_, i) => {
        const lx = limit * (i / 130) ** 2;
        return x(lx) + "," + y(target(lx));
      }).join(" "));
    }
    let marker;
    if (lux != null) {
      mark("line", {class: "live", x1: x(lux), x2: x(lux), y1: 16, y2: 136});
      marker = mark("circle", {class: "live", cx: x(lux), cy: y(target(lux)), r: 7});
    }
    const dots = points.map(([lx, p], i) => mark("circle", {cx: x(lx), cy: y(p), r: 5, "data-index": i}));
    const ring = mark("circle", {class: "lux-ring", r: 7, visibility: "hidden"});

    // Keep the axes, hit targets and live reading fixed throughout a drag.
    function update(index) {
      if (!points.length) return;
      if (index != null) {
        dots[index].setAttribute("cx", x(points[index][0]));
        dots[index].setAttribute("cy", y(points[index][1]));
      }
      const path = points.map(([lx, p]) => x(lx) + "," + y(p));
      line.setAttribute("points", [x(0) + "," + y(points[0][1]), ...path, x(limit) + "," + y(points.at(-1)[1])].join(" "));
      if (marker) marker.setAttribute("cy", y(target(lux)));
    }

    let highlighted;
    function highlight(index, force = false) {
      if (highlighted === index && !force) return;
      highlighted = index;
      ring.setAttribute("visibility", index == null ? "hidden" : "visible");
      if (index == null) {
        caption.textContent = points.length ? "Drag ↔ for lux, ↕ for brightness." : "Enter a light level and brightness below.";
        return;
      }
      const [lx, p] = points[index];
      ring.setAttribute("cx", x(lx));
      ring.setAttribute("cy", y(p));
      caption.textContent = lx + " lx → " + p + "%";
    }

    // Use distance to distinguish points with overlapping hit areas.
    function nearest(e) {
      const pos = new DOMPoint(e.clientX, e.clientY).matrixTransform(svg.getScreenCTM().inverse());
      let distance = 11, index = null;
      points.forEach(([lx, p], i) => {
        const d = Math.hypot(x(lx) - pos.x, y(p) - pos.y);
        if (d < distance) {
          index = i;
          distance = d;
        }
      });
      return index;
    }

    update();
    highlight(selectedIndex);
    plot = {update, highlight, nearest};
  }

  function showLevel(lx) {
    if (gesture?.owner !== slider) slider.value = lx == null ? 0 : Math.round(target(lx));
    level.textContent = lx == null ? "—" : slider.value + "%";
  }

  function refresh() {
    const lx = gesture ? gesture.reading : live;
    label.textContent = lx == null ? "No light reading" : "Brightness at " + lx + " lx";
    slider.disabled = lx == null;
    showLevel(lx);
    const count = points.length;
    if (!display.visible) hint.textContent = "Enable the Display layer to apply your changes.";
    else if (lx == null) hint.textContent = "Check the sensor or enter values in the lux curve.";
    else if (!count) hint.textContent = "Adjust now, then repeat in different light.";
    else if (count === 1) hint.textContent = "Only " + points[0][0] + " lx is set. Adjust at a second light level for automatic dimming.";
    else hint.textContent = "Move the slider to set brightness for this light.";
    summary.textContent = "Lux curve · " + (count ? count + (count === 1 ? " point" : " points") : "Default");
    undo.disabled = !previous;
    options.classList.toggle("custom", !!points.length);
    fallback.hidden = !points.length;
    if (curve.open) draw(lx);
  }

  function select(index, reveal = false) {
    selectedIndex = index;
    if (!curve.open) return;
    plot.highlight(index);
    const row = index == null ? null : rows.children[index];
    const old = rows.querySelector("[aria-current]");
    if (old !== row) {
      old?.removeAttribute("aria-current");
      row?.setAttribute("aria-current", "true");
    }
    if (!row || !reveal) return;
    // Scroll only the point list so the graph stays under the pointer.
    if (row.offsetTop < rows.scrollTop) rows.scrollTop = row.offsetTop;
    else if (row.offsetTop + row.offsetHeight > rows.scrollTop + rows.clientHeight)
      rows.scrollTop = row.offsetTop + row.offsetHeight - rows.clientHeight;
  }

  function updateRow(index) {
    const row = rows.children[index];
    const [light, percent] = row.querySelectorAll("input");
    const [lx, p] = points[index];
    light.value = lx;
    percent.value = p;
    percent.setAttribute("aria-label", "Brightness at " + lx + " lx in percent");
    const remove = row.querySelector("button");
    remove.title = "Remove " + lx + " lx → " + p + "%";
    remove.setAttribute("aria-label", remove.title);
  }

  function populate() {
    rows.replaceChildren();
    points.forEach((_, index) => {
      const row = element("div", {className: "lux-point"});
      const light = numberField("Lux for point " + (index + 1), maxLux, "any");
      const percent = numberField("Brightness in percent", 100, 1);
      for (const [input, unit] of [[light, "lx"], [percent, "%"]]) {
        const cell = element("div");
        cell.append(input, unit);
        row.append(cell);
        input.onchange = () => {
          const lx = light.valueAsNumber;
          if (lx <= points[index - 1]?.[0] || lx >= points[index + 1]?.[0])
            light.setCustomValidity("Keep lux values in increasing order.");
          if (light.reportValidity() && percent.reportValidity()) editPoint(index, lx, percent.valueAsNumber);
          else updateRow(index);
          light.setCustomValidity("");
        };
        input.onkeydown = e => { if (e.key === "Enter") input.blur(); };
      }
      const remove = element("button", {textContent: "Remove"});
      remove.onclick = () => replaceCurve(points.filter((_, i) => i !== index), null);
      row.onpointerdown = () => select(index);
      row.addEventListener("focusin", () => select(index));
      row.append(remove);
      rows.append(row);
      updateRow(index);
    });
    select(selectedIndex, true);
  }

  function snapshot() {
    return {points, index: selectedIndex};
  }

  function commit(next, before = gesture?.before ?? snapshot()) {
    previous = before;
    points = settings.lux_curve = next;
    change();
    undo.disabled = !previous;
  }

  function replaceCurve(next, index, before) {
    commit(next, before);
    selectedIndex = index;
    refresh();
    if (curve.open) populate();
  }

  function editPoint(index, lx, p) {
    if (points[index][0] === lx && points[index][1] === p) return;
    const next = points.slice();
    next[index] = [lx, p];
    commit(next);
    if (curve.open) updateRow(index);
    if (!gesture) return refresh();
    showLevel(gesture.reading);
    if (curve.open) {
      plot.update(index);
      plot.highlight(selectedIndex, true);
    }
  }

  function setPoint(lx, p) {
    if (lx == null) return;
    const i = points.findIndex(([x]) => x === lx);
    if (i < 0) {
      const point = [lx, p];
      const next = [...points, point].sort(([a], [b]) => a - b);
      replaceCurve(next, next.indexOf(point));
    } else {
      if (i !== selectedIndex) select(i, true);
      editPoint(i, lx, p);
    }
  }

  // A gesture records one measurement and one undo step, even if the sensor changes.
  function begin(e, lux) {
    if (gesture) return;
    const controller = new AbortController();
    gesture = {owner: e.currentTarget, id: e.pointerId, lux, reading: live, before: snapshot(), controller};
    const listeners = {capture: true, signal: controller.signal};
    window.addEventListener("blur", finish, {signal: controller.signal});
    window.addEventListener("pointerup", finish, listeners);
    window.addEventListener("pointercancel", finish, listeners);
  }

  function moveDot(e) {
    const {index, startX, startY, scale, before, min, max} = gesture;
    const [lx, p] = before.points[index];
    let dx = e.clientX - startX, dy = startY - e.clientY;
    // Ignore small deviations on the secondary axis while allowing fine horizontal edits.
    if (Math.abs(dx) < 3 && Math.abs(dx) < Math.abs(dy)) dx = 0;
    if (Math.abs(dy) < 3 && Math.abs(dy) < Math.abs(dx)) dy = 0;
    const light = dx === 0 ? lx : +(lx + dx * limit / (260 * scale)).toFixed(2);
    editPoint(index, clamp(light, min, max), clamp(Math.round(p + dy / (1.2 * scale)), 0, 100));
  }

  function finish(e) {
    if (!gesture || (e.pointerId != null && e.pointerId !== gesture.id)) return;
    if (gesture.owner === svg && e.type === "pointerup") moveDot(e);
    const {id, before, controller} = gesture;
    gesture = null;
    controller.abort();
    if (id != null && svg.hasPointerCapture(id)) svg.releasePointerCapture(id);
    svg.classList.remove("dragging");
    refresh();
    if (before.points !== points) flushChanges();
  }

  // The native range thumb manages its own pointer capture, especially in WebKit.
  slider.onpointerdown = e => {
    if (e.isPrimary && e.button === 0) begin(e, live);
  };
  slider.onkeydown = e => {
    if (["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End", "PageUp", "PageDown"].includes(e.key))
      begin(e, live);
  };
  slider.oninput = () => setPoint(gesture?.lux ?? live, slider.valueAsNumber);
  slider.onkeyup = slider.onblur = e => {
    if (gesture?.owner === slider) finish(e);
  };
  svg.onpointerdown = e => {
    if (gesture || e.button !== 0 || !e.isPrimary) return;
    const index = plot.nearest(e);
    if (rows.contains(document.activeElement)) document.activeElement.blur();
    select(index, true);
    if (index == null) return;
    e.preventDefault();
    const lx = points[index][0];
    begin(e, lx);
    gesture.index = index;
    gesture.startX = e.clientX;
    gesture.startY = e.clientY;
    gesture.scale = svg.getScreenCTM().a;
    gesture.min = index ? Math.min(lx, +(points[index - 1][0] + .01).toFixed(2)) : 0;
    gesture.max = index + 1 < points.length ? Math.max(lx, +(points[index + 1][0] - .01).toFixed(2)) : limit;
    svg.setPointerCapture(e.pointerId);
    svg.classList.add("dragging");
  };
  svg.onpointermove = e => {
    if (!gesture) return plot.highlight(selectedIndex ?? plot.nearest(e));
    if (gesture.owner !== svg || gesture.id !== e.pointerId) return;
    if (!(e.buttons & 1)) return finish(e);
    moveDot(e);
  };
  svg.onpointerleave = () => { if (!gesture) plot.highlight(selectedIndex); };
  svg.onlostpointercapture = e => { if (gesture?.owner === svg) finish(e); };
  undo.onclick = () => replaceCurve(previous.points, previous.index, null);
  add.onsubmit = e => {
    e.preventDefault();
    setPoint(luxInput.valueAsNumber, percentInput.valueAsNumber);
    add.reset();
  };
  curve.ontoggle = () => {
    if (curve.open) {
      refresh();
      populate();
    }
  };
  function read(lux) {
    const next = lux != null && lux >= 0 && lux <= maxLux ? lux : null;
    if (next === live) return;
    live = next;
    if (!gesture) refresh();
  }
  read(ambientLux);
  return {read, refresh, options, get dragging() { return gesture != null; }};
}
