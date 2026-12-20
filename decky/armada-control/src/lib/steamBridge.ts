import { steamBridge } from "../backend";

const POLL_MS = 300;

// Steam exposes these on its client object; Decky's types omit them.
type BrightnessChange = { flBrightness?: number };
type SteamDisplay = {
  RegisterForBrightnessChanges?: (callback: (change: BrightnessChange) => void) => { unregister?: () => void } | undefined;
  SetBrightness?: (brightness: number) => void;
};

// Steam owns the top screen's brightness slider. Mirror it for the bottom-screen
// dashboard and apply the dashboard's changes through Steam, so both stay in step.
export function registerSteamBridge(): () => void {
  const display = (window as any).SteamClient?.System?.Display as SteamDisplay | undefined;
  if (!display?.RegisterForBrightnessChanges || !display.SetBrightness) return () => {};
  // Steam's settings store (its own spelling) holds the value before any change fires.
  const seeded = (window as any).SystemStoragStore?.DisplayBrightness?.Value;
  let brightness: number | null = typeof seeded === "number" ? Math.round(seeded * 100) : null;
  let busy = false;
  const registration = display.RegisterForBrightnessChanges((change) => {
    if (typeof change?.flBrightness === "number") brightness = Math.round(change.flBrightness * 100);
  });
  const timer = window.setInterval(() => {
    if (busy) return;
    busy = true;
    steamBridge(brightness)
      .then((request) => {
        if (typeof request === "number") display.SetBrightness?.(Math.max(0, Math.min(100, request)) / 100);
      })
      .catch(() => {})
      .finally(() => { busy = false; });
  }, POLL_MS);
  return () => {
    window.clearInterval(timer);
    registration?.unregister?.();
  };
}
