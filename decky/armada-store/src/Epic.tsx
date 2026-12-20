import { ButtonItem, Focusable, GamepadButton, PanelSection, PanelSectionRow, ToggleField } from "@decky/ui";
import { useCallback, useEffect, useState } from "react";
import * as backend from "./armada-apps/backend";
import { t } from "./armada-apps/i18n";
import { addToSteam, removeFromSteam } from "./armada-apps/lib/shortcuts";
import type { EpicGame, EpicLibrary } from "./armada-apps/types";
import type { useAppManager } from "./armada-apps/useAppManager";

type Manager = ReturnType<typeof useAppManager>;

const muted = { opacity: 0.65, fontSize: "0.9em" } as const;

// A record outlives a shortcut deleted in Steam; only one Steam still lists counts.
function steamShortcut(appid: number | undefined): number | undefined {
  if (appid == null) return undefined;
  const store = (window as any).appStore;
  if (typeof store?.GetAppOverviewByAppID !== "function") return appid;
  return store.GetAppOverviewByAppID(appid) ? appid : undefined;
}

export function EpicScreen({ manager, onBack }: { manager: Manager; onBack: () => void }) {
  const { status, toast, refreshStatus } = manager;
  const [library, setLibrary] = useState<EpicLibrary | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    backend.epicLibrary().then((result) => {
      setLibrary(result);
      setError("");
    }, (reason) => setError(String(reason)));
  }, []);
  useEffect(load, [load]);

  const add = (game: EpicGame) => {
    setBusy(true);
    addToSteam(game.launch, undefined, (appid) => { backend.recordShortcut(game.id, appid).then(refreshStatus, () => {}); })
      .then(() => toast(game.title, t("notifications.addedToSteam")))
      .catch((reason) => toast(t("notifications.couldNotAdd"), String(reason)))
      .finally(() => setBusy(false));
  };

  const remove = (game: EpicGame, appid: number) => {
    setBusy(true);
    Promise.resolve()
      .then(() => removeFromSteam(appid))
      .then(() => backend.clearShortcutRecord(game.id))
      .then(() => toast(game.title, t("notifications.removedFromSteam")), (reason) => toast(game.title, String(reason)))
      .finally(() => {
        refreshStatus();
        setBusy(false);
      });
  };

  const toggleAntiCheat = (enabled: boolean) => {
    setBusy(true);
    backend.setAntiCheat(enabled)
      .then(load, (reason) => toast(t("epic.antiCheatToggle"), String(reason)))
      .finally(() => setBusy(false));
  };

  const installRuntime = () => {
    if (!library) return;
    window.SteamClient?.URL?.ExecuteSteamURL?.(`steam://install/${library.runtimeAppid}`);
  };

  const antiCheat = library?.antiCheat;
  const needsRuntime = !!library?.games.some((game) => game.eac) && !antiCheat?.runtime;

  return (
    <Focusable onButtonDown={(event) => {
      if (event.detail.button === GamepadButton.BUMPER_LEFT) {
        event.stopPropagation();
        if (!event.detail.is_repeat) onBack();
      }
    }} actionDescriptionMap={{ [GamepadButton.BUMPER_LEFT]: t("common.back") }}>
      <PanelSection>
        <PanelSectionRow><ButtonItem layout="below" onClick={onBack}>{t("common.back")}</ButtonItem></PanelSectionRow>
      </PanelSection>
      <PanelSection title={t("epic.title")}>
        {error && <PanelSectionRow><div>{error}</div></PanelSectionRow>}
        {!library && !error && <PanelSectionRow><div>{t("common.loading")}</div></PanelSectionRow>}
        {library && !library.signedIn && <PanelSectionRow><div style={muted}>{t("epic.signIn")}</div></PanelSectionRow>}
        {library && library.signedIn && !library.games.length &&
          <PanelSectionRow><div style={muted}>{t("epic.noGames")}</div></PanelSectionRow>}
        {library?.games.map((game) => {
          const shortcut = steamShortcut(status?.shortcuts?.[game.id]);
          const note = [!game.installed && t("epic.missing"), game.eac && t("epic.antiCheatTag")].filter(Boolean).join(" - ");
          return (
            <PanelSectionRow key={game.id}>
              <ButtonItem layout="below" disabled={busy || (shortcut == null && !game.installed)}
                onClick={() => shortcut == null ? add(game) : remove(game, shortcut)}
                label={game.title} description={note || undefined}>
                {shortcut == null ? t("epic.addToSteam") : t("epic.removeFromSteam")}
              </ButtonItem>
            </PanelSectionRow>
          );
        })}
        {library && <PanelSectionRow><ButtonItem layout="below" disabled={busy} onClick={load}>{t("epic.refresh")}</ButtonItem></PanelSectionRow>}
      </PanelSection>
      {antiCheat && <PanelSection title={t("epic.antiCheat")}>
        <PanelSectionRow><div style={muted}>{t("epic.antiCheatWarning")}</div></PanelSectionRow>
        <PanelSectionRow>
          <ToggleField label={t("epic.antiCheatToggle")} description={t("epic.antiCheatHelp")}
            checked={!!antiCheat.enabled} disabled={busy || !antiCheat.available || antiCheat.state === "no-tool"}
            onChange={toggleAntiCheat} />
        </PanelSectionRow>
        {!antiCheat.available && <PanelSectionRow><div style={muted}>{antiCheat.error || t("epic.antiCheatUnavailable")}</div></PanelSectionRow>}
        {antiCheat.available && antiCheat.state === "no-tool" && <PanelSectionRow><div style={muted}>{t("epic.toolMissing")}</div></PanelSectionRow>}
        {antiCheat.enabled && antiCheat.state === "valve" && <PanelSectionRow><div style={muted}>{t("epic.toolReplaced")}</div></PanelSectionRow>}
        {antiCheat.available && antiCheat.state !== "no-tool" && <PanelSectionRow><div style={muted}>
          {t("epic.versions", { tool: antiCheat.toolVersion || "?", patched: antiCheat.patchedVersion || "?" })}
        </div></PanelSectionRow>}
        {needsRuntime && <>
          <PanelSectionRow><div style={muted}>{t("epic.runtimeMissing")}</div></PanelSectionRow>
          <PanelSectionRow><ButtonItem layout="below" onClick={installRuntime}>{t("epic.installRuntime")}</ButtonItem></PanelSectionRow>
        </>}
      </PanelSection>}
    </Focusable>
  );
}
