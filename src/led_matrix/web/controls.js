"use strict";

let alarmChoices = [];
const gestures = {tap: "Tap", double: "Double tap", hold: "Long press"};
const actions = {"": "None", next: "Next scene", previous: "Previous scene", scene: "Select scene",
  brighter: "Brighter", dimmer: "Dimmer", auto_brightness: "Automatic brightness",
  power: "Display off", toggle_alarm: "Toggle alarm", skip: "Skip next alarm",
  snooze: "Snooze", stop: "Stop alarm", "ha.toggle": "HA · Toggle",
  "ha.turn_on": "HA · Turn on", "ha.turn_off": "HA · Turn off", "mqtt.publish": "MQTT · Publish"};

function touchFields(fields, w) {
  w.events ??= {};
  if (w.module === "alarm" && editorId === receiverId) {
    fields.prepend(element("button", {textContent: "Edit display alarms", onclick: () => $("alarms").click()}));
  }
  if (w.module === "button") {
    const row = element("div", {className: "bar"});
    row.append(element("button", {textContent: "+ Duplicate button", onclick: () => {
      const copy = clone(w);
      let i = 2;
      do { copy.id = "button-" + i++; } while (windows().some(item => item.id === copy.id));
      move(copy, w.x + (w.x + 2*w.width <= size ? w.width : 0), w.y);
      windows().push(copy);
      select(copy);
      change();
    }}));
    if (windows().filter(item => item.module === "button").length > 1) {
      row.append(element("button", {textContent: "Remove", onclick: () => {
        windows().splice(windows().indexOf(w), 1);
        select(windows().find(item => item.module === "button"));
        change();
      }}));
    }
    fields.append(row);
  }
  const section = element("details", {open: w.module === "button" || Object.keys(w.events).length > 0});
  section.className = "touch";
  section.append(element("summary", {textContent: "Touch events"}), element("small", {
    textContent: "Swipe anywhere · ← Next scene · → Previous scene · ↑ Brighter · ↓ Dimmer"
  }));
  section.append(element("small", {
    textContent: "Allow HA entities and MQTT topics in Connections. Switches show the state of their HA tap target."
  }));
  fields.append(section);
  for (const [gesture, title] of Object.entries(gestures)) {
    const row = element("div"), select = element("select");
    select.setAttribute("aria-label", title);
    for (const [key, text] of Object.entries(actions)) {
      const option = new Option(text, key);
      if (editorId !== receiverId && ["toggle_alarm", "skip", "snooze", "stop"].includes(key)) {
        option.disabled = true;
        option.text += " (Room only)";
      } else if (key === "toggle_alarm" && !alarmChoices.length) {
        option.disabled = true;
        option.text += " (add an alarm first)";
      }
      select.append(option);
    }
    select.value = w.events[gesture]?.action || "";
    const extra = element("div");
    row.append(element("span", {textContent: title}), select, extra);
    section.append(row);
    function edit(binding, creating = false) {
      extra.replaceChildren();
      const action = binding.action;
      const apply = () => {
        if (!action) delete w.events[gesture];
        else w.events[gesture] = binding;
        change();
      };
      if (action === "scene") {
        const scene = element("select");
        options(scene, [...sets.keys()], binding.target ?? active);
        if (creating) binding.target = scene.value;
        scene.onchange = () => { binding.target = scene.value; apply(); };
        extra.append(scene);
      } else if (action === "toggle_alarm") {
        const alarm = element("select");
        alarm.setAttribute("aria-label", title + " alarm");
        for (const a of alarmChoices) alarm.append(new Option(a.time + " · " + a.name, a.id));
        if (creating) binding.target = alarm.value;
        if (!alarmChoices.some(a => a.id === binding.target)) {
          alarm.prepend(new Option("Unavailable on this display", binding.target));
        }
        alarm.value = binding.target;
        alarm.disabled = !alarmChoices.length;
        alarm.onchange = () => { binding.target = alarm.value; apply(); };
        extra.append(alarm);
      } else if (action.startsWith("ha.") || action === "mqtt.publish") {
        const mqtt = action === "mqtt.publish";
        const target = element("input", {placeholder: mqtt ? "room/light/set" : "light.bedroom",
          value: binding.target ?? "", maxLength: 256});
        target.setAttribute("list", mqtt ? "mqttTargets" : "haTargets");
        const payload = element("input", {placeholder: "Payload", value: binding.payload ?? "ON", maxLength: 1024});
        const update = () => {
          binding.target = target.value.trim();
          if (mqtt) binding.payload = payload.value;
          apply();
        };
        target.onchange = payload.onchange = update;
        extra.append(target);
        if (mqtt) extra.append(payload);
        if (!binding.target) target.focus();
        return;
      }
      if (creating) apply();
    }
    select.onchange = () => {
      delete w.events[gesture];
      change();
      edit({action: select.value}, true);
    };
    if (w.events[gesture]) edit(w.events[gesture]);
  }
}

