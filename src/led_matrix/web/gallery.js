"use strict";

function galleryFields(parent, w, {fields, catalog, groups}) {
  const panel = element("div", {className: "gallery"});
  parent.append(panel);
  const own = "My Photos", all = "All Artwork", styles = "Art Styles";
  const names = Object.values(groups).flat();
  const open = new Set();
  let photoPage = 0;
  const s = w.settings;
  const photos = () => s.photos ?? [];
  const selectedNames = () => s.collections ?? fields.collections.default;
  const items = name => name === own ? photos().map((_, i) => "photo:" + i) : catalog[name];

  function button(textContent, onclick, title = textContent) {
    const control = element("button", {textContent, onclick, title});
    control.setAttribute("aria-label", title);
    return control;
  }

  function choose(next) {
    s.collections = next;
    if (s.image && !next.some(name => items(name).includes(s.image))) s.image = "";
    change();
    renderGallery();
  }

  function toggle(name, checked) {
    const current = selectedNames();
    if (name === own) {
      choose(checked ? [own, ...current] : current.filter(n => n !== own));
      return;
    }
    const next = current.includes(own) ? [own] : [];
    if (name === all) {
      if (checked) next.push(all);
    } else {
      const expanded = current.flatMap(n => n === all ? names : n === styles ? groups[styles] : [n]);
      const enabled = names.filter(n => n === name ? checked : expanded.includes(n));
      next.push(...(enabled.length === names.length ? [all] : enabled));
    }
    choose(next);
  }

  async function addPhotos(files) {
    if (!files.length) return;
    const added = new Set(photos()), failed = [];
    uploads++;
    $("save").disabled = true;
    panel.inert = true;
    try {
      for (const file of files) {
        try {
          if (file.size > schema.max_asset) throw new Error("Over 32 MiB");
          const response = await request("/assets/photo", {method: "POST", body: file});
          added.add((await response.json()).path);
        } catch (e) { failed.push(file.name + " (" + e.message + ")"); }
      }
      if (!panel.isConnected) return notice("Selection changed. Choose the files again to apply them.");
      if (added.size > photos().length) {
        s.photos = [...added];
        open.add(own);
        if (!selectedNames().includes(own)) toggle(own, true);
        else choose(selectedNames());
      }
      if (failed.length) panel.prepend(element("small", {textContent: "Skipped " + failed.join(", ")}));
    } finally {
      panel.inert = false;
      uploads--;
      $("save").disabled = conflict || uploads > 0;
    }
  }

  function removePhoto(index) {
    s.photos = photos().filter((_, i) => i !== index);
    if (s.image?.startsWith("photo:")) {
      const old = Number(s.image.slice(6));
      if (old === index) s.image = "";
      if (old > index) s.image = "photo:" + (old - 1);
    }
    if (!s.photos.length) toggle(own, false);
    else choose(selectedNames());
  }

  function collectionRow(name, checked, partial = false) {
    const row = element("div", {className: "collection"});
    const check = element("input", {type: "checkbox", checked, indeterminate: partial});
    check.setAttribute("aria-label", name);
    check.onchange = () => toggle(name, check.checked);
    const label = element("label");
    label.append(check, name, element("small", {textContent: items(name).length}));
    row.append(label);
    if (name === own) {
      const input = element("input", {type: "file", multiple: true, accept: "image/*", hidden: true});
      input.onchange = () => { addPhotos([...input.files]); input.value = ""; };
      row.append(input, button("+ Add", () => input.click(), "Add photos"));
    }
    row.append(button("Only", () => choose([name]), "Only " + name));
    return row;
  }

  function section(name, title) {
    const details = element("details", {open: open.has(name)});
    details.append(element("summary", {textContent: title}));
    details.ontoggle = () => details.open ? open.add(name) : open.delete(name);
    panel.append(details);
    return details;
  }

  function thumbnails(container, list, manage) {
    let active = list.includes(s.image) ? s.image : list[0];
    const grid = element("div", {className: "thumbnails"});
    const count = element("small");
    const pageSize = 12;
    let page = manage ? Math.min(photoPage, Math.floor((list.length - 1) / pageSize))
      : Math.floor(list.indexOf(active) / pageSize);
    const back = button("‹", () => show(page - 1), "Previous images");
    const next = button("›", () => show(page + 1), "Next images");
    const nav = element("div", {className: "collection"});
    nav.append(count, back, next);
    container.append(nav, grid);

    function show(n) {
      page = n;
      if (manage) photoPage = n;
      const start = page * pageSize, end = Math.min(start + pageSize, list.length);
      back.disabled = !start;
      next.disabled = end === list.length;
      count.textContent = (manage ? "My Photos" : "Single image") + " · " + (start + 1) + "–" + end + " of " + list.length;
      grid.replaceChildren();
      for (const id of list.slice(start, end)) {
        const personal = id.startsWith("photo:"), index = Number(id.slice(6));
        const title = personal ? "Photo " + (index + 1) : id;
        const src = "/thumbnail/" + (personal ? photos()[index] : catalog[all].indexOf(id));
        const img = element("img", {loading: "lazy", src, alt: ""});
        const cell = element("div");
        if (manage) {
          cell.append(img, button("Remove", () => removePhoto(index), "Remove " + title));
        } else {
          const pick = button("", () => {
            active = s.image = id;
            change();
            for (const other of grid.querySelectorAll("button")) {
              other.setAttribute("aria-pressed", other === pick);
            }
          }, title);
          pick.setAttribute("aria-pressed", active === id);
          pick.append(img, element("span", {textContent: title}));
          cell.append(pick);
        }
        grid.append(cell);
      }
    }
    show(page);
  }

  function renderGallery() {
    const scroll = [...panel.querySelectorAll(".collections")].map(el => el.scrollTop);
    panel.replaceChildren();
    const collections = selectedNames(), list = collections.flatMap(items);
    const enabled = name => collections.includes(all) || collections.includes(name)
      || (collections.includes(styles) && groups[styles].includes(name));
    panel.append(element("b", {textContent: "Collections"}), collectionRow(own, collections.includes(own)));
    if (photos().length) thumbnails(section(own, "Manage photos"), items(own), true);
    const full = names.every(enabled);
    panel.append(collectionRow(all, full, !full && names.some(enabled)));
    for (const [name, group] of Object.entries(groups)) {
      const details = section(name, name + " · " + group.filter(enabled).length + " / " + group.length);
      const rows = element("div", {className: "collections"});
      for (const n of group) rows.append(collectionRow(n, enabled(n)));
      details.append(rows);
      rows.scrollTop = scroll.shift() || 0;
    }
    panel.append(button("Image cache…", openImageCache));
    if (!list.length) panel.append(element("small", {textContent: "Choose a collection or add photos."}));
    else if (s.playback === "Single Image") thumbnails(panel, list, false);
    else panel.append(element("small", {textContent: list.length === 1 ? "1 image selected" : list.length + " images selected"}));
  }
  renderGallery();
}

