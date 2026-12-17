"use strict";

// Keep the last image visible while the next request is in flight.
function watchPreview(frame, url, onLive = () => {}) {
  let tag, unchanged = 0;
  async function refresh() {
    if (document.hidden) return setTimeout(refresh, 500);
    const start = performance.now();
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
      // Include network and decode time in the frame interval.
      unchanged = response.status === 304 ? unchanged + 1 : 0;
      const interval = frame.naturalWidth <= 256 && unchanged < 3 ? 40 : 100;
      setTimeout(refresh, Math.max(0, interval - (performance.now() - start)));
    } catch {
      tag = null;
      onLive(false);
      setTimeout(refresh, 1000);
    }
  }
  refresh();
}
