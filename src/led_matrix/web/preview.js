"use strict";

// Keep the last image visible while the next request is in flight.
function watchPreview(frame, url, onLive = () => {}) {
  let tag;
  async function refresh() {
    if (document.hidden) return setTimeout(refresh, 500);
    try {
      const response = await fetch(url, {headers: tag ? {"If-None-Match": tag} : {}});
      if (response.status !== 304) {
        if (!response.ok) throw new Error("Preview unavailable");
        const source = URL.createObjectURL(await response.blob());
        try {
          frame.src = source;
          await frame.decode();
        } finally {
          URL.revokeObjectURL(source);
        }
        tag = response.headers.get("ETag");
        frame.style.imageRendering = frame.naturalWidth > 128 ? "auto" : "pixelated";
      }
      onLive(true);
      setTimeout(refresh, 100);
    } catch {
      tag = null;
      onLive(false);
      setTimeout(refresh, 1000);
    }
  }
  refresh();
}
