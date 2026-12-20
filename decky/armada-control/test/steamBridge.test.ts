import assert from "node:assert/strict";
import test from "node:test";
import { loadModule } from "./helpers/loadModule.ts";

function load(display: unknown, replies: Array<number | null>, store?: unknown) {
  const sent: Array<number | null> = [];
  const timers: Array<() => void> = [];
  const window = {
    SteamClient: { System: { Display: display } },
    SystemStoragStore: store,
    setInterval: (fn: () => void) => { timers.push(fn); return 1; },
    clearInterval: () => {},
  };
  const module = loadModule("lib/steamBridge.ts", (id: string) => {
    if (id === "../backend") {
      return { steamBridge: async (brightness: number | null) => { sent.push(brightness); return replies.shift() ?? null; } };
    }
    throw Error(id);
  }, { window });
  return { module, sent, tick: async () => { timers[0](); await new Promise((r) => setTimeout(r, 0)); } };
}

test("mirrors Steam brightness and applies dashboard requests through Steam", async () => {
  let listener: (change: { flBrightness: number }) => void = () => {};
  const set: number[] = [];
  let unregistered = false;
  const display = {
    RegisterForBrightnessChanges: (cb: typeof listener) => { listener = cb; return { unregister: () => { unregistered = true; } }; },
    SetBrightness: (value: number) => set.push(value),
  };
  const { module, sent, tick } = load(display, [null, 30]);
  const stop = module.registerSteamBridge();
  listener({ flBrightness: 0.72 });
  await tick();
  assert.deepEqual(sent, [72]);
  assert.deepEqual(set, []);
  await tick();
  assert.deepEqual(set, [0.3]);
  stop();
  assert.equal(unregistered, true);
});

test("reports Steam's current brightness before any change", async () => {
  const display = { RegisterForBrightnessChanges: () => ({}), SetBrightness: () => {} };
  const { module, sent, tick } = load(display, [null], { DisplayBrightness: { Value: 0.4 } });
  module.registerSteamBridge();
  await tick();
  assert.deepEqual(sent, [40]);
});

test("does nothing when Steam lacks the display API", () => {
  const { module, sent } = load({}, []);
  module.registerSteamBridge()();
  assert.deepEqual(sent, []);
});
