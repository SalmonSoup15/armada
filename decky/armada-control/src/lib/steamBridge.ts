import { reportRecordingState, reportVelaState, steamBridge } from "../backend";
import { bottomScreenLocked } from "./lockWatcher";
import { recorder, reportRecordingError } from "./recorder";
import { RecorderBridge } from "./recorderBridge";
import { SteamKeyboard } from "./steamKeyboard";
import { VelaBridge } from "./velaBridge";

const POLL_MS = 100;
const IDLE_POLLS = 3;

// Steam exposes these on its client object; Decky's types omit them.
type BrightnessChange = { flBrightness?: number };
type SteamDisplay = {
  RegisterForBrightnessChanges?: (callback: (change: BrightnessChange) => void) => { unregister?: () => void } | undefined;
  SetBrightness?: (brightness: number) => void;
};

// Steam owns the top screen's brightness slider and knows when a text field wants
// a keyboard. Mirror both for the bottom-screen dashboard and apply the
// dashboard's changes through Steam, so both stay in step.
export function registerSteamBridge(): () => void {
  const display = (window as any).SteamClient?.System?.Display as SteamDisplay | undefined;
  let brightness: number | null = null;
  let registration: { unregister?: () => void } | undefined;
  if (display?.RegisterForBrightnessChanges && display.SetBrightness) {
    // Steam's settings store (its own spelling) holds the value before any change fires.
    const seeded = (window as any).SystemStoragStore?.DisplayBrightness?.Value;
    if (typeof seeded === "number") brightness = Math.round(seeded * 100);
    registration = display.RegisterForBrightnessChanges((change) => {
      if (typeof change?.flBrightness === "number") brightness = Math.round(change.flBrightness * 100);
    });
  }

  let busy = false;
  let again = false;
  let stopped = false;
  const exchange = () => {
    if (busy) {
      again = true;
      return;
    }
    busy = true;
    steamBridge(brightness, !stopped && keyboard.showing, !stopped && vela.installed())
      .then((reply) => {
        if (stopped) return;
        if (reply === null) {
          stop();
          return;
        }
        if (typeof reply?.brightness === "number") {
          display?.SetBrightness?.(Math.max(0, Math.min(100, reply.brightness)) / 100);
        }
        keyboard.setClaimed(reply?.keyboard?.claimed === true && !bottomScreenLocked());
        keyboard.run(reply?.keyboard?.command ?? null);
        vela.update(reply?.vela);
        recording.update(reply?.recording);
      })
      .catch(() => {})
      .finally(() => {
        busy = false;
        if (again) {
          again = false;
          exchange();
        }
      });
  };
  const keyboard = new SteamKeyboard(exchange);
  const vela = new VelaBridge(reportVelaState);
  const recording = new RecorderBridge(recorder, reportRecordingState, reportRecordingError);

  let polls = 0;
  const timer = window.setInterval(() => {
    if (!keyboard.showing && polls++ % IDLE_POLLS !== 0) return;
    keyboard.scan();
    if (!busy) exchange();
  }, POLL_MS);
  const stop = () => {
    stopped = true;
    window.clearInterval(timer);
    registration?.unregister?.();
    keyboard.stop();
  };
  return () => {
    if (stopped) return;
    stop();
    exchange();
  };
}
