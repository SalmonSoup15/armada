import { toaster } from "@decky/api";
import { Router } from "@decky/ui";
import { t } from "../i18n";

export type Quality = "low" | "medium" | "high" | "ultra";
export interface Clip { id: string; name: string; seconds: number; date: number; thumb: string }
export interface RecorderState {
  flashback: boolean;
  seconds: number;
  fps: number;
  quality: Quality;
  game: string;
  since: number;
  saving: boolean;
  saved: number;
  loading: boolean;
  clips: Clip[];
}
export interface RecorderChange {
  seq?: number;
  save?: boolean;
  record?: boolean;
  open?: string;
  set?: { flashback?: boolean; seconds?: number; fps?: number; quality?: Quality };
}

type Mark = { timeline: string; offset: number };
type Session = Mark & { from: number };

// Steam's own Game Recording settings, so its settings page and this stay the same thing.
const MODE = "gamerecording_background_mode";
const SECONDS = "gamerecording_ic_seconds";
const FPS = "gamerecording_max_fps";
const BITRATE = "gamerecording_video_bitrate";
const ALWAYS = 1;
const MANUAL = 2;
const MANUAL_RECORDING = 2;
// Steam calls its High preset "default".
const PRESETS: Record<Quality, string> = { low: "preset_low", medium: "preset_medium", high: "preset_default", ultra: "preset_ultra" };

const DEFAULTS_KEY = "armada-flashback-defaults";
const CLIPS_SHOWN = 9;
const THUMB_WIDTH = 320;
// Steam's player stays this far behind live: one video segment and two seconds.
const SETTLE_MS = 5000;
const SETTING_WAIT_MS = 3000;

const settings = () => (window as any).settingsStore;
const steam = () => (window as any).g_GRS;
const number = (value: unknown) => Number(value) || 0;
const wait = (ms: number) => new Promise<void>((resolve) => { window.setTimeout(resolve, ms); });

async function thumbnail(url: string): Promise<string> {
  const image = await createImageBitmap(await (await fetch(url)).blob(), { resizeWidth: THUMB_WIDTH, resizeQuality: "medium" });
  const canvas = document.createElement("canvas");
  canvas.width = image.width;
  canvas.height = image.height;
  canvas.getContext("2d")!.drawImage(image, 0, 0);
  image.close();
  return canvas.toDataURL("image/jpeg", 0.8);
}

// Flashback and recording, done by Steam's Game Recording: Steam captures, stores and shows every clip.
export class Recorder {
  private loaders = new Map<string, any>();
  private written = new Map<string, { value: unknown; at: number }>();
  private thumbs = new Map<string, string>();
  private saving = false;
  private started = 0;
  private saved = 0;
  private mark: (Mark & { gameId: string }) | null = null;

  available(): boolean {
    return typeof steam()?.SaveClip === "function" && typeof settings()?.GetClientSetting === "function";
  }

  private setting(key: string): any {
    const own = this.written.get(key);
    const [value] = settings().GetClientSetting(key);
    // Steam confirms a change a moment after it is made.
    if (own && value !== own.value && Date.now() - own.at < SETTING_WAIT_MS) return own.value;
    this.written.delete(key);
    return value;
  }

  private write(key: string, value: unknown): void {
    this.written.set(key, { value, at: Date.now() });
    settings().GetClientSetting(key)[1](value);
  }

  /** Flashback starts out small; what the user has chosen in Steam before is kept. */
  applyDefaults(): void {
    if (!this.available() || window.localStorage.getItem(DEFAULTS_KEY)) return;
    if (this.setting(MODE) === undefined) return;
    if (this.setting(MODE) !== ALWAYS) {
      this.write(SECONDS, 30);
      this.write(FPS, 30);
      this.write(BITRATE, PRESETS.medium);
    }
    window.localStorage.setItem(DEFAULTS_KEY, "1");
  }

  private game(): { id: string; name: string } | null {
    const app = Router.MainRunningApp as any;
    if (!app) return null;
    return { id: String(app.GetGameID?.() ?? app.gameid ?? app.appid), name: String(app.display_name ?? "") };
  }

