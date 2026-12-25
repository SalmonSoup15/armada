import assert from "node:assert/strict";
import test from "node:test";
import { loadModule } from "./helpers/loadModule.ts";

type Reply = { brightness?: number | null; claimed?: boolean; command?: string | null; vela?: unknown };

class FakeElement {
  children: FakeElement[] = [];
  style: Record<string, string> = { opacity: "", pointerEvents: "", position: "", width: "", bottom: "" };
  isConnected = true;
  parentElement: FakeElement | null;
  height: number;
  key: boolean;
  constructor(parentElement: FakeElement | null, height: number, key = false) {
    this.parentElement = parentElement;
    this.height = height;
    this.key = key;
    parentElement?.children.push(this);
  }
  getBoundingClientRect() { return { height: this.height }; }
  contains(other: unknown): boolean { return other === this || this.children.some((child) => child.contains(other)); }
  find(): FakeElement | null {
    if (this.key) return this;
    for (const child of this.children) {
      const found = child.find();
      if (found) return found;
    }
    return null;
  }
}

function steamWindow(value = false) {
  const listeners = new Set<(value: boolean) => void>();
  const events = new Map<string, (event: any) => void>();
  const root = new FakeElement(null, 800);
  const input = new FakeElement(root, 40);
  const commands: string[] = [];
  const showing = {
    Value: value,
    Subscribe: (callback: (value: boolean) => void) => { listeners.add(callback); return { Unsubscribe: () => listeners.delete(callback) }; },
  };
  const set = (next: boolean) => { showing.Value = next; listeners.forEach((callback) => callback(next)); };
  return {
    commands, events, input, listeners, root, set,
    BrowserWindow: {
      document: { documentElement: { clientHeight: 800 }, activeElement: input, querySelector: () => root.find() },
      addEventListener: (name: string, callback: any) => events.set(name, callback),
      removeEventListener: (name: string) => events.delete(name),
    },
    VirtualKeyboardManager: {
      IsShowingVirtualKeyboard: showing,
      HandleVirtualKeyDown: (key: string) => commands.push(key),
      SetVirtualKeyboardHidden: () => { commands.push("hidden"); set(false); },
    },
    // The keyboard: a wrapper holding a row of keys, 300 px tall in an 800 px window.
    mount() {
      const wrapper = new FakeElement(root, 300);
      const row = new FakeElement(new FakeElement(wrapper, 300), 60);
      return { wrapper, key: new FakeElement(row, 60, true) };
    },
  };
}

function load({ display, replies = [], store, windows = [], screen = { locked: false } }: { screen?: { locked: boolean }; display?: unknown; replies?: Array<Reply | null>; store?: unknown; windows?: any[] } = {}) {
  const sent: Array<[number | null, boolean]> = [];
  const polls: Array<() => void> = [];
  const finders = new Map<number, () => void>();
  let nextId = 1;
  const window = {
    SteamClient: { System: { Display: display } },
    SystemStoragStore: store,
    setInterval: (fn: () => void) => { polls.push(fn); return 1; },
    clearInterval: () => { polls.length = 0; },
    setTimeout: (fn: () => void) => { finders.set(nextId, fn); return nextId++; },
    clearTimeout: (id: number) => { finders.delete(id); },
  };
  const ui = { GamepadButton: { OK: 1, CANCEL: 2 }, Router: { WindowStore: { SteamUIWindows: windows } } };
  const keyboardModule = loadModule("lib/steamKeyboard.ts", { "@decky/ui": ui }, { window });
  const recording: unknown[] = [];
  const vela = { loaded: false, asked: [] as unknown[] };
  const module = loadModule("lib/steamBridge.ts", {
    "./velaBridge": { VelaBridge: class { installed() { return vela.loaded; } update(requests: unknown) { vela.asked.push(requests); } } },
    "./recorder": { recorder: {}, reportRecordingError: String },
    "./recorderBridge": { RecorderBridge: class { update(changes: unknown) { recording.push(changes); } } },
    "./steamKeyboard": keyboardModule,
    "./lockWatcher": { bottomScreenLocked: () => screen.locked },
    "../backend": {
      steamBridge: async (brightness: number | null, keyboard: boolean, loaded: boolean) => {
        assert.equal(loaded, vela.loaded);
        sent.push([brightness, keyboard]);
        const next = replies.shift();
        if (next === null) return null;
        const reply = next ?? {};
        return { brightness: reply.brightness ?? null, keyboard: { claimed: reply.claimed ?? false, command: reply.command ?? null }, vela: reply.vela };
      },
    },
  }, { window });
  const settle = () => new Promise((resolve) => setTimeout(resolve, 0));
  return {
    module, sent, settle, finders, windows, vela,
    // Idle polls run every third interval.
    tick: async () => { for (let i = 0; i < 3; i++) polls[0]?.(); await settle(); },
    find: () => { const due = [...finders.values()]; finders.clear(); due.forEach((fn) => fn()); },
  };
}

test("mirrors Steam brightness and applies dashboard requests through Steam", async () => {
  let listener: (change: { flBrightness: number }) => void = () => {};
  const set: number[] = [];
  let unregistered = false;
  const display = {
    RegisterForBrightnessChanges: (cb: typeof listener) => { listener = cb; return { unregister: () => { unregistered = true; } }; },
    SetBrightness: (value: number) => set.push(value),
  };
  const { module, sent, tick } = load({ display, replies: [{}, { brightness: 30 }] });
  const stop = module.registerSteamBridge();
  listener({ flBrightness: 0.72 });
  await tick();
  assert.deepEqual(sent, [[72, false]]);
  assert.deepEqual(set, []);
  await tick();
  assert.deepEqual(set, [0.3]);
  stop();
  assert.equal(unregistered, true);
});

