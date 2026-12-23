"use strict";

(() => {
  const dialog = $("rulesDialog"), json = $("ruleJSON"), cards = $("ruleCards");
  let rules, revision, original;
  const message = text => { $("ruleMessage").textContent = text; };
  const button = (textContent, onclick) => element("button", {textContent, onclick});
  const row = parent => {
    const group = element("div", {className: "ruleRow"});
    parent.append(group);
    return group;
  };

  function field(parent, title, value, change, choices, props = {}) {
    const label = element("label", {textContent: title});
    const control = element(choices ? "select" : props.rows ? "textarea" : "input", props);
    if (choices) options(control, choices, value);
    else if (props.type === "checkbox") {
      label.className = "check";
      control.checked = value;
    } else control.value = value ?? "";
    control.oninput = () => change(props.type === "checkbox" ? control.checked :
      props.type === "number" ? control.valueAsNumber : control.value);
    label.append(control);
    parent.append(label);
    return control;
  }

  function shortcuts(control) {
    const group = element("span", {className: "shortcuts"});
    const date = control.type !== "time";
    const time = control.type !== "text";
    async function fill(kind, offset) {
      try {
        const {clock} = await (await request("/inputs")).json();
        const [day, hour] = clock[offset].split("T");
        if (time && date) {
          control.value = kind === "day" ? day + "T" + (control.value.split("T")[1] || hour) : clock[offset];
        } else control.value = date ? day : hour;
        control.dispatchEvent(new Event("input"));
      } catch (e) { message(e.message); }
    }
    if (date) group.append(button("Heute", () => fill("day", 0)));
    if (time) group.append(button("Jetzt", () => fill("time", 0)),
      button("Jetzt + 1 Min", () => fill("time", 1)));
    control.parentElement.append(group);
  }
  shortcuts($("ruleTime"));

  function calendar(parent, spec, event) {
    const dates = row(parent);
    for (const key of ["from", "to"]) {
      shortcuts(field(dates, key === "from" ? "From · optional" : "Through · optional", spec[key],
        v => { if (v) spec[key] = v; else delete spec[key]; }, null, {placeholder: "MM-DD or YYYY-MM-DD"}));
    }
    for (const key of event ? ["at"] : ["start", "end"]) {
      shortcuts(field(dates, {at: "At", start: "Start", end: "End"}[key], spec[key],
        v => { if (v) spec[key] = v; else delete spec[key]; }, null, {type: "time", step: 1}));
    }
    const days = element("div", {className: "days"});
    parent.append(days);
    const week = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
    for (const day of week) {
      field(days, day[0].toUpperCase() + day.slice(1), (spec.weekdays ?? week).includes(day), () => {
        spec.weekdays = week.filter((_, i) => days.children[i].querySelector("input").checked);
      }, null, {type: "checkbox"});
    }
    parent.append(element("small", {textContent: "MM-DD repeats yearly. Leave dates blank for weekly schedules."}));
  }

  function liveField(input, prefix = "", onPick) {
    input.dataset.prefix = prefix;
    if (!prefix) input.setAttribute("list", "sourceKeys");
    const reading = element("small", {className: "sourceReading"});
    input.parentElement.append(reading);
    input.addEventListener("input", () => updateReading(reading));
    updateReading(reading);
    const tools = element("span", {className: "shortcuts"});
    function pick(adapter, key, value) {
      input.value = prefix ? key : adapter + key;
      input.dispatchEvent(new Event("input"));
      if (onPick && value != null) onPick(value);
    }
    if (prefix !== "ha.") tools.append(button("Browse MQTT", () => browseTopics((k, v) => pick("mqtt.", k, v))));
    if (prefix !== "mqtt.") tools.append(button("Browse HA", () => browseEntities((k, v) => pick("ha.", k, v))));
    input.parentElement.append(tools);
  }

  function trigger(parent, rule, refresh, condition = false) {
    const event = !!rule.when, spec = rule.when || rule.while;
    const group = row(parent);
    if (!condition) field(group, "Mode", event ? "Event" : "While active", v => {
      delete rule.when;
      delete rule.while;
      delete rule.duration;
      delete rule.queue;
      const isEvent = v === "Event";
      if (!isEvent) delete spec.message;
      if (!isEvent && spec.op === "changed") spec.op = "available";
      if (isEvent && spec.op === "available" && /^(mqtt|ha)\./.test(spec.state)) {
        spec.op = "changed";
      } else if (isEvent && spec.op === "available") {
        spec.op = "eq";
        spec.value = liveValues.get(spec.state) ?? "ON";
      }
      if (spec.sun) {
        const morning = ["day", "sunrise"].includes(spec.sun.phase);
        spec.sun.phase = isEvent ? (morning ? "sunrise" : "sunset") : (morning ? "day" : "night");
      }
      rule[isEvent ? "when" : "while"] = spec.state || spec.sun ? spec :
        {calendar: isEvent ? {at: "08:00"} : {start: "08:00", end: "09:00"}};
      if (isEvent) rule.duration = 60;
      else if (rule.if) {
        rule.while = {all: [rule.while, ...(rule.if.all || [rule.if])]};
        delete rule.if;
      }
      refresh();
    }, ["While active", "Event"]);
    const prefix = spec.state?.startsWith("mqtt.") ? "mqtt." : spec.state?.startsWith("ha.") ? "ha." : "";
    const source = prefix === "mqtt." ? "MQTT" : prefix === "ha." ? "Home Assistant" :
      spec.state !== undefined ? "State" : spec.sun ? "Sun" : "Calendar";
    field(group, "Source", source, v => {
      const location = windows().find(w => w.module === "display")?.settings?.location ||
        schema.modules.display.fields.location.default;
      const replacement = v === "Sun" ? {sun: {phase: event ? "sunset" : "night", location, offset: 0}} :
        v === "MQTT" ? {state: "mqtt.", value: "ON"} :
        v === "Home Assistant" ? {state: "ha.", value: "on"} :
        v === "State" ? {state: "lux", op: "lt", value: 20} :
        {calendar: event ? {at: "08:00"} : {start: "08:00", end: "09:00"}};
      if (condition) {
        for (const key of Object.keys(spec)) delete spec[key];
        Object.assign(spec, replacement);
      } else rule[event ? "when" : "while"] = replacement;
      refresh();
    }, ["Calendar", "Sun", "State", "MQTT", "Home Assistant"]);
    if (event) field(group, "Seconds", rule.duration, v => rule.duration = v, null,
      {type: "number", min: 1, max: 86400});
    if (spec.sun) {
      const sun = spec.sun, controls = row(parent);
      const phases = event ? {sunrise: "Sunrise", sunset: "Sunset"} : {day: "Daylight", night: "Night"};
      const select = field(controls, "Phase", sun.phase, v => sun.phase = v, Object.keys(phases));
      for (const option of select.options) option.text = phases[option.value];
      field(controls, "Offset (minutes)", sun.offset ?? 0, v => sun.offset = v, null,
        {type: "number", min: -720, max: 720});
      field(controls, "Latitude, longitude", sun.location, v => sun.location = v);
      parent.append(element("small", {textContent: "Negative minutes start earlier. Positive minutes start later." +
        (event ? "" : " The offset shifts both ends of the window.")}));
    } else if (spec.calendar) calendar(parent, spec.calendar, event);
    else {
      const state = row(parent);
      const key = field(state, prefix === "mqtt." ? "Topic" : prefix ? "Entity ID" : "Source key",
        spec.state.slice(prefix.length), v => spec.state = prefix + v);
      liveField(key, prefix, value => {
        liveValues.set(spec.state, value);
        if (spec.op === "changed") return refresh();
        if (!event && typeof value === "number") {
          spec.op = "available";
          delete spec.value;
        } else {
          spec.value = value;
          spec.op = "eq";
        }
        refresh();
      });
      if (event && spec.op !== "changed") {
        const mode = field(row(parent), "On each matching MQTT message", !!spec.message,
          checked => { if (checked) spec.message = true; else delete spec.message; }, null, {type: "checkbox"});
        function updateMode() {
          mode.parentElement.hidden = !spec.state.startsWith("mqtt.");
          if (mode.parentElement.hidden) {
            mode.checked = false;
            delete spec.message;
          }
        }
        key.addEventListener("input", updateMode);
        updateMode();
      }
      const ops = {eq: "Equals", ne: "Not equal", lt: "Less than", le: "At most", gt: "Greater than", ge: "At least"};
      if (event && prefix) ops.changed = "Changed";
      if (!event) ops.available = "Has value";
      const comparison = field(state, "Comparison", spec.op ?? "eq", v => {
        spec.op = v;
        if (v === "changed") delete spec.message;
        if (v === "available" || v === "changed") delete spec.value;
        else spec.value ??= liveValues.get(spec.state) ?? 0;
        refresh();
      }, Object.keys(ops));
      for (const option of comparison.options) option.text = ops[option.value];
      if (spec.op === "changed") {
        parent.append(element("small", {textContent: "Triggers when the value changes in either direction. The first reading sets the baseline."}));
      } else if (spec.op !== "available") field(state, "Value", JSON.stringify(spec.value), v => {
        try { spec.value = JSON.parse(v); } catch { spec.value = v; }
      });
      parent.append(element("small", {textContent: prefix === "mqtt." ? "Enter the topic without mqtt. or choose a value in the browser." :
        prefix === "ha." ? "Example: light.hall or light.hall::brightness" : "Examples: lux, power. Quote text values."}));
    }
  }

  function conditionGroup(parent, rule, refresh) {
    const key = rule.when ? "if" : "while";
    const value = rule[key];
    const children = value?.all || value?.any;
    if (!children && key === "while") trigger(parent, rule, refresh);
    if (rule.when) trigger(parent, rule, refresh);
    const controls = row(parent);
    if (children) {
      if (!rule.when) controls.append(button("Use as event conditions", () => {
        rule.if = rule.while;
        delete rule.while;
        rule.when = {calendar: {at: "08:00"}};
        rule.duration = 60;
        refresh();
      }));
      field(controls, rule.when ? "Additional conditions" : "While active", value.all ? "All (AND)" : "Any (OR)",
        v => { rule[key] = v === "All (AND)" ? {all: children} : {any: children}; }, ["All (AND)", "Any (OR)"]);
    }
    controls.append(button("+ Condition", () => {
      const next = {state: "power", value: true};
      if (children) children.push(next);
      else rule[key] = {all: value ? [value, next] : [next]};
      refresh();
    }));
    if (!children && (!rule.when || !value)) return;
    for (const [index, condition] of (children || [value]).entries()) {
      const block = element("div", {className: "conditionBlock"});
      const remove = button("Remove condition", () => {
        if (children) children.splice(index, 1);
        if (!children?.length) delete rule[key];
        else if (children.length === 1) rule[key] = children[0];
        refresh();
      });
      if (rule.when || children?.length > 1) block.append(remove);
      trigger(block, {while: condition}, refresh, true);
      parent.append(block);
    }
  }

  const styleKeys = ["box", "appearance", "position", "icon", "transition", "animation", "fit", "pixels", "design"];
  function copyDesign(source, target = {}) {
    for (const key of styleKeys) {
      if (key in source) target[key] = clone(source[key]);
      else delete target[key];
    }
    return target;
  }

  function actionFields(parent, rule, action, refresh) {
    const group = row(parent);
    const kinds = {select_set: "Select set", sound: "Play sound", stop_sound: "Stop sound", brightness: "Brightness", overlay: "Overlay set", overlay_source: "Live overlay", overlay_text: "Text overlay", layer: "Layer"};
    const key = Object.keys(kinds).find(k => k in action);
    const index = rule.actions.indexOf(action);
    const names = [...sets.keys()];
    function setLayer(name) {
      const layer = sets.get(name).windows[0];
      rule.actions[index] = {set: name, layer: layer?.id || "", visible: true};
      refresh();
    }
    field(group, "Action", kinds[key], v => {
      const kind = Object.keys(kinds).find(k => kinds[k] === v);
      if (!["overlay_text", "overlay_source", "sound"].includes(kind)) delete rule.queue;
      if (kind === "layer") return setLayer(active);
      const design = copyDesign(action);
      if (kind === "sound") rule.actions[index] = {sound: "chime"};
      else if (kind === "stop_sound") rule.actions[index] = {stop_sound: true};
      else if (kind === "overlay_text") {
        const text = action.template?.replace(/\{[^}]+\}/g, "") || (action.prefix || "") + (action.suffix || "");
        rule.actions[index] = {...design, overlay_text: text.trim() || "Hello"};
      } else if (kind === "overlay_source") {
        rule.actions[index] = {...design, overlay_source: (rule.while || rule.when).state || "mqtt."};
        if (action.overlay_text) rule.actions[index].prefix = action.overlay_text + " ";
      } else rule.actions[index] = {[kind]: kind === "brightness" ? 25 : active};
      refresh();
    }, Object.values(kinds));
    if (key === "sound") {
      const clips = soundPanel.library;
      const choice = field(group, "Sound", action.sound, v => action.sound = v, Object.keys(clips));
      for (const option of choice.options) option.text = clips[option.value];
      const modes = {once: "Once", repeat: "Repeat", active: "While active", loop: "Loop"};
      const mode = action.mode || "once";
      const select = field(group, "Playback", mode, v => { action.mode = v; refresh(); }, Object.keys(modes));
      for (const option of select.options) option.text = modes[option.value];
      const controls = row(parent);
      function number(label, key, fallback, min, max) {
        field(controls, label, action[key] ?? fallback, v => action[key] = v, null, {type: "number", min, max});
      }
      number("Volume (%)", "volume", 70, 0, 100);
      number("Audio priority", "priority", 50, 0, 100);
      number("Cooldown (s)", "cooldown", 0, 0, 86400);
      if (mode === "repeat") number("Total plays", "count", 2, 1, 50);
      if (["repeat", "active"].includes(mode)) number("Pause (s)", "interval", 1, 0, 3600);
      const test = row(parent);
      field(test, "Respect quiet hours", action.respect_quiet !== false, v => action.respect_quiet = v, null, {type: "checkbox"});
      test.append(button("▶ Test sound", async () => {
        try {
          await soundPanel.send("play", action);
          message("Sound test requested · one play on LEDi");
          setTimeout(async () => {
            try {
              const state = await soundPanel.read();
              if (state.error) message(state.error);
            } catch (e) { message(e.message); }
          }, 700);
        } catch (e) { message(e.message); }
      }), button("■ Stop all", async () => {
        try { await soundPanel.send("stop"); message("Playback stopped."); }
        catch (e) { message(e.message); }
      }));
      parent.append(element("small", {textContent: "Panel tests and simulations stay silent. Higher audio priorities interrupt lower ones."}));
    } else if (key === "stop_sound") {
      parent.append(element("small", {textContent: "Stops playback and clears all pending sounds when the rule starts."}));
    } else if (key === "brightness") {
      field(group, "Percent", action.brightness, v => action.brightness = v, null, {type: "number", min: 0, max: 100});
    } else if (key === "overlay_source") {
      const input = field(group, "Source key", action.overlay_source, v => action.overlay_source = v);
      liveField(input);
      const display = row(parent);
      field(display, "Show", "template" in action ? "Template" : "Value with labels", v => {
        if (v === "Fixed text") {
          const fixed = (action.template || (action.prefix || "") + (action.suffix || "")).replace(/\{[^}]+\}/g, "");
          for (const k of ["prefix", "suffix", "formula", "template", "decimals", "max_age", "overlay_source", "sources", "meter", "formats"]) delete action[k];
          action.overlay_text = fixed.trim() || "Hello";
        } else if (v === "Template") {
          action.template = (action.prefix || "") + "{value}" + (action.suffix || "");
        } else { delete action.template; delete action.sources; }
        refresh();
      }, ["Fixed text", "Value with labels", "Template"]);
      if ("template" in action) {
        field(display, "Template", action.template, v => action.template = v, null, {rows: 2, maxLength: 256});
        parent.append(element("small", {textContent: "Use {value}, {raw}, {source}, {date} or {time}. Example: CPU {value} °C"}));
        const extra = action.sources || [];
        extra.forEach((source, i) => {
          const item = row(parent);
          liveField(field(item, "{value" + (i+2) + "}", source, v => extra[i] = v));
          if (i === extra.length - 1) item.append(button("Remove source", () => {
            extra.pop();
            action.template = action.template.replaceAll("{value" + (i+2) + "}", "").trim();
            refresh();
          }));
        });
        if (extra.length < 3) parent.append(button("+ Source", () => {
          action.sources = [...extra, ""];
          action.template += " {value" + (extra.length + 2) + "}";
          refresh();
        }));
      } else {
        field(display, "Prefix", action.prefix, v => action.prefix = v);
        field(display, "Suffix", action.suffix, v => action.suffix = v);
      }
      const format = row(parent);
      field(format, "Formula · optional", action.formula, v => {
        if (v.trim()) action.formula = v;
        else delete action.formula;
      }, null, {placeholder: "value / 1000"});
      field(format, "Decimals", action.decimals ?? "Auto", v => {
        if (v === "Auto") delete action.decimals;
        else action.decimals = Number(v);
      }, ["Auto", "0", "1", "2", "3", "4"]);
      field(format, "Timeout (s) · 0 = off", action.max_age ?? 0, v => action.max_age = v, null,
        {type: "number", min: 0, max: 604800});
    } else if (key === "overlay_text") {
      field(group, "Text", action.overlay_text, v => action.overlay_text = v, null, {rows: 2, maxLength: 256});
      parent.append(element("small", {textContent: "Fixed text only. The trigger value stays hidden."}));
    } else if (key === "layer") {
      field(group, "In set", action.set, setLayer, names);
      const layers = sets.get(action.set)?.windows || [];
      const layerSelect = field(group, "Layer ID", action.layer, v => {
        rule.actions[index] = {set: action.set, layer: v, visible: true};
        refresh();
      }, layers.map(w => w.id));
      for (const option of layerSelect.options) {
        option.text = option.value.charAt(0).toUpperCase() + option.value.slice(1);
      }
      const layer = layers.find(w => w.id === action.layer);
      const property = action.settings ? Object.keys(action.settings)[0] :
        "content_source" in action ? "content_source" : "content" in action ? "content" : "visible";
      const fields = schema.modules[layer?.module]?.fields || {};
      const keys = Object.keys(fields).filter(k => !Array.isArray(fields[k].default) &&
        !["font", "font_preset", "image", "playback"].includes(k));
      const props = row(parent);
      const propertySelect = field(props, "Property", property, v => {
        const patch = v === "visible" ? {visible: true} : ["content", "content_source"].includes(v) ? {[v]: ""} :
          {settings: {[v]: fields[v].default}};
        rule.actions[index] = {set: action.set, layer: action.layer, ...patch};
        refresh();
      }, ["visible", ...(layer?.module === "ticker" ? ["content", "content_source"] : []), ...keys]);
      for (const option of propertySelect.options) {
        option.text = fields[option.value]?.label || ({visible: "Visible", content: "Content", content_source: "Live ticker text"})[option.value];
      }
      const target = action.settings || action, value = target[property];
      const choices = fields[property]?.choices;
      const input = field(props, property === "content_source" ? "Source key" : "Value", value, v => target[property] = typeof value === "number" ? Number(v) : v,
        choices?.length ? choices : null, {type: typeof value === "boolean" ? "checkbox" :
          typeof value === "number" ? "number" : "text"});
      if (property === "content_source") liveField(input);
    } else {
      field(group, "Set", action[key], v => action[key] = v, names);
    }
    if (key === "overlay_source" || key === "overlay_text") {
      const bar = row(parent);
      if (!action.box) field(bar, "Position", action.position === "top" ? "Top" : "Bottom",
        v => { action.position = v.toLowerCase(); refresh(); }, ["Top", "Bottom"]);
      const [x,y,w,h] = action.box || [0, action.position === "top" ? 0 : 111, 128, 17];
      const overlays = rules.flatMap(r => r.actions).filter(a => "overlay_text" in a || "overlay_source" in a);
      const designs = new Map(overlays.filter(a => a.design).map(a => [a.design, a]));
      if (designs.size) {
        const select = field(bar, "Shared design", action.design || "", v => {
          if (v) copyDesign(designs.get(v), action);
          else delete action.design;
          refresh();
        }, ["", ...designs.keys()]);
        select.options[0].text = "Independent";
      }
      bar.append(button("Design overlay…", () => designOverlay(action, next => {
        const linked = next.design ? overlays.filter(a => a !== action && a.design === next.design) : [];
        if (linked.length && !confirm("Apply this design to " + linked.length + " other overlay(s) in this draft?")) return false;
        for (const other of linked) copyDesign(next, other);
        rule.actions[index] = next;
        refresh();
      })), element("small", {textContent: w + " × " + h + " px · X " + x + " · Y " + y}));
    }
    if (rule.actions.length > 1) group.append(button("Remove", () => { rule.actions.splice(index, 1); refresh(); }));
  }

  const sort = $("ruleSort"), grouped = $("ruleGrouped");
  const folded = new Set();
  const byName = (a, b) => a.localeCompare(b, undefined, {numeric: true, sensitivity: "base"});
  try {
    sort.value = localStorage.getItem("ruleSort") || "Manual";
    grouped.checked = localStorage.getItem("ruleGrouped") !== "false";
  } catch {}
  sort.onchange = grouped.onchange = () => {
    try {
      localStorage.setItem("ruleSort", sort.value);
      localStorage.setItem("ruleGrouped", grouped.checked);
    } catch {}
    draw();
  };
  $("ruleCollapse").onclick = () => {
    for (const card of cards.querySelectorAll("details")) card.open = false;
  };
  function uniqueName(base) {
    for (let i = 1; ; i++) {
      const suffix = i === 1 ? "" : " " + i;
      const name = base.slice(0, 64 - suffix.length) + suffix;
      if (!rules.some(r => r.name === name)) return name;
    }
  }
  function draw(open = -1) {
    cards.replaceChildren();
    const manual = rules.map((_, i) => i).sort((a,b) => (rules[a].order ?? a) - (rules[b].order ?? b));
    const order = manual.slice();
    if (sort.value === "Name") order.sort((a,b) => byName(rules[a].name, rules[b].name));
    if (sort.value === "Priority") order.sort((a,b) => (rules[b].priority ?? 50) - (rules[a].priority ?? 50));
    const groups = [...new Set(rules.map(r => r.group).filter(Boolean))].sort(byName);
    $("ruleGroups").replaceChildren(...groups.map(value => element("option", {value})));
    const sections = new Map();
    if (grouped.checked && groups.length) {
      for (const name of [...groups, ""]) {
        const members = rules.filter(r => (r.group || "") === name);
        if (!members.length) continue;
        const section = element("details", {className: "ruleGroup",
          open: !folded.has(name) || (open >= 0 && (rules[open].group || "") === name)});
        section.append(element("summary", {textContent: (name || "Ungrouped") + " · " + members.length}));
        section.ontoggle = () => {
          if (section.isConnected) section.open ? folded.delete(name) : folded.add(name);
        };
        sections.set(name, section);
        cards.append(section);
      }
    }
    order.forEach(index => {
      const rule = rules[index], section = sections.get(rule.group || "") || cards;
      const card = element("details", {open: index === open});
      card.dataset.index = index;
      const refresh = () => draw(index);
      const heading = element("summary");
      const title = () => heading.textContent = rule.name + (rule.enabled === false ? " · Off" : "") +
        " · " + (rule.when ? "Event" : "While active");
      title();
      card.append(heading);
      const group = row(card);
      field(group, "Enabled", rule.enabled !== false, v => { rule.enabled = v; title(); }, null, {type: "checkbox"});
      field(group, "Name", rule.name, v => { rule.name = v; title(); });
      field(group, "Priority", rule.priority ?? 50, v => rule.priority = v, null, {type: "number", min: 0, max: 100});
      const testPanel = button("Test on panel · 5s", async () => {
        try {
          await request("/automations/test", {method: "POST", headers: {"If-Match": revision},
            body: JSON.stringify({rule})});
          backToLive();
          message("Testing “" + rule.name + "” for 5 seconds. No edits saved.");
          if ($("historyPanel").open) history();
        } catch (e) { message(e.message); }
      });
      testPanel.className = "primary";
      group.append(testPanel, button("Delete rule", () => { rules.splice(index, 1); draw(); }));
      const tools = row(card);
      const groupInput = field(tools, "Group", rule.group, value => {
        const name = value.trim();
        if (name) rule.group = name;
        else delete rule.group;
      }, null, {placeholder: "Ungrouped", maxLength: 64});
      groupInput.setAttribute("list", "ruleGroups");
      tools.append(button("Apply group", () => reveal(index)));
      groupInput.onkeydown = e => { if (e.key === "Enter") reveal(index); };
      const duplicate = button("Duplicate", () => {
        const copy = clone(rule);
        copy.name = uniqueName(rule.name.slice(0, 54).trim() + " copy");
        copy.enabled = false;
        const next = rules.push(copy) - 1;
        manual.splice(manual.indexOf(index) + 1, 0, next);
        manual.forEach((i,n) => rules[i].order = n);
        reveal(next);
        message("Copy created. Enable it when ready.");
      });
      duplicate.disabled = rules.length >= 128;
      tools.append(duplicate);
      if (sort.value === "Manual") {
        const siblings = manual.filter(i => !grouped.checked || rules[i].group === rule.group);
        for (const [label, offset] of [["↑ Up", -1], ["↓ Down", 1]]) {
          const other = siblings[siblings.indexOf(index) + offset];
          const move = button(label, () => {
            const a = manual.indexOf(index), b = manual.indexOf(other);
            [manual[a], manual[b]] = [manual[b], manual[a]];
            manual.forEach((i,n) => rules[i].order = n);
            reveal(index);
          });
          move.disabled = other === undefined;
          tools.append(move);
        }
      }
      const spec = rule.while || rule.if;
      const conditions = spec?.all || spec?.any || (spec ? [spec] : []);
      if ((rule.while && rule.if) || conditions.some(c => !(c.calendar || c.sun || c.state !== undefined)) ||
          rule.actions.some(a => a.layer && (Object.keys(a).length > 3 || Object.keys(a.settings || {}).length > 1))) {
        card.append(element("small", {textContent: "Edit compound conditions and actions in JSON."}));
      } else {
        conditionGroup(card, rule, refresh);
        for (const action of rule.actions) actionFields(card, rule, action, refresh);
        card.append(button("+ Action", () => {
          rule.actions.push(rule.queue ? {overlay_text: "Hello", position: "top"} : {select_set: active});
          refresh();
        }));
        if (rule.when && rule.actions.every(a => "overlay_source" in a || "overlay_text" in a || "sound" in a)) {
          field(row(card), "Queue notification", !!rule.queue, v => {
            if (v) rule.queue = true;
            else delete rule.queue;
          }, null, {type: "checkbox"});
          card.append(element("small", {textContent: "Queued events appear one at a time. Their timer starts when shown."}));
        }
      }
      section.append(card);
    });
    if (dialog.open) scheduleCheck(true);
  }

  function reveal(index) {
    draw(index);
    cards.querySelector('[data-index="' + index + '"]').scrollIntoView({block: "nearest"});
  }

  async function history() {
    try {
      const entries = await (await request("/automations/history")).json();
      $("ruleHistory").replaceChildren(...entries.map(entry => element("div", {
        textContent: entry.time.slice(0, 19).replace("T", " ") + " · " + entry.name + " · " + entry.event
      })));
      if (!entries.length) $("ruleHistory").textContent = "No activity since receiver startup.";
    } catch (e) { message(e.message); }
  }
  $("historyPanel").ontoggle = () => { if ($("historyPanel").open) history(); };
  dialog.addEventListener("close", () => $("historyPanel").open = false);
  const draft = () => json.hidden ? rules : JSON.parse(json.value);
  function mode(advanced) {
    json.hidden = !advanced;
    cards.hidden = $("ruleTools").hidden = $("ruleNew").hidden = advanced;
    $("rulesMode").textContent = advanced ? "Form" : "JSON";
    if (advanced) json.value = JSON.stringify(rules, null, 2);
    else draw();
  }
  async function simulate(data) {
    return (await request("/automations/simulate", {method: "POST", body: JSON.stringify(data)})).json();
  }
  $("rulesMode").onclick = async () => {
    try {
      if (!json.hidden) {
        const next = draft();
        await simulate({rules: next});
        rules = next;
      }
      mode(json.hidden);
      message("");
    } catch (e) { message(e.message); }
  };
  $("automations").onclick = async () => {
    try {
      const [response] = await Promise.all([request("/automations"), soundPanel.read()]);
      revision = response.headers.get("ETag");
      rules = await response.json();
      original = JSON.stringify(rules);
      $("ruleResult").textContent = "";
      $("ruleSimulation").open = false;
      $("ruleTime").value = "";
      const error = (await (await request("/automations/status")).json()).error;
      mode(!!error);
      message(error || "");
      dialog.showModal();
      backToLive();
    } catch (e) { notice(e.message); }
  };
  $("ruleNew").onclick = () => {
    rules.push({name: uniqueName("Rule " + (rules.length + 1)), priority: 50, enabled: true,
      while: {calendar: {start: "08:00", end: "09:00"}}, actions: [{select_set: active}]});
    reveal(rules.length - 1);
  };
  function sampleFields() {
    const keys = new Map();
    function collect(c) {
      if (!c) return;
      if (c.state) keys.set(c.state, c.value);
      if (c.not) collect(c.not);
      for (const child of c.all || c.any || []) collect(child);
    }
    for (const rule of draft()) {
      if (rule.enabled === false) continue;
      collect(rule.when);
      collect(rule.while);
      collect(rule.if);
      for (const action of rule.actions) {
        const key = action.overlay_source || action.content_source;
        if (key && !keys.has(key)) keys.set(key, undefined);
        for (const source of action.sources || []) if (source && !keys.has(source)) keys.set(source, undefined);
      }
    }
    const root = $("ruleSamples");
    const old = new Map([...root.querySelectorAll("input")].map(el => [el.name, el.value]));
    root.replaceChildren();
    for (const [key, suggested] of keys) {
      const value = liveValues.get(key);
      const item = row(root);
      item.append(element("code", {textContent: key}));
      const input = field(item, "Test value", old.get(key), () => {}, null,
        {name: key, placeholder: value == null ? "No current value" : "Live · " + value});
      const use = value => button("Use " + value, () => {
        input.value = String(value);
        checkTriggers();
      });
      if (suggested !== undefined) item.append(use(suggested));
      if (["on", "off"].includes(value) || ["on", "off"].includes(suggested)) {
        const other = (suggested ?? value) === "on" ? "off" : "on";
        item.append(use(other));
      }
    }
  }
  const simulation = $("ruleSimulation"), canvas = $("ruleFrame"), live = $("frame");
  const caption = $("ruleCaption"), back = $("ruleBack");
  let generation = 0, pending;
  function paint(image) {
    canvas.width = image.naturalWidth || image.width;
    canvas.height = image.naturalHeight || image.height;
    canvas.style.imageRendering = canvas.width > 128 ? "auto" : "pixelated";
    canvas.getContext("2d").drawImage(image, 0, 0);
    canvas.hidden = false;
  }
  function showLive() {
    if (!dialog.open || simulation.open) return;
    if (!$("previewEnabled").checked || !live.dataset.ready) {
      canvas.hidden = true;
      caption.textContent = $("previewEnabled").checked ? "Waiting for panel…" : "Live preview disabled";
      return;
    }
    paint(live);
    caption.textContent = "Current display · Open Check triggers to simulate.";
  }
  function backToLive() {
    clearTimeout(pending);
    generation++;
    simulation.open = false;
    back.hidden = true;
    $("ruleView").textContent = "Live panel";
    showLive();
  }
  live.addEventListener("load", showLive);
  back.onclick = backToLive;
  dialog.addEventListener("close", () => { if (!dialog.open) backToLive(); });
  simulation.ontoggle = () => {
    if (!simulation.open) {
      $("ruleSamples").replaceChildren();
      backToLive();
      return;
    }
    back.hidden = false;
    $("ruleView").textContent = "Simulation";
    canvas.hidden = true;
    checkTriggers(true);
    simulation.scrollIntoView({block: "nearest"});
  };
  function scheduleCheck(refresh = false) {
    if (!simulation.open) return;
    clearTimeout(pending);
    generation++;
    caption.textContent = "Updating snapshot…";
    pending = setTimeout(() => checkTriggers(refresh), 300);
  }
  $("ruleTime").oninput = () => scheduleCheck();
  $("ruleSamples").oninput = () => scheduleCheck();
  cards.addEventListener("input", () => scheduleCheck(true));
  json.addEventListener("input", () => scheduleCheck(true));
  $("ruleTest").onclick = () => checkTriggers(true);
  async function checkTriggers(refresh = false) {
    clearTimeout(pending);
    const id = ++generation;
    caption.textContent = "Updating snapshot…";
    try {
      if (refresh) sampleFields();
      const states = Object.create(null);
      for (const input of $("ruleSamples").querySelectorAll("input")) {
        const v = input.value.trim();
        if (!v) continue;
        try { states[input.name] = JSON.parse(v); } catch { states[input.name] = v; }
      }
      const result = await simulate({rules: draft(), time: $("ruleTime").value || undefined, states, preview: true});
      if (id !== generation) return;
      const image = new Image();
      image.src = result.preview;
      await image.decode();
      if (id !== generation) return;
      paint(image);
      caption.textContent = [result.scene, result.time.slice(11, 19), ...result.overlays].join(" · ");
      $("ruleResult").textContent = [
        "At " + result.time.slice(0,19).replace("T", " ") + " LEDi would show “" + result.scene + "”.",
        result.active.length ? "Active rules · " + result.active.map(r => r.name).join(", ") : "No rule matches these inputs.",
        ...(result.queued?.length ? ["Queued · " + result.queued.join(", ")] : []),
        ...(result.sounds || []).map(key => "Sound · " + (soundPanel.library[key] || key) + " (silent preview)"),
        ...result.overlays.map(text => "Overlay · " + text),
        ...Object.entries(result.sources).map(([key, name]) => key + " ← " + name)
      ].join("\n");
      message("");
    } catch (e) {
      if (id !== generation) return;
      canvas.hidden = true;
      caption.textContent = "Snapshot unavailable";
      $("ruleResult").textContent = e.message;
    }
  }
  $("rulesSave").onclick = async () => {
    try {
      await request("/automations", {method: "PUT", headers: {"If-Match": revision}, body: JSON.stringify(draft())});
      dialog.close();
    } catch (e) { message(e.message); }
  };
  function close() {
    let changed = true;
    try { changed = JSON.stringify(draft()) !== original; } catch {}
    if (!changed || confirm("Discard unsaved rule changes?")) dialog.close();
  }
  dialog.oncancel = e => { e.preventDefault(); close(); };
  $("rulesClose").onclick = close;
})();