  private loader(gameId: string): any {
    if (!this.loaders.has(gameId)) this.loaders.set(gameId, steam().GetTimelineLoaderForGame(gameId));
    return this.loaders.get(gameId).loader;
  }

  // Steam follows a running game's timeline only while something holds its loader.
  private follow(gameId: string | null): void {
    if (gameId) this.loader(gameId);
    if (this.saving || this.mark) return;
    for (const [id, held] of this.loaders) {
      if (id === gameId) continue;
      held.release();
      this.loaders.delete(id);
    }
  }

  private session(gameId: string): Session | null {
    const loader = this.loader(gameId);
    if (!loader.BInitialized()) return null;
    const running = [...loader.GetTimelines()].reverse().find(({ metadata }: any) => loader.BIsTimelineRunning(metadata.timeline_id));
    if (!running) return null;
    const { timeline_id: timeline, recordings = [] } = running.metadata;
    if (!recordings.length) return null;
    return { timeline, offset: loader.GetRunningTimelineDurationMS(timeline), from: number(recordings[recordings.length - 1].start_offset_ms) };
  }

  private recordedBySteam(gameId: string): boolean {
    return (steam().GetAppsWithBackgroundVideo() ?? []).some((app: any) =>
      app.game_id === gameId && app.is_active && app.recording_type === MANUAL_RECORDING);
  }

  private clips(): Clip[] {
    const store = steam();
    return store.GetClipSummaries(store.GetClipIDs())
      .filter((clip: any) => !clip.temporary)
      .sort((a: any, b: any) => number(b.date_clipped || b.date_recorded) - number(a.date_clipped || a.date_recorded))
      .slice(0, CLIPS_SHOWN)
      .map((clip: any) => ({
        id: clip.clip_id,
        name: clip.name || (window as any).appStore?.GetAppOverviewByGameID?.(clip.game_id)?.display_name || "",
        seconds: Math.round(number(clip.duration_ms) / 1000),
        date: number(clip.date_clipped || clip.date_recorded),
        thumb: this.thumb(clip),
      }));
  }

  private thumb(clip: any): string {
    const { clip_id: id, thumbnail_url: url } = clip;
    if (!url) return "";
    if (!this.thumbs.has(id)) {
      this.thumbs.set(id, "");
      thumbnail(url).then((data) => { this.thumbs.set(id, data); }, () => {});
    }
    return this.thumbs.get(id) ?? "";
  }

  state(): RecorderState | null {
    if (!this.available()) return null;
    const flashback = this.setting(MODE) === ALWAYS;
    const game = this.game();
    this.follow(game?.id ?? null);
    if (this.mark && game?.id !== this.mark.gameId) void this.finishMarked().catch(() => {});
    if (!flashback && game && this.recordedBySteam(game.id)) this.started ||= Date.now();
    else if (!this.mark && Date.now() - this.started > SETTING_WAIT_MS) this.started = 0;
    const bitrate = this.setting(BITRATE);
    return {
      flashback,
      seconds: this.setting(SECONDS) ?? 30,
      fps: this.setting(FPS) || 60,
      quality: (Object.keys(PRESETS) as Quality[]).find((id) => PRESETS[id] === bitrate) ?? "high",
      game: game?.name ?? "",
      since: this.started,
      saving: this.saving,
      saved: this.saved,
      loading: steam().BLoadingClips() === true,
      clips: this.clips(),
    };
  }

  private async clip(gameId: string, start: Mark, end: Mark): Promise<void> {
    const at = ({ timeline, offset }: Mark) => ({ timeline_id: timeline, offset_ms: String(Math.round(offset)) });
    const { result, clipSummary } = await steam().SaveClip(gameId, undefined, undefined, at(start), at(end), false, true);
    if (result !== 1 || !clipSummary) throw Error(t("recording.saveFailed"));
    this.saved = Date.now();
    const id = clipSummary.clip_id;
    toaster.toast({ title: t("recording.saved"), body: this.game()?.name ?? "", onClick: () => this.open(id) });
  }

