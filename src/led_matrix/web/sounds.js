"use strict";

const soundPanel = (() => {
  const dialog = $("soundDialog");
  let library = {}, timer, original;
  const message = text => $("soundMessage").textContent = text;
  const send = (op, data = {}) => request("/sounds/" + op, {method: "POST",
    headers: {"Content-Type": "application/json"}, body: JSON.stringify(data)});
  const read = async () => {
    const state = await (await request("/sounds")).json();
    library = state.library;
    return state;
  };
  function config() {
    return {device: $("soundOutput").value, mute: $("soundMute").checked, volume: $("soundVolume").valueAsNumber,
      quiet: $("soundQuiet").checked, from: $("soundFrom").value, to: $("soundTo").value,
      quiet_volume: $("soundLimit").valueAsNumber};
  }
  function labels() {
    $("soundPercent").textContent = $("soundVolume").value + "%";
    $("limitPercent").textContent = $("soundLimit").value + "%";
    $("quietFields").hidden = !$("soundQuiet").checked;
  }
  function show(state) {
    const select = $("soundOutput"), device = select.value || state.config.device;
    const available = {auto: "Automatic · analog first", ...state.devices};
    if (!available[device]) available[device] = device + " · disconnected";
    if (select.dataset.list !== JSON.stringify(available)) {
      select.dataset.list = JSON.stringify(available);
      select.replaceChildren(...Object.entries(available).map(([k, v]) => new Option(v, k)));
    }
    select.value = device;
    const problem = !state.player ? "ALSA player unavailable" : !state.output ? "No audio output" : state.error;
    const status = [state.output || "Offline", state.config.mute ? "Muted" : state.quiet ? "Quiet hours" : "",
      state.playing ? "Playing " + state.library[state.playing] : "Idle",
      state.pending ? state.pending + " queued" : "", state.completed + " played", problem];
    $("soundStatus").textContent = status.filter(Boolean).join(" · ");
    $("soundStatus").classList.toggle("error", !!problem);
  }
  async function poll() {
    if (!dialog.open) return;
    try { show(await read()); } catch (e) { message(e.message); }
    if (dialog.open) timer = setTimeout(poll, 1200);
  }
  async function run(task) {
    try { message(""); await task(); } catch (e) { message(e.message); }
  }
  const button = (textContent, task) => element("button", {textContent, onclick: () => run(task)});
  function list(state) {
    $("soundList").replaceChildren(...Object.entries(state.library).map(([id, name]) => {
      const row = element("div", {className: "audioRow"});
      row.append(element("span", {textContent: name}), button("▶ Play", () => send("play", {sound: id})));
      if (state.uploads.includes(id)) {
        row.append(button("Rename", async () => {
          const value = prompt("Sound name", name);
          if (!value || value === name) return;
          await send("rename", {id, name: value.trim()});
          list(await read());
        }), button("Delete", async () => {
          if (!confirm("Delete “" + name + "” from LEDi?")) return;
          await send("delete", {id});
          list(await read());
        }));
      } else row.append(element("small", {textContent: "Built-in"}));
      return row;
    }));
  }
  $("sounds").onclick = () => run(async () => {
    const state = await read(), c = state.config;
    $("soundOutput").replaceChildren();
    delete $("soundOutput").dataset.list;
    $("soundMute").checked = c.mute;
    $("soundVolume").value = c.volume;
    $("soundQuiet").checked = c.quiet;
    $("soundFrom").value = c.from;
    $("soundTo").value = c.to;
    $("soundLimit").value = c.quiet_volume;
    show(state);
    labels();
    original = JSON.stringify(config());
    list(state);
    dialog.showModal();
    $("soundBody").scrollTop = 0;
    timer = setTimeout(poll, 1200);
  });
  async function save() {
    const c = config();
    await send("settings", c);
    original = JSON.stringify(c);
    show(await read());
    message("Audio settings saved.");
  }
  $("soundBody").oninput = labels;
  $("soundSave").onclick = () => run(save);
  $("soundTest").onclick = () => run(async () => {
    await save();
    await send("play", {sound: "test"});
  });
  $("soundStop").onclick = () => run(() => send("stop"));
  function close() {
    if (original === JSON.stringify(config()) || confirm("Discard unsaved audio settings?")) dialog.close();
  }
  $("soundClose").onclick = close;
  dialog.oncancel = e => { e.preventDefault(); close(); };
  dialog.onclose = () => clearTimeout(timer);

  // Decode in the browser so the panel only needs ALSA and bounded PCM clips.
  async function wav(file) {
    if (file.size > 16 * 1024 * 1024) throw Error("Choose a clip up to 16 MiB.");
    const rate = 44100;
    const audio = await new OfflineAudioContext(1, 1, rate).decodeAudioData(await file.arrayBuffer());
    if (!audio.length || audio.duration > 30) throw Error("Choose a sound up to 30 seconds.");
    const buffer = new ArrayBuffer(44 + 2 * audio.length), view = new DataView(buffer);
    const tag = (start, str) => [...str].forEach((c, i) => view.setUint8(start+i, c.charCodeAt(0)));
    tag(0, "RIFF"); tag(8, "WAVEfmt "); tag(36, "data");
    for (const [pos, n] of [[4, buffer.byteLength-8], [16, 16], [24, rate], [28, 2*rate], [40, buffer.byteLength-44]])
      view.setUint32(pos, n, true);
    for (const [pos, n] of [[20, 1], [22, 1], [32, 2], [34, 16]]) view.setUint16(pos, n, true);
    const channels = Array.from({length: audio.numberOfChannels}, (_, i) => audio.getChannelData(i));
    for (let i=0; i<audio.length; i++) {
      let sum = 0;
      for (const channel of channels) sum += channel[i];
      view.setInt16(44 + 2*i, Math.round(32767 * Math.min(1, Math.max(-1, sum / channels.length))), true);
    }
    return buffer;
  }
  $("soundUpload").onclick = () => $("soundFile").click();
  $("soundFile").onchange = () => run(async () => {
    const file = $("soundFile").files[0];
    if (!file) return;
    $("soundFile").value = "";
    const name = prompt("Sound name", file.name.replace(/\.[^.]+$/, "").slice(0,64))?.trim();
    if (!name) return;
    message("Importing…");
    await request("/sounds/upload", {method: "POST", headers: {"X-Sound-Name": encodeURIComponent(name)},
      body: await wav(file)});
    list(await read());
    message("Added “" + name + "”.");
  });
  return {read, send, get library() { return library; }};
})();
