import assert from "node:assert/strict";
import test from "node:test";
import { loadModule } from "./helpers/loadModule.ts";

type Call = [method: string, ...args: any[]];

function gameState(extra: Record<string, unknown> = {}, rest: Record<string, unknown> = {}) {
  return { running: false, check: { kind: "none", reason: "" }, model: "off", sgsr3: { installed: false },
    npu_extra: { fg_layer: true, fg_ready: true, fg_installed: true, sr_layer: true, sr: "off", fg: false, ...extra }, ...rest };
}

function load({ installed = true, options = "%command%" as string | null, answers = {} as Record<string, (...args: any[]) => any> } = {}) {
  const calls: Call[] = [];
  const steam: Call[] = [];
  const reports: any[] = [];
  let now = 1000;
  const window = {
    DeckyPluginLoader: { hasPlugin: (name: string) => installed && name === "Vela" },
    DeckyBackend: {
      call: async (route: string, plugin: string, method: string, ...args: any[]) => {
        assert.deepEqual([route, plugin], ["loader/call_plugin_method", "Vela"]);
        calls.push([method, ...args]);
        try {
          return { ok: true, data: answers[method]?.(...args) ?? (method === "game_state" ? gameState() : {}) };
        } catch (error) {
          return { ok: false, error: (error as Error).message };
        }
      },
    },
    SteamClient: { Apps: {
      RegisterForAppDetails: (_: number, callback: (details: unknown) => void) => {
        if (options !== null) setTimeout(() => callback({ strLaunchOptions: options, strShortcutLaunchOptions: `shortcut ${options}` }), 0);
        return { unregister: () => {} };
      },
      GetResolutionOverrideForApp: async () => "Default",
      SetAppLaunchOptions: (...args: any[]) => steam.push(["SetAppLaunchOptions", ...args]),
      SetShortcutLaunchOptions: (...args: any[]) => steam.push(["SetShortcutLaunchOptions", ...args]),
      SetAppResolutionOverride: async (...args: any[]) => { steam.push(["SetAppResolutionOverride", ...args]); },
    } },
    // Steam's silence is waited out at once, and only when it is silent.
    setTimeout: (fn: () => void, ms: number) => (ms && options !== null ? 0 : setTimeout(fn, 0)),
    clearTimeout,
  };
  const module = loadModule("lib/velaBridge.ts", { "../backend": {} }, { window, Date: { now: () => now }, Error, Promise });
  const bridge = new module.VelaBridge(async (state: any) => { reports.push(JSON.parse(JSON.stringify(state))); });
  return { bridge, module, calls, steam, reports, pass: (ms: number) => { now += ms; },
    settle: () => new Promise((resolve) => setTimeout(resolve, 30)) };
}

test("does nothing without Vela", async () => {
  const { bridge, calls, settle } = load({ installed: false });
  bridge.update({ watch: "620", changes: [{ seq: 1, appid: "620", upscale: "off" }] });
  await settle();
  assert.equal(bridge.installed(), false);
  assert.deepEqual(calls, []);
});

test("asks about a game only while the dashboard shows it", async () => {
  const { bridge, calls, reports, pass, settle } = load();
  bridge.update({ watch: "620", changes: [] });
  await settle();
  assert.deepEqual(calls, [["game_state", "620", "Default", "%command%"]]);
  assert.equal(reports[0].appid, "620");
  assert.equal(reports[0].blocked, "");
  bridge.update({ watch: "620", changes: [] });
  await settle();
  assert.equal(calls.length, 1);
  pass(5000);
  bridge.update({ watch: "620", changes: [] });
  await settle();
  assert.deepEqual(calls[1], ["game_state", "620", "Default", null]);
  pass(5000);
  bridge.update({ watch: null, changes: [] });
  await settle();
  assert.equal(calls.length, 2);
});