function openImageCache() {
  const dialog = $("cacheDialog");
  const controls = [$("cacheWarm"), $("cacheCancel"), $("cacheClear")];
  const mib = bytes => (bytes / 1048576).toFixed(1);
  let timer, sequence = 0;
  function usage(label, stats) {
    const row = element("label");
    row.append(label + " · " + stats.entries + " images · " + mib(stats.bytes) + " / " + mib(stats.limit) + " MiB",
      element("progress", {max: stats.limit, value: stats.bytes}));
    return row;
  }

  async function refresh(action = "") {
    clearTimeout(timer);
    const id = ++sequence;
    if (action) controls.forEach(button => button.disabled = true);
    try {
      const result = await request("/image-cache" + action, action ? {method: "POST"} : {});
      const data = await result.json();
      if (id !== sequence) return;
      $("cacheUsage").replaceChildren(usage("RAM", data.ram), usage("Disk", data.disk));
      const hits = data.ram_hits + data.disk_hits;
      const rate = hits + data.misses ? (100 * hits / (hits + data.misses)).toFixed(1) + "% hits" : "No requests yet";
      $("cacheHits").textContent = rate + " · " + data.ram_hits + " RAM · " + data.disk_hits +
        " disk · " + data.misses + " misses · " + data.prefetched + " prefetched";
      $("cacheWarm").hidden = data.warming;
      $("cacheCancel").hidden = !data.warming;
      const state = data.warming ? "Preparing" : data.done < data.total ? "Stopped" : "Finished";
      $("cacheBatch").textContent = data.total ? state + " · " + data.done + " / " + data.total +
        (data.failed ? " · " + data.failed + " failed" : "") : "";
      $("cacheError").hidden = !data.error;
      $("cacheError").textContent = data.error || "";
    } catch (error) {
      $("cacheError").hidden = false;
      $("cacheError").textContent = error.message;
    } finally {
      if (dialog.open && id === sequence) {
        controls.forEach(button => button.disabled = false);
        timer = setTimeout(refresh, 1500);
      }
    }
  }

  dialog.onclose = () => { sequence++; clearTimeout(timer); };
  $("cacheClose").onclick = () => dialog.close();
  $("cacheWarm").onclick = () => refresh("/warm");
  $("cacheCancel").onclick = () => refresh("/cancel");
  $("cacheClear").onclick = () => refresh("/clear");
  dialog.showModal();
  refresh();
}
