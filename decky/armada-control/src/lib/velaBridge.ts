import type { VelaChange, VelaRequests } from "../backend";

const VELA = "Vela";
const REFRESH_MS = 4000;
// Steam hands out the old launch options for a moment after they are set.
const LAUNCH_SETTLE_MS = 5000;
const STEAM_TIMEOUT_MS = 10000;

const isShortcut = (appid: string) => Number(appid) >= 2 ** 31;
const steamApps = () => (window as any).SteamClient?.Apps;

function readLaunchOptions(appid: string): Promise<string | null> {
  return new Promise((resolve) => {
    let registration: { unregister?: () => void } | undefined;
    let done = false;
    const finish = (value: string | null) => {
      if (done) return;
      done = true;
      window.clearTimeout(timer);
      window.setTimeout(() => registration?.unregister?.(), 0);
      resolve(value);
    };
    const timer = window.setTimeout(() => finish(null), STEAM_TIMEOUT_MS);
    const key = isShortcut(appid) ? "strShortcutLaunchOptions" : "strLaunchOptions";
    try {
      registration = steamApps().RegisterForAppDetails(Number(appid), (details: any) => {
        if (typeof details?.[key] === "string") finish(details[key]);
      });
    } catch {
      finish(null);
    }
  });
}

async function readResolution(appid: string): Promise<string | null> {
  try {
    const value = await steamApps().GetResolutionOverrideForApp(Number(appid));
    return value == null ? null : String(value);
  } catch {
    return null;
  }
}

function upscaleProfile(state: any, builtin: boolean): string {
  const extra = state.npu_extra ?? {};
  const universal = extra.sr ?? "off";
  const model = state.sgsr3?.installed ? state.model ?? "off" : "off";
  if (universal === "off" && model === "off") return "off";
  if (["light", "balanced", "sharpest"].includes(extra.sr_preset)) return extra.sr_preset;
  if (extra.sr_preset || (builtin && universal !== "off")) return "custom";
  const names: Record<string, string> = { fsr4fast: "balanced", fsr4: "sharpest", enhance: "light", cunny: "balanced", cunny_hq: "sharpest" };
  return names[universal === "off" ? model : universal] ?? "custom";
}

/** What the dashboard shows of Vela's game_state. */
export function velaSummary(state: any) {
  const extra = state?.npu_extra ?? {};
  const telemetry = extra.fg_telemetry ?? null;
  const reason = state?.check?.reason ?? "";
  const builtin = (state?.check?.kind ?? "none") !== "none" && !state?.layer_on;
  const running = state?.running === true;
  const steamCap = (extra.conflicts ?? []).some((conflict: any) => conflict?.id === "gamescope_fps_cap");
  return {
    blocked: ["anticheat", "not_installed", "opengl"].includes(reason) ? reason : extra.fg_layer ? "" : "unavailable",
    paused: state?.paused_all === true,
    running,
    restart: running && (extra.fg_needs_restart === true || extra.sr_needs_restart === true
      || (builtin && state?.sgsr3?.installed === true && !state.sgsr3.log)),
    framegen: {
      on: extra.fg === true,
      mult: extra.fg_mult ?? 2,
      target: extra.fg_target_fps ?? 0,
      cap: extra.fg_cap ?? 0,
      quality: extra.fg_quality ?? "quality",
      ready: extra.fg_ready === true,
      installed: extra.fg_installed === true,
      ultra: extra.fg_ultra_ready === true,
      refresh: extra.gs_refresh ?? 0,
      state: running ? telemetry?.state ?? "" : "",
      realFps: Math.round(telemetry?.baseFps ?? 0),
      shownFps: Math.round(telemetry?.shownFps ?? 0),
      steamLimit: steamCap ? extra.gs_fps_limit ?? 0 : 0,
    },
    upscale: { profile: upscaleProfile(state ?? {}, builtin), builtin, ready: builtin || extra.sr_layer === true },
  };
}

// Changes Vela for the dashboard through Vela's own backend, as its panel does,
// so its checks, its state and the game's launch options stay in one place.
export class VelaBridge {
  private queue: Promise<unknown> = Promise.resolve();
  private pending = 0;
  private handled = 0;
  private error: { seq: number; message: string } | null = null;
  private shown: string | null = null;
  private shownAt = 0;
  private written = new Map<string, { options: string; at: number }>();

  constructor(private report: (state: Record<string, unknown>) => Promise<unknown>) {}

  installed(): boolean {
    return (window as any).DeckyPluginLoader?.hasPlugin?.(VELA) === true;
  }

  update(requests: VelaRequests | undefined): void {
    if (!requests || !this.installed()) {
      this.shown = null;
      return;
    }
    for (const change of requests.changes) this.run(() => this.apply(change));
    const { watch } = requests;
    if (!watch) this.shown = null;
    else if (this.pending === 0 && (watch !== this.shown || Date.now() - this.shownAt >= REFRESH_MS)) {
      this.run(() => this.refresh(watch));
    }
  }

  private run(job: () => Promise<void>): void {
    this.pending++;
    this.queue = this.queue.then(job).catch(() => {}).finally(() => { this.pending--; });
  }

  private async call(method: string, ...args: unknown[]): Promise<any> {
    const reply = await (window as any).DeckyBackend.call("loader/call_plugin_method", VELA, method, ...args);
    if (!reply?.ok) throw Error(reply?.error || "Vela did not answer");
    return reply.data;
  }

  private launchOptions(appid: string): Promise<string | null> {
    const own = this.written.get(appid);
    return own && Date.now() - own.at < LAUNCH_SETTLE_MS ? Promise.resolve(own.options) : readLaunchOptions(appid);
  }

  private async apply(change: VelaChange): Promise<void> {
    const { appid, framegen, upscale } = change;
    try {
      const launch = await this.launchOptions(appid);
      const result = framegen
        ? await this.call("apply_npu_fg", appid, framegen.on, launch, framegen.mult ?? null, framegen.cap ?? null,
          framegen.quality ?? null, null, framegen.target ?? null)
        : await this.call("apply_sr_preset", appid, upscale, launch, await readResolution(appid));
      if (typeof result?.launch_options === "string" && result.launch_options !== launch) {
        this.written.set(appid, { options: result.launch_options, at: Date.now() });
        if (isShortcut(appid)) steamApps().SetShortcutLaunchOptions(Number(appid), result.launch_options);
        else steamApps().SetAppLaunchOptions(Number(appid), result.launch_options);
      }
      if (result?.resolution) await steamApps().SetAppResolutionOverride(Number(appid), result.resolution);
      this.error = null;
    } catch (error) {
      this.error = { seq: change.seq, message: error instanceof Error ? error.message : String(error) };
    }
    this.handled = change.seq;
    await this.refresh(appid);
  }

  private async refresh(appid: string): Promise<void> {
    const launch = appid === this.shown ? null : await this.launchOptions(appid);
    this.shown = appid;
    let summary: Record<string, unknown>;
    try {
      summary = velaSummary(await this.call("game_state", appid, await readResolution(appid), launch));
    } catch (error) {
      summary = { blocked: "failed", detail: error instanceof Error ? error.message : String(error) };
    }
    this.shownAt = Date.now();
    await this.report({ appid, handled: this.handled, error: this.error, ...summary });
  }
}
