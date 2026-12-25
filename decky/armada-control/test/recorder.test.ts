import assert from "node:assert/strict";
import test from "node:test";
import { loadModule } from "./helpers/loadModule.ts";

const plain = (value: any) => JSON.parse(JSON.stringify(value));

function setup({ mode = 0, app = { id: "252950", name: "Rocket League" } as any, offset = 90000, start = "2000", recordings = true, result = 1 } = {}) {
  const calls: any[] = [];
  const values: Record<string, any> = {
    gamerecording_background_mode: mode, gamerecording_ic_seconds: 10, gamerecording_max_fps: 60, gamerecording_video_bitrate: "preset_default",
  };
  let now = 1_000_000;
  let running = true;
  let held = 0;
  let active: any[] = [];
  let clips: any[] = [];
  let mainApp = app;
  const timers: Array<{ at: number; fn: () => void }> = [];
  const metadata = { timeline_id: "t2", duration_ms: "0", recordings: recordings ? [{ start_offset_ms: start }] : [] };
  const loader = {
    BInitialized: () => true,
    GetTimelines: () => [{ metadata: { timeline_id: "t1", recordings: [] } }, { metadata }],
    BIsTimelineRunning: (id: string) => running && id === "t2",
    GetRunningTimelineDurationMS: () => offset + now - 1_000_000,
    GetTimelineMetadata: () => ({ metadata }),
  };
  const stored = new Map<string, string>();
  const window = {
    settingsStore: { GetClientSetting: (key: string) => [values[key], (value: any) => { calls.push(["set", key, value]); values[key] = value; }] },
    g_GRS: {
      SaveClip: async (...args: any[]) => {
        calls.push(["clip", ...plain(args.slice(3, 5))]);
        return result === 1 ? { result, clipSummary: { clip_id: "clip_9" } } : { result };
      },
      StartRecording: async (id: string) => { calls.push(["start", id]); active = [{ game_id: id, is_active: true, recording_type: 2 }]; return { BSuccess: () => true }; },
      StopRecording: async (id: string) => { calls.push(["stop", id]); active = []; },
      GetTimelineLoaderForGame: () => { held++; return { loader, release: () => { held--; } }; },
      GetAppsWithBackgroundVideo: () => active,
      GetClipIDs: () => clips.map((clip) => clip.clip_id),
      GetClipSummaries: (ids: string[]) => clips.filter((clip) => ids.includes(clip.clip_id)),
      BLoadingClips: () => false,
    },
    localStorage: { getItem: (key: string) => stored.get(key) ?? null, setItem: (key: string, value: string) => stored.set(key, value) },
    setTimeout: (fn: () => void, ms: number) => { timers.push({ at: now + ms, fn }); },
  };
  const module = loadModule("lib/recorder.ts", {
    "@decky/api": { toaster: { toast: (toast: any) => calls.push(["toast", toast.title]) } },
    "@decky/ui": { Router: {
      get MainRunningApp() { return mainApp && { GetGameID: () => mainApp.id, display_name: mainApp.name }; },
      WindowStore: { GamepadUIMainWindowInstance: { Navigate: (path: string) => calls.push(["open", path]) } },
    } },
    "../i18n": { t: (key: string) => key },
  }, { window, Date: class extends Date { static now() { return now; } }, fetch: async () => { throw new Error("offline"); } });
  const settle = () => new Promise((resolve) => setImmediate(resolve));
  return {
    recorder: module.recorder, calls, values, settle, window,
    get held() { return held; },
    clips: (next: any[]) => { clips = next; },
    quit: (duration: string) => { running = false; metadata.duration_ms = duration; mainApp = null; },
    pass: async (ms: number) => { now += ms; for (const timer of timers.splice(0)) timer.at <= now ? timer.fn() : timers.push(timer); await settle(); },
    now: () => now,
  };
}
const at = (offset: number) => ({ timeline_id: "t2", offset_ms: String(offset) });

test("Flashback starts at 30 seconds and 30 FPS, once, and keeps what the user already set up", () => {
  const fresh = setup();
  fresh.recorder.applyDefaults();
  const state = fresh.recorder.state();
  assert.deepEqual([state.flashback, state.seconds, state.fps, state.quality], [false, 30, 30, "medium"]);
  fresh.values.gamerecording_ic_seconds = 60;
  fresh.recorder.applyDefaults();
  assert.equal(fresh.recorder.state().seconds, 60);
  const existing = setup({ mode: 1 });
  existing.recorder.applyDefaults();
  assert.equal(existing.recorder.state().seconds, 10);
  assert.equal(existing.calls.length, 0);
});

test("a Flashback ends when it was asked for and is saved once Steam has written it", async () => {
  const app = setup({ mode: 1 });
  app.values.gamerecording_ic_seconds = 30;
  const saved = app.recorder.save(app.now() - 400);
  assert.equal(app.recorder.state().saving, true);
  void app.recorder.save();
  await app.pass(4000);
  assert.deepEqual(app.calls, []);
  await app.pass(1000);
  await saved;
  assert.deepEqual(app.calls, [["clip", at(59600), at(89600)], ["toast", "recording.saved"]]);
  assert.equal(app.recorder.state().saving, false);
  assert.ok(app.recorder.state().saved > 0);
});

