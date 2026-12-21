"use strict";

function browseTopics(select) {
  const dialog = $("topicsDialog"), tree = $("topicTree"), search = $("topicSearch");
  const info = $("topicInfo"), branches = new Map(), topics = new Map();
  let session, timer, closed = false, since = 0;
  const post = data => request("/mqtt/browser", {
    method: "POST", body: JSON.stringify(data), keepalive: data.action === "close"
  });
  const release = () => {
    if (session) post({action: "close", session}).catch(() => {});
    session = null;
  };
  function close() {
    closed = true;
    clearTimeout(timer);
    release();
    window.removeEventListener("pagehide", close);
    tree.replaceChildren();
    search.oninput = dialog.onclose = null;
    if (dialog.open) dialog.close();
  }
  function filter() {
    const term = search.value.toLowerCase().trim();
    for (const branch of branches.values()) {
      branch.node.hidden = true;
      if (term) branch.node.open = true;
      else branch.node.open = branch.expanded;
    }
    for (const item of topics.values()) {
      for (const leaf of item.leaves) {
        leaf.hidden = !leaf.title.toLowerCase().includes(term);
        if (!leaf.hidden) for (const branch of item.path) branch.hidden = false;
      }
    }
  }
  function insert(parent, child, key) {
    child.dataset.key = key;
    const before = [...parent.children].find(node => node.dataset.key?.localeCompare(key) > 0);
    parent.insertBefore(child, before || null);
  }
  function update(topic, sample) {
    let item = topics.get(topic);
    const parts = topic.split("/");
    if (!item) {
      let parent = tree;
      const path = [];
      for (let i = 0; i < parts.length - 1; i++) {
        const name = parts.slice(0, i + 1).join("/");
        if (!branches.has(name)) {
          const node = element("details"), branch = {node, expanded: false};
          node.append(element("summary", {textContent: parts[i] || "(empty)"}));
          node.ontoggle = () => { if (!search.value.trim()) branch.expanded = node.open; };
          insert(parent, node, parts[i]);
          branches.set(name, branch);
        }
        parent = branches.get(name).node;
        path.push(parent);
      }
      item = {parent, path, leaves: []};
      topics.set(topic, item);
    }
    const fields = Object.entries(sample.fields);
    if (!fields.length) fields.push(["", null]);
    const shape = JSON.stringify(fields.map(([key]) => key));
    if (item.shape !== shape) {
      for (const leaf of item.leaves) leaf.remove();
      item.shape = shape;
      item.leaves = fields.map(([field]) => {
        const key = topic + (field ? "::" + field : "");
        const leaf = element("button", {title: key});
        leaf.append(element("span", {textContent: (parts.at(-1) || "(empty)") + (field ? " · " + field : "")}),
          element("strong"));
        leaf.onclick = () => { select(key, leaf.sample); dialog.close(); };
        insert(item.parent, leaf, parts.at(-1));
        return leaf;
      });
    }
    fields.forEach(([, value], i) => {
      const leaf = item.leaves[i];
      leaf.sample = value;
      leaf.disabled = value === null || topic.includes("::");
      leaf.lastChild.textContent = value === null ? "No scalar value" : JSON.stringify(value);
    });
  }
  async function poll() {
    try {
      const data = await (await post(session ? {action: "poll", session, since} : {action: "open"})).json();
      session = data.session;
      if (closed) return release();
      since = data.revision;
      const changed = Object.entries(data.topics);
      for (const [topic, sample] of changed) update(topic, sample);
      if (changed.length) filter();
      info.textContent = [data.state, data.error, topics.size + " topics", since + " messages",
        data.limited ? "Topic limit reached" : ""].filter(Boolean).join(" · ");
      timer = setTimeout(poll, 1000);
    } catch (e) {
      if (!closed) info.textContent = e.message;
      release();
    }
  }
  tree.replaceChildren();
  info.textContent = "Connecting…";
  search.value = "";
  search.oninput = filter;
  dialog.onclose = close;
  window.addEventListener("pagehide", close);
  $("topicsClose").onclick = () => dialog.close();
  dialog.showModal();
  search.focus();
  poll();
}

$("watchBrowse").onclick = () => browseTopics(topic => {
  const watch = $("mqttWatch");
  watch.value = [...new Set([...watch.value.split("\n"), topic].filter(Boolean))].join("\n");
});

function browseEntities(select) {
  const dialog = $("entitiesDialog"), tree = $("entityTree"), search = $("entitySearch");
  let entities = [], revision = 0;
  function draw() {
    const term = search.value.toLowerCase().trim();
    tree.replaceChildren();
    let count = 0;
    for (const [id, entry] of entities) {
      const fields = Object.entries(entry.attributes);
      const name = entry.attributes.friendly_name || id;
      if (![id, name, ...Object.keys(entry.attributes)].join(" ").toLowerCase().includes(term)) continue;
      count++;
      if (count > 150) continue;
      const item = element("details");
      const summary = element("summary", {textContent: name === id ? id : name + " · " + id});
      item.append(summary);
      function add(key, title, value) {
        const button = element("button");
        button.append(element("span", {textContent: title}), element("strong", {textContent: value ?? "Unavailable"}));
        button.onclick = () => { select(key, value); dialog.close(); };
        item.append(button);
      }
      add(id, "State", entry.value);
      for (const [key, value] of fields) add(id + "::" + key, key, value);
      item.open = !!term && count <= 4;
      tree.append(item);
    }
    $("entitiesInfo").textContent = count + " entities" + (count > 150 ? " · Showing the first 150. Refine your search." : "");
  }
  async function load() {
    const id = ++revision;
    $("entitiesInfo").textContent = "Loading…";
    try {
      const result = await (await request("/ha/entities")).json();
      if (id !== revision || !dialog.open) return;
      entities = Object.entries(result.entities).sort(([a],[b]) => a.localeCompare(b));
      draw();
      if (result.state !== "Connected") $("entitiesInfo").textContent = "Home Assistant · " + result.state;
    } catch (e) { $("entitiesInfo").textContent = e.message; }
  }
  search.value = "";
  search.oninput = draw;
  $("entitiesRefresh").onclick = load;
  $("entitiesClose").onclick = () => dialog.close();
  dialog.onclose = () => { revision++; entities = []; tree.replaceChildren(); };
  dialog.showModal();
  search.focus();
  load();
}
$("watchEntities").onclick = () => browseEntities(key => {
  const watch = $("haWatch");
  watch.value = [...new Set([...watch.value.split("\n"), key].filter(Boolean))].join("\n");
});