  /** Saves the last seconds before `pressedAt`, once Steam has written them. */
  async save(pressedAt = Date.now()): Promise<void> {
    if (this.saving) return;
    const game = this.game();
    if (!game) throw Error(t("recording.noGame"));
    if (this.setting(MODE) !== ALWAYS) throw Error(t("recording.off"));
    const now = this.session(game.id);
    const late = Math.max(0, Math.min(SETTLE_MS, Date.now() - pressedAt));
    const offset = now ? now.offset - late : 0;
    const from = now ? Math.max(now.from, offset - number(this.setting(SECONDS) ?? 30) * 1000) : 0;
    if (!now || offset - from < 1000) throw Error(t("recording.nothingYet"));
    this.saving = true;
    try {
      await wait(SETTLE_MS - late);
      await this.clip(game.id, { timeline: now.timeline, offset: from }, { timeline: now.timeline, offset });
    } finally {
      this.saving = false;
    }
  }

  async record(on: boolean): Promise<void> {
    if (!on) {
      if (this.mark) return this.finishMarked();
      const game = this.game();
      this.started = 0;
      if (game) await steam().StopRecording(game.id);
      return;
    }
    const game = this.game();
    if (!game) throw Error(t("recording.noGame"));
    if (this.started) return;
    // Flashback already records everything, so only the part to keep has to be remembered.
    if (this.setting(MODE) === ALWAYS) {
      const now = this.session(game.id);
      if (!now) throw Error(t("recording.nothingYet"));
      this.mark = { gameId: game.id, timeline: now.timeline, offset: now.offset };
    } else {
      if (this.setting(MODE) !== MANUAL) this.write(MODE, MANUAL);
      const reply = await steam().StartRecording(game.id);
      if (reply?.BSuccess?.() === false) throw Error(t("recording.startFailed"));
    }
    this.started = Date.now();
  }

  private async finishMarked(): Promise<void> {
    const mark = this.mark;
    if (!mark) return;
    this.mark = null;
    this.started = 0;
    const loader = this.loader(mark.gameId);
    const offset = loader.BIsTimelineRunning(mark.timeline) ? loader.GetRunningTimelineDurationMS(mark.timeline)
      : number(loader.GetTimelineMetadata(mark.timeline)?.metadata.duration_ms);
    this.saving = true;
    try {
      await wait(SETTLE_MS);
      // The start may have left the history Steam keeps.
      const kept = loader.GetTimelineMetadata(mark.timeline)?.metadata.recordings?.[0];
      await this.clip(mark.gameId, { ...mark, offset: Math.max(mark.offset, number(kept?.start_offset_ms)) }, { timeline: mark.timeline, offset });
    } finally {
      this.saving = false;
    }
  }

  async set({ flashback, seconds, fps, quality }: NonNullable<RecorderChange["set"]>): Promise<void> {
    if (seconds !== undefined) this.write(SECONDS, seconds);
    if (fps !== undefined) this.write(FPS, fps);
    if (quality !== undefined) this.write(BITRATE, PRESETS[quality]);
    if (flashback === undefined || flashback === (this.setting(MODE) === ALWAYS)) return;
    if (this.started) await this.record(false);
    this.write(MODE, flashback ? ALWAYS : MANUAL);
  }

  /** Shows a clip, all of them ("media") or Steam's recording settings on the top screen. */
  open(target: string): void {
    const path = target === "media" ? "/media/grid" : target === "settings" ? "/settings/gamerecording" : `/media/item/clip/${encodeURIComponent(target)}`;
    (Router.WindowStore?.GamepadUIMainWindowInstance as any)?.Navigate(path);
  }

  async apply(change: RecorderChange): Promise<void> {
    if (!this.available()) throw Error(t("recording.unavailable"));
    if (change.save) await this.save(change.seq);
    if (change.record !== undefined) await this.record(change.record);
    if (change.set) await this.set(change.set);
    if (change.open) this.open(change.open);
  }

  stop(): void {
    this.mark = null;
    for (const held of this.loaders.values()) held.release();
    this.loaders.clear();
  }
}

export const recorder = new Recorder();

export function reportRecordingError(error: unknown): string {
  const message = error instanceof Error ? error.message : String(error);
  toaster.toast({ title: t("recording.title"), body: message });
  return message;
}