test("a Flashback never reaches back past what was recorded, and says why it cannot save", async () => {
  const short = setup({ mode: 1, start: "85000" });
  const saved = short.recorder.save();
  await short.pass(5000);
  await saved;
  assert.deepEqual(short.calls[0], ["clip", at(85000), at(90000)]);
  await assert.rejects(setup({ mode: 0 }).recorder.save(), /recording.off/);
  await assert.rejects(setup({ mode: 1, app: null }).recorder.save(), /recording.noGame/);
  await assert.rejects(setup({ mode: 1, recordings: false }).recorder.save(), /recording.nothingYet/);
  const failing = setup({ mode: 1, result: 2 });
  const failed = assert.rejects(failing.recorder.save(), /recording.saveFailed/);
  await failing.pass(5000);
  await failed;
  assert.equal(failing.recorder.state().saving, false);
});

test("Record uses Steam's manual recording while Flashback is off", async () => {
  const app = setup({ mode: 0 });
  await app.recorder.record(true);
  assert.ok(app.recorder.state().since > 0);
  await app.recorder.record(false);
  assert.equal(app.recorder.state().since, 0);
  assert.deepEqual(app.calls, [["set", "gamerecording_background_mode", 2], ["start", "252950"], ["stop", "252950"]]);
});

test("Record keeps its part of the Flashback history, also when the game ends first", async () => {
  const app = setup({ mode: 1 });
  await app.recorder.record(true);
  await app.pass(60000);
  assert.ok(app.recorder.state().since > 0);
  const stopped = app.recorder.record(false);
  await app.pass(5000);
  await stopped;
  assert.deepEqual(app.calls[0], ["clip", at(90000), at(150000)]);
  const ended = setup({ mode: 1 });
  await ended.recorder.record(true);
  ended.quit("120000");
  ended.recorder.state();
  await ended.pass(5000);
  assert.deepEqual(ended.calls[0], ["clip", at(90000), at(120000)]);
  ended.recorder.state();
  assert.equal(ended.held, 0, "Steam's timeline is let go after the game");
});

test("switching Flashback off finishes a recording first", async () => {
  const app = setup({ mode: 1 });
  await app.recorder.record(true);
  await app.pass(10000);
  const off = app.recorder.set({ flashback: false });
  await app.pass(5000);
  await off;
  assert.deepEqual(app.calls.map((call) => call[0]), ["clip", "toast", "set"]);
  assert.equal(app.recorder.state().flashback, false);
});

test("the newest clips are listed, and pages open on the top screen", async () => {
  const app = setup();
  app.clips([
    { clip_id: "old", name: "Old", duration_ms: "10000", date_clipped: 5 },
    { clip_id: "tmp", name: "Tmp", duration_ms: "10000", date_clipped: 9, temporary: true },
    ...Array.from({ length: 9 }, (_, i) => ({ clip_id: `c${i}`, name: "New", duration_ms: "30000", date_recorded: 10 + i, thumbnail_url: "x" })),
  ]);
  const { clips } = app.recorder.state();
  assert.equal(clips.length, 9);
  assert.deepEqual(plain(clips[0]), { id: "c8", name: "New", seconds: 30, date: 18, thumb: "" });
  for (const target of ["media", "settings", "clip 1"]) await app.recorder.apply({ open: target });
  assert.deepEqual(app.calls, [["open", "/media/grid"], ["open", "/settings/gamerecording"], ["open", "/media/item/clip/clip%201"]]);
});

test("without Steam's recorder nothing is changed", async () => {
  const app = setup();
  (app.window as any).g_GRS = undefined;
  app.recorder.applyDefaults();
  assert.equal(app.recorder.state(), null);
  await assert.rejects(app.recorder.apply({ save: true }), /recording.unavailable/);
  assert.equal(app.calls.length, 0);
});

test("the bridge reports only changes, and answers a request before a long save ends", async () => {
  const { RecorderBridge } = loadModule("lib/recorderBridge.ts", {});
  const reports: any[] = [];
  let finish: (error?: Error) => void = () => {};
  const fake = { applyDefaults() {}, available: () => true, state: () => ({ flashback: true }),
    apply: () => new Promise<void>((resolve, reject) => { finish = (error) => error ? reject(error) : resolve(); }) };
  const bridge = new RecorderBridge(fake, async (state: any) => { reports.push(plain(state)); }, (error: Error) => error.message);
  bridge.update([]);
  bridge.update(undefined);
  assert.equal(reports.length, 1);
  bridge.update([{ seq: 7, save: true }]);
  assert.equal(reports[1].handled, 7);
  finish(new Error("full"));
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(reports[2].error, "full");
});