async function loadTargets() {
  const links = await (await request("/connections")).json();
  for (const kind of ["ha", "mqtt"]) {
    $(kind + "Targets").replaceChildren(...links[kind].write.map(value => new Option(value, value)));
  }
}

function alarmRow(a, library) {
  const row = element("section", {className: "alarmRow"});
  function field(key, label, type, extra = {}) {
    const input = element("input", {type, name: key, ...extra});
    if (type === "checkbox") input.checked = a[key];
    else input.value = a[key];
    const title = element("label", {textContent: label});
    title.append(input);
    return title;
  }
  const sound = element("select", {name: "sound"});
  for (const [id, label] of Object.entries(library)) sound.append(new Option(label, id));
  sound.value = a.sound;
  const soundLabel = element("label", {textContent: "Sound"});
  soundLabel.append(sound);
  const days = element("div", {className: "alarmDays"});
  for (const [i, label] of ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].entries()) {
    const day = element("label", {textContent: label});
    day.append(element("input", {type: "checkbox", value: String(i), name: "day", checked: a.days.includes(i)}));
    days.append(day);
  }
  const mode = element("select", {name: "mode"});
  options(mode, ["Weekly", "Once"], a.date ? "Once" : "Weekly");
  const once = field("date", "Date", "date");
  mode.onchange = () => {
    days.hidden = mode.value === "Once";
    once.hidden = !days.hidden;
    once.querySelector("input").required = days.hidden;
  };
  mode.onchange();
  row.dataset.id = a.id;
  row.append(field("enabled", "Enabled", "checkbox"), field("time", "Time", "time", {required: true}),
    field("name", "Name", "text", {required: true, maxLength: 64}),
    element("button", {type: "button", textContent: "Remove", onclick: () => row.remove()}),
    mode, days, once, soundLabel, field("volume", "Volume (%)", "number", {min: 1, max: 100, required: true}),
    field("snooze", "Snooze (min)", "number", {min: 1, max: 60, required: true}),
    field("fade", "Fade in (s)", "number", {min: 0, max: 300, required: true}),
    field("sunrise", "Sunrise (min)", "number", {min: 0, max: 60, required: true}),
    field("light", "Wake-up light (optional)", "text", {placeholder: "light.bedroom"}));
  row.querySelector('[name="light"]').setAttribute("list", "haTargets");
  return row;
}

$("alarms").onclick = async () => {
  const dialog = $("alarmDialog"), rows = $("alarmRows"), info = $("alarmInfo");
  try {
    const state = await (await request("/alarms")).json();
    const audio = await (await request("/sounds")).json();
    const issues = [state.error, (!audio.output || !audio.player) && "No ALSA output or player",
      (audio.config.mute || !audio.config.volume) && "Master volume muted"].filter(Boolean);
    info.textContent = [state.next ? "Next alarm · " + state.next : "No upcoming alarm", ...issues].join(" · ");
    rows.replaceChildren(...state.alarms.map(a => alarmRow(a, state.library)));
    $("addAlarm").onclick = () => {
      const row = alarmRow({id: Array.from(crypto.getRandomValues(new Uint32Array(4))).join("-"),
        name: "Wake up", time: "07:00", enabled: true, date: "", days: [0,1,2,3,4], sound: "alert",
        volume: 80, fade: 30, sunrise: 0, snooze: 9, light: ""}, state.library);
      rows.append(row);
      row.scrollIntoView({block: "nearest"});
    };
    $("alarmForm").onsubmit = async e => {
      e.preventDefault();
      const items = Array.from(rows.children, row => {
        const get = key => row.querySelector('[name="' + key + '"]');
        const once = get("mode").value === "Once";
        const a = {id: row.dataset.id, name: get("name").value.trim(), time: get("time").value,
          enabled: get("enabled").checked, sound: get("sound").value, date: once ? get("date").value : "",
          days: once ? [] : [...row.querySelectorAll('[name="day"]:checked')].map(day => Number(day.value)),
          light: get("light").value.trim()};
        for (const key of ["volume", "fade", "sunrise", "snooze"]) a[key] = get(key).valueAsNumber;
        return a;
      });
      try {
        await request("/alarms", {method: "PUT", headers: {"If-Match": state.revision,
          "Content-Type": "application/json"}, body: JSON.stringify(items)});
        alarmChoices = items;
        properties();
        dialog.close();
      } catch (error) { info.textContent = error.message; }
    };
    dialog.showModal();
  } catch (error) { notice(error.message); }
};
$("closeAlarms").onclick = () => $("alarmDialog").close();
loadTargets().catch(error => notice(error.message));
