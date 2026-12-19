"use strict";

// Keep the last image visible while the next request is in flight.
function watchPreview(frame, url, onLive = () => {}) {
  const controller = new AbortController();
  const {signal} = controller;
  let timer, tag, unchanged = 0;
  async function refresh() {
    if (document.hidden) {
      timer = setTimeout(refresh, 500);
      return;
    }
    const start = performance.now();
    try {
      const response = await fetch(url, {signal, headers: tag ? {"If-None-Match": tag} : {}});
      if (response.status !== 304) {
        if (!response.ok) throw new Error("Preview unavailable");
        const source = URL.createObjectURL(await response.blob());
        try {
          frame.src = source;
          await frame.decode();
        } finally {
          URL.revokeObjectURL(source);
        }
        if (signal.aborted) return;
        tag = response.headers.get("ETag");
        frame.style.imageRendering = frame.naturalWidth > 128 ? "auto" : "pixelated";
      }
      onLive(true);
      // Include network and decode time in the frame interval.
      unchanged = response.status === 304 ? unchanged + 1 : 0;
      const interval = frame.naturalWidth <= 256 && unchanged < 3 ? 40 : 100;
      timer = setTimeout(refresh, Math.max(0, interval - (performance.now() - start)));
    } catch {
      if (signal.aborted) return;
      tag = null;
      onLive(false);
      timer = setTimeout(refresh, 1000);
    }
  }
  refresh();
  return () => {
    clearTimeout(timer);
    controller.abort();
  };
}