test("reports Steam's current brightness before any change", async () => {
  const display = { RegisterForBrightnessChanges: () => ({}), SetBrightness: () => {} };
  const { module, sent, tick } = load({ display, store: { DisplayBrightness: { Value: 0.4 } } });
  module.registerSteamBridge();
  await tick();
  assert.deepEqual(sent, [[40, false]]);
});

test("hands the dashboard's Vela requests on", async () => {
  const requests = { watch: "620", changes: [] };
  const { module, vela, tick } = load({ replies: [{}, { vela: requests }] });
  vela.loaded = true;
  module.registerSteamBridge();
  await tick();
  await tick();
  assert.deepEqual(vela.asked, [undefined, requests]);
});

test("stops polling on a device without a bottom screen", async () => {
  const { module, sent, tick } = load({ replies: [null] });
  const stop = module.registerSteamBridge();
  await tick();
  await tick();
  stop();
  await tick();
  assert.equal(sent.length, 1);
});

test("follows the keyboard even when Steam lacks the display API", async () => {
  const steam = steamWindow();
  const { module, sent, tick, settle } = load({ display: {}, windows: [steam] });
  module.registerSteamBridge();
  await tick();
  steam.set(true);
  await settle();
  steam.set(false);
  await settle();
  assert.deepEqual(sent, [[null, false], [null, true], [null, false]]);
});

test("reports a change that arrives while a request is in flight", async () => {
  const steam = steamWindow();
  const { module, sent, tick, settle } = load({ windows: [steam] });
  module.registerSteamBridge();
  await tick();
  steam.set(true);
  steam.set(false);
  await settle();
  assert.deepEqual(sent.at(-1), [null, false]);
});

test("hides Steam's keyboard only while the dashboard has claimed it", async () => {
  const steam = steamWindow();
  const { module, tick, settle, find } = load({ windows: [steam], replies: [{ claimed: true }, { claimed: true }, { claimed: true }, { claimed: false }] });
  module.registerSteamBridge();
  await tick();
  steam.set(true);
  const { wrapper, key } = steam.mount();
  find();
  assert.equal(wrapper.style.opacity, "0");
  assert.equal(wrapper.style.position, "fixed", "its space goes back to the page");
  assert.equal(steam.root.style.opacity, "");
  assert.equal(key.style.opacity, "");
  await settle();
  await tick();
  await tick();
  assert.equal(wrapper.style.opacity, "");
  assert.equal(wrapper.style.position, "");
  assert.equal(steam.VirtualKeyboardManager.IsShowingVirtualKeyboard.Value, true);
});

test("keeps Steam's keyboard while the bottom screen is dark", async () => {
  const steam = steamWindow();
  const screen = { locked: true };
  const { module, tick, find } = load({ windows: [steam], replies: Array(9).fill({ claimed: true }), screen });
  module.registerSteamBridge();
  await tick();
  steam.set(true);
  const { wrapper } = steam.mount();
  await tick();
  find();
  assert.equal(wrapper.style.opacity, "");
  screen.locked = false;
  await tick();
  find();
  assert.equal(wrapper.style.opacity, "0");
});

test("a controller press shows the hidden keyboard instead of typing on it", async () => {
  const steam = steamWindow();
  const { module, tick, find } = load({ windows: [steam], replies: Array(9).fill({ claimed: true }) });
  module.registerSteamBridge();
  await tick();
  const { wrapper, key } = steam.mount();
  steam.set(true);
  find();
  const press = (button: number, source: number, target: unknown = key) => {
    let stopped = false;
    steam.events.get("vgp_onbuttondown")?.({ target, detail: { button, source }, stopPropagation: () => { stopped = true; }, preventDefault: () => {} });
    return stopped;
  };
  assert.equal(press(2, 1), false, "B still closes it");
  assert.equal(press(1, 1, steam.input), false, "presses elsewhere pass");
  assert.equal(press(1, 2), true, "arrow keys do not move the hidden keys");
  assert.equal(wrapper.style.opacity, "0");
  assert.equal(press(1, 1), true);
  assert.equal(wrapper.style.opacity, "");
  await tick();
  assert.equal(wrapper.style.opacity, "", "stays visible for this field");
  steam.set(false);
  steam.set(true);
  assert.equal(wrapper.style.opacity, "0", "hidden again for the next field");
});

test("Enter and Close go through Steam's keyboard manager", async () => {
  const steam = steamWindow(true);
  const { module, sent, tick } = load({ windows: [steam], replies: [{ claimed: true }, { claimed: true, command: "enter" }, { claimed: true, command: "close" }] });
  module.registerSteamBridge();
  await tick();
  await tick();
  await tick();
  assert.deepEqual(steam.commands, ["Enter", "hidden"]);
  assert.deepEqual(sent.at(-1), [null, false]);
});

test("follows windows that open later and drops closed ones", async () => {
  const first = steamWindow();
  const { module, sent, tick, settle, windows } = load({ windows: [first] });
  const stop = module.registerSteamBridge();
  await tick();
  const second = steamWindow();
  windows.push(second);
  await tick();
  second.set(true);
  await settle();
  assert.deepEqual(sent.at(-1), [null, true]);
  windows.pop();
  await tick();
  assert.deepEqual(sent.at(-1), [null, false]);
  assert.equal(second.listeners.size, 0);
  stop();
  assert.equal(first.listeners.size, 0);
});
