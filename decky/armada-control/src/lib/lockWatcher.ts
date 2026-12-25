import { setCompanionLocked } from "../backend";

const RESUME_LOCK_GRACE_MS = 5000;
const POLL_MS = 250;
const SIGN_IN_POLLS = 4;
// k_ELoginState_WaitingForCredentials
const WAITING_FOR_CREDENTIALS = 1;

let sent: boolean | undefined;

// Until Steam reports in, gamescope keeps the bottom screen dark and drops its touch.
export const bottomScreenLocked = () => sent !== false;

// Steam starts the services that know about its lock screen only once someone
// signs in, so first-time setup and the sign-in screen would never unlock.
async function signedOut(): Promise<boolean> {
  if ((window as any).App?.LoginState === WAITING_FOR_CREDENTIALS) return true;
  const users = await (window as any).SteamClient?.User?.GetLoginUsers?.();
  return Array.isArray(users) && users.length === 0;
}

// Steam exposes wake-lock settings that Decky's store type omits.
type SecurityStore = Window["securitystore"] & {
  m_Settings?: { bLockOnWake?: boolean; strPIN?: string };
};

// Steam's lock screen never reaches gamescope; mirror it so the bottom screen locks too.
export function registerLockWatcher(): () => void {
  sent = undefined;
  let ready = false;
  let polls = 0;
  let busy = false;
  let lockPending = false;
  let resumedAt: number | undefined;
  let stopped = false;
  const tick = () => {
    const store = window.securitystore as SecurityStore | undefined;
    if (busy || !store?.IsLockScreenActive) return;
    const active = !!store.IsLockScreenActive();
    if (!ready && sent === undefined) {
      if (active || store.m_Settings?.strPIN || polls++ % SIGN_IN_POLLS !== 0) return;
      busy = true;
      signedOut()
        .then((out) => out && !ready && !stopped && !store.IsLockScreenActive() ? report(false) : undefined)
        .catch(() => {})
        .finally(() => { busy = false; });
      return;
    }
    const suspending = !!window.SuspendResumeStore?.suspending;
    // Lock before sleeping: on wake the bottom screen lights before Steam shows its lock screen.
    if (suspending && store.m_Settings?.bLockOnWake && store.m_Settings?.strPIN) {
      lockPending = true;
      resumedAt = undefined;
    }
    if (active) lockPending = false;
    if (lockPending && !suspending) {
      resumedAt ??= Date.now();
      if (Date.now() - resumedAt > RESUME_LOCK_GRACE_MS) lockPending = false;
    }
    const locked = active || lockPending;
    if (locked === sent) return;
    busy = true;
    report(locked)
      .catch(() => {})
      .finally(() => { busy = false; });
  };
  const report = (locked: boolean) => setCompanionLocked(locked).then(() => { sent = locked; });
  // gamescope keeps the bottom screen locked until the first report; an early
  // "unlocked" would beat the lock screen Steam shows on start.
  Promise.resolve((window as any).App?.WaitForServicesInitialized?.())
    .catch(() => {})
    .then(() => { ready = true; });
  const timer = window.setInterval(tick, POLL_MS);
  return () => {
    stopped = true;
    window.clearInterval(timer);
  };
}
