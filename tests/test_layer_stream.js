"use strict";

// Run with node --test tests/test_layer_stream.js. No browser dependencies.
const assert = require("node:assert/strict");
const {test} = require("node:test");
const {readFileSync} = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");

const source = readFileSync(path.join(__dirname, "../src/led_matrix/web/preview.js"), "utf8");
const {readLayers, layerPackets} = vm.runInNewContext(source + "\n({readLayers, layerPackets})", {
  location: {search: ""}, Blob, URLSearchParams, TextDecoder, setTimeout, clearTimeout,
  createImageBitmap: async blob => ({bytes: await blob.text()})
});

function packet(token, pixels = "", drop = []) {
  const layers = [{token, length: pixels.length}];
  return Buffer.from(JSON.stringify({layers, drop}) + "\n" + pixels);
}

test("a blinking clock reuses decoded tiles and releases expired history", async () => {
  const first = await readLayers(packet("on", "a"), new Map());
  const second = await readLayers(packet("off", "b"), first.tiles);
  const third = await readLayers(packet("on"), second.tiles);
  assert.equal(third.tiles.get("on"), first.tiles.get("on"));
  assert.equal(third.tiles.get("off").bytes, "b");
  const fourth = await readLayers(packet("new", "c", ["off"]), third.tiles);
  assert.equal(fourth.tiles.has("off"), false);
  await assert.rejects(readLayers(packet("off"), fourth.tiles), /Missing layer/);
});

test("fragmented length fields, merged packets, heartbeats and a disconnected stream", async () => {
  const wire = Buffer.from([0,0,0,2, 1,2, 0,0,0,0, 0,0,0,1, 3, 0,0,0,4, 1]);
  const reader = new ReadableStream({
    start(controller) {
      controller.enqueue(wire.subarray(0, 2));
      controller.enqueue(wire.subarray(2, 5));
      controller.enqueue(wire.subarray(5));
      controller.close();
    }
  }).getReader();
  const stream = layerPackets(reader);
  assert.deepEqual([...(await stream.next()).value], [1, 2]);
  assert.deepEqual([...(await stream.next()).value], [3]);
  await assert.rejects(stream.next(), /stream closed/);
});
