import { GamepadButton, Router } from "@decky/ui";

// Steam's window instances carry these; Decky's types omit them.
type Subscribable<T> = { Value: T; Subscribe: (callback: (value: T) => void) => { Unsubscribe: () => void } };
type KeyboardManager = {
  IsShowingVirtualKeyboard?: Subscribable<boolean>;
  HandleVirtualKeyDown?: (key: string) => void;
  SetVirtualKeyboardHidden?: () => void;
};
type SteamWindow = { BrowserWindow?: Window; VirtualKeyboardManager?: KeyboardManager };
type Watched = { steamWindow: SteamWindow; unsubscribe: () => void };

const GAMEPAD_SOURCE = 1;
const FIND_MS = 16;

const steamWindows = (): SteamWindow[] =>
  ((Router as any)?.WindowStore ?? (window as any).Router?.WindowStore)?.SteamUIWindows ?? [];

// Steam's class names change with every build, but keys carry data-key-row. The
// keyboard is the largest element around one that does not span the window.
export function keyboardElement(doc: Document): HTMLElement | null {
  let element = doc.querySelector<HTMLElement>("[data-key-row]");
  const limit = doc.documentElement.clientHeight * 0.9;
  while (element?.parentElement && element.parentElement.getBoundingClientRect().height < limit
         && !element.parentElement.contains(doc.activeElement)) {
    element = element.parentElement;
  }
  return element;
}

// Follows Steam's on-screen keyboard, which opens for its own text fields and
// for games and apps that ask. While the bottom screen shows a keyboard, Steam's
// is only made invisible: closing it would end the text entry. It is also taken
// out of the page's layout, or the space it had would stay as a black box.
export class SteamKeyboard {
  private watched = new Map<KeyboardManager, Watched>();
  private claimed = false;
  private hidden: { element: HTMLElement; restore: () => void } | null = null;
  private revealed = false;
  private finder = 0;

  constructor(private onChange: () => void) {}

  get showing(): boolean {
    return this.active() !== undefined;
  }

  // Windows come and go with games, so this runs on every poll.
  scan() {
    const current = new Set<KeyboardManager>();
    for (const steamWindow of steamWindows()) {
      const manager = steamWindow?.VirtualKeyboardManager;
      if (!manager?.IsShowingVirtualKeyboard?.Subscribe) continue;
      current.add(manager);
      if (this.watched.has(manager)) continue;
      const subscription = manager.IsShowingVirtualKeyboard.Subscribe(() => this.changed());
      this.watched.set(manager, { steamWindow, unsubscribe: () => subscription?.Unsubscribe?.() });
      if (manager.IsShowingVirtualKeyboard.Value) this.changed();
    }
    for (const [manager, { unsubscribe }] of this.watched) {
      if (current.has(manager)) continue;
      unsubscribe();
      this.watched.delete(manager);
      this.changed();
    }
    this.update();
  }

  setClaimed(claimed: boolean) {
    if (claimed === this.claimed) return;
    this.claimed = claimed;
    this.update();
  }

  run(command: string | null) {
    const manager = this.active()?.[0];
    if (command === "enter") manager?.HandleVirtualKeyDown?.("Enter");
    else if (command === "close") manager?.SetVirtualKeyboardHidden?.();
  }

  stop() {
    this.claimed = false;
    this.update();
    for (const { unsubscribe } of this.watched.values()) unsubscribe();
    this.watched.clear();
  }

  private active(): [KeyboardManager, Watched] | undefined {
    return [...this.watched].find(([manager]) => manager.IsShowingVirtualKeyboard?.Value);
  }

  private changed() {
    if (!this.showing) this.revealed = false;
    this.update();
    this.onChange();
  }

  private update() {
    window.clearTimeout(this.finder);
    const steamWindow = this.active()?.[1].steamWindow.BrowserWindow;
    const wanted = this.claimed && !this.revealed && steamWindow !== undefined;
    if (this.hidden && (!wanted || !this.hidden.element.isConnected)) {
      this.hidden.restore();
      this.hidden = null;
    }
    if (wanted && !this.hidden) this.hide(steamWindow);
  }

  private hide(steamWindow: Window) {
    const element = keyboardElement(steamWindow.document);
    if (!element) {
      // Steam renders the keyboard after reporting it, and loads its code on first use.
      this.finder = window.setTimeout(() => this.update(), FIND_MS);
      return;
    }
    const { opacity, pointerEvents, position, width, bottom } = element.style;
    Object.assign(element.style, { opacity: "0", pointerEvents: "none", position: "fixed", width: "100%", bottom: "0" });
    // Controller input still reaches the invisible keys, so a press shows them instead.
    const onButton = (event: Event) => {
      const { button, source } = (event as CustomEvent).detail ?? {};
      if (button === GamepadButton.CANCEL || !element.contains(event.target as Node)) return;
      event.stopPropagation();
      event.preventDefault();
      if (source !== GAMEPAD_SOURCE) return;
      this.revealed = true;
      this.update();
    };
    steamWindow.addEventListener("vgp_onbuttondown", onButton, true);
    this.hidden = {
      element,
      restore: () => {
        steamWindow.removeEventListener("vgp_onbuttondown", onButton, true);
        Object.assign(element.style, { opacity, pointerEvents, position, width, bottom });
      },
    };
  }
}
