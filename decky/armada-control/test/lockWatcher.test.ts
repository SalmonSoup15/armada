import assert from "node:assert/strict";
import test from "node:test";
import { loadModule } from "./helpers/loadModule.ts";

type Options = { users?: unknown[]; state?: number; pin?: string; locked?: boolean };

function load({ users = [], state = 0, pin, locked = false }: Options = {}) {
  const sent: boolean[] = [];
  let poll = () => {};
  let ready = () => {};
  const services = new Promise<void>((resolve) => { ready = resolve; });
  const steam = { active: locked, state };
  const window = {
    App: { get LoginState() { return steam.state; }, WaitForServicesInitialized: () => services },
    SteamClient: { User: { GetLoginUsers: async () => users } },
    SuspendResumeStore: { suspending: false },
    securitystore: { IsLockScreenActive: () => steam.active, m_Settings: { strPIN: pin, bLockOnWake: true } },
    setInterval: (fn: () => void) => { poll = fn; return 1; },
    clearInterval: () => { poll = () => {}; },
  };
  const module = loadModule("lib/lockWatcher.ts", {
    "../backend": { setCompanionLocked: async (value: boolean) => { sent.push(value); } },
  }, { window });
  const settle = () => new Promise((resolve) => setTimeout(resolve, 0));
  return {
    module, sent, steam,
    ready: async () => { ready(); await settle(); },
    // The sign-in check runs on every fourth poll.
    tick: async () => { for (let i = 0; i < 4; i++) { poll(); await settle(); } },
  };
}

test("lights the bottom screen during first-time setup", async () => {
  const { module, sent, tick, ready, steam } = load();
  module.registerLockWatcher();
  assert.equal(module.bottomScreenLocked(), true);
  await tick();
  assert.deepEqual(sent, [false]);
  assert.equal(module.bottomScreenLocked(), false);
  await ready();
  steam.active = true;
  await tick();
  assert.deepEqual(sent, [false, true], "follows the lock screen from then on");
  assert.equal(module.bottomScreenLocked(), true);
});

test("lights it on the sign-in screen", async () => {
  const { module, sent, tick } = load({ users: [{}], state: 1 });
  module.registerLockWatcher();
  await tick();
  assert.deepEqual(sent, [false]);
});

test("stays locked while Steam is still starting for a signed-in user", async () => {
  const { module, sent, tick, ready } = load({ users: [{}], state: 3 });
  module.registerLockWatcher();
  await tick();
  await tick();
  assert.deepEqual(sent, []);
  await ready();
  await tick();
  assert.deepEqual(sent, [false]);
});

test("never unlocks early with a PIN or an active lock screen", async () => {
  for (const options of [{ state: 1, pin: "x" }, { state: 1, locked: true }]) {
    const { module, sent, tick } = load(options);
    module.registerLockWatcher();
    await tick();
    assert.deepEqual(sent, []);
  }
});

test("stops polling when unregistered", async () => {
  const { module, sent, tick } = load();
  module.registerLockWatcher()();
  await tick();
  assert.deepEqual(sent, []);
});