test("a change goes through Vela, then to Steam's launch options", async () => {
  const { bridge, calls, steam, reports, settle } = load({ answers: {
    apply_npu_fg: () => ({ launch_options: "VELA_NPUFG=1 %command%" }),
    apply_sr_preset: (_id: string, _preset: string, launch: string) => ({ launch_options: launch, resolution: "1280x720" }),
  } });
  bridge.update({ watch: "620", changes: [{ seq: 7, appid: "620", framegen: { on: true, target: 60, cap: 0 } }, { seq: 8, appid: "620", upscale: "balanced" }] });
  await settle();
  assert.deepEqual(calls.filter(([method]) => method !== "game_state"), [
    ["apply_npu_fg", "620", true, "%command%", null, 0, null, null, 60],
    // The second change builds on the options the first one set, though Steam may still report the old ones.
    ["apply_sr_preset", "620", "balanced", "VELA_NPUFG=1 %command%", "Default"],
  ]);
  assert.deepEqual(steam, [["SetAppLaunchOptions", 620, "VELA_NPUFG=1 %command%"], ["SetAppResolutionOverride", 620, "1280x720"]]);
  assert.deepEqual(reports.map((report) => report.handled), [7, 8]);
});

test("a non-Steam game uses Steam's shortcut options", async () => {
  const { bridge, calls, steam, settle } = load({ answers: { apply_npu_fg: () => ({ launch_options: "new" }) } });
  bridge.update({ watch: "3000000001", changes: [{ seq: 1, appid: "3000000001", framegen: { on: true, mult: 2 } }] });
  await settle();
  assert.equal(calls[0][3], "shortcut %command%");
  assert.deepEqual(steam, [["SetShortcutLaunchOptions", 3000000001, "new"]]);
});

test("Vela's refusal reaches the dashboard and Steam is left alone", async () => {
  const { bridge, steam, reports, settle } = load({ answers: { apply_npu_fg: () => { throw Error("anti-cheat in the game"); } } });
  bridge.update({ watch: "620", changes: [{ seq: 3, appid: "620", framegen: { on: true } }] });
  await settle();
  assert.deepEqual(steam, []);
  assert.deepEqual(reports[0].error, { seq: 3, message: "anti-cheat in the game" });
  assert.equal(reports[0].handled, 3);
});

test("unreadable launch options are passed on as unread, so Vela changes nothing", async () => {
  const { bridge, calls, settle } = load({ options: null });
  bridge.update({ watch: "620", changes: [{ seq: 1, appid: "620", framegen: { on: false } }] });
  await settle();
  assert.equal(calls[0][3], null);
});

test("an unanswered state is reported as failed", async () => {
  const { bridge, reports, settle } = load({ answers: { game_state: () => { throw Error("no such method"); } } });
  bridge.update({ watch: "620", changes: [] });
  await settle();
  assert.equal(reports[0].blocked, "failed");
});

test("summarises Vela's state", () => {
  const { module: { velaSummary } } = load();
  const built = { check: { kind: "fsr4", reason: "" }, sgsr3: { installed: true, log: {} } };
  assert.equal(velaSummary(gameState({}, { check: { kind: "none", reason: "anticheat" } })).blocked, "anticheat");
  assert.equal(velaSummary(gameState({ fg_layer: false })).blocked, "unavailable");
  assert.equal(velaSummary(undefined).blocked, "unavailable");
  assert.equal(velaSummary(gameState({}, { ...built, model: "fsr4" })).upscale.profile, "sharpest");
  assert.equal(velaSummary(gameState({}, { ...built, model: "fsr3" })).upscale.profile, "custom");
  assert.equal(velaSummary(gameState({ sr: "enhance" })).upscale.profile, "light");
  assert.equal(velaSummary(gameState({ sr: "cunny", sr_preset: "custom" })).upscale.profile, "custom");
  const live = velaSummary(gameState({ fg: true, fg_needs_restart: true, gs_fps_limit: 40, conflicts: [{ id: "gamescope_fps_cap" }],
    fg_telemetry: { state: "active", baseFps: 39.7, shownFps: 60.2 } }, { running: true }));
  assert.equal(live.restart, true);
  assert.deepEqual([live.framegen.realFps, live.framegen.shownFps, live.framegen.steamLimit], [40, 60, 40]);
});
