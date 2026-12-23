"use strict";

let linksRevision, sourceList;

const liveValues = new Map();

function updateReading(reading) {
  const input = reading.previousElementSibling;
  const value = liveValues.get((input.dataset.prefix || "") + input.value);
  reading.textContent = value == null ? "No reading" : "Live · " + value;
}

function showConnections(links, state) {
  if (state) {
    liveValues.clear();
    liveValues.set("lux", state.lux);
    liveValues.set("brightness", state.brightness.current);
    liveValues.set("power", state.power);
  }
  const keys = ["lux", "brightness", "power"];
  const summary = [];
  for (const [kind, link] of Object.entries(links)) {
    const title = kind === "ha" ? "HA" : "MQTT";
    const info = link.state + " · " + link.messages + " messages";
    if (link.state !== "Disabled" || link.error) summary.push(title + " · " + info);
    const status = $(kind + "Status");
    status.dataset.state = link.state;
    status.textContent = info + (link.last ? " · Last " + new Date(link.last).toLocaleTimeString() : "") +
      (link.error ? " · " + link.error : "");
    const values = $(kind + "Values");
    keys.push(...Object.keys(link.values));
    for (const [key, value] of Object.entries(link.values)) liveValues.set(key, value);
    if ($("linksDialog").open) {
      const rows = Object.entries(link.values).map(([key, value]) => {
        const div = element("div");
        div.append(element("code", {textContent: key}), element("strong", {
          textContent: link.stale?.includes(key) ? "Expired" : value === null ? "Unavailable" : String(value)
        }));
        return div;
      });
      values.replaceChildren(...rows);
    }
  }
  document.querySelectorAll(".sourceReading").forEach(updateReading);
  $("linkSummary").textContent = summary.join("   /   ");
  const serialized = JSON.stringify(keys);
  if (sourceList !== serialized) {
    sourceList = serialized;
    $("sourceKeys").replaceChildren(...keys.map(value => element("option", {value})));
  }
}

document.getElementById("connections").onclick = async () => {
  try {
    const response = await request("/connections");
    linksRevision = response.headers.get("ETag");
    const config = await response.json();
    for (const kind of ["mqtt", "ha"]) {
      $(kind + "Enabled").checked = config[kind].enabled;
      $(kind + "Watch").value = config[kind].watch.join("\n");
      $(kind + "Write").value = config[kind].write.join("\n");
      $(kind + "Clear").checked = false;
    }
    $("mqttHost").value = config.mqtt.host;
    $("mqttPort").value = config.mqtt.port;
    $("mqttTimeout").value = config.mqtt.timeout ?? 0;
    $("mqttTls").checked = config.mqtt.tls;
    $("mqttUser").value = config.mqtt.username;
    $("haUrl").value = config.ha.url;
    $("linksMessage").textContent = "";
    $("linksDialog").showModal();
    showConnections(await (await request("/connections/status")).json());
  } catch (e) { notice(e.message); }
};
document.getElementById("linksClose").onclick = () => $("linksDialog").close();
document.getElementById("linksDialog").onclose = () => {
  $("mqttSecret").value = $("haSecret").value = "";
};
document.getElementById("linksSave").onclick = async () => {
  const config = {
    mqtt: {host: $("mqttHost").value.trim(), port: $("mqttPort").valueAsNumber,
      timeout: $("mqttTimeout").valueAsNumber, tls: $("mqttTls").checked, username: $("mqttUser").value},
    ha: {url: $("haUrl").value.trim()}
  };
  for (const kind of ["mqtt", "ha"]) {
    const cfg = config[kind];
    cfg.enabled = $(kind + "Enabled").checked;
    cfg.watch = $(kind + "Watch").value.split("\n").map(v => v.trim()).filter(Boolean);
    cfg.write = $(kind + "Write").value.split("\n").map(v => v.trim()).filter(Boolean);
    const value = $(kind + "Secret").value;
    if (value || $(kind + "Clear").checked) cfg[kind === "ha" ? "token" : "password"] = value;
  }
  $("linksSave").disabled = true;
  try {
    const response = await request("/connections", {method: "PUT", headers: {"If-Match": linksRevision},
      body: JSON.stringify(config)});
    linksRevision = response.headers.get("ETag");
    $("mqttSecret").value = $("haSecret").value = "";
    $("mqttClear").checked = $("haClear").checked = false;
    $("linksMessage").textContent = "Saved";
    await loadTargets();
  } catch (e) { $("linksMessage").textContent = e.message; }
  finally { $("linksSave").disabled = false; }
};
