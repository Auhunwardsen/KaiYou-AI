// Run the existing dashboard script against a disposable DOM. No browser or network.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const elements = new Map();
const element = () => ({
  dataset: {}, children: [], value: "", append() {}, replaceChildren() {},
  addEventListener() {}, setAttribute() {}, removeAttribute() {},
});
const document = {
  createElement: element,
  querySelector(id) {
    if (!elements.has(id)) elements.set(id, element());
    return elements.get(id);
  },
};
let retry;
const window = { clearTimeout() {}, setTimeout(fn) { retry = fn; } };
const source = fs.readFileSync(path.join(__dirname, "../project-board/board.js"), "utf8");
const context = vm.createContext({
  document, window, AbortSignal, Option: class {},
  fetch: async () => ({ ok: true, text: async () => JSON.stringify({ schema_version: 1, tasks: [] }) }),
});
let attempts = 0;
document.querySelector("#tasks").replaceChildren = () => {
  if (++attempts === 2) throw new Error("transient failure");
};
(async () => {
  await vm.runInContext(source, context);
  assert.equal(document.querySelector("#connection").dataset.state, "offline");
  await retry();
  assert.equal(document.querySelector("#connection").dataset.state, "live");
  assert.equal(document.querySelector("#result-count").textContent, "0 of 0 tasks");
  const rendered = attempts;
  await retry();
  assert.equal(attempts, rendered);
})();
