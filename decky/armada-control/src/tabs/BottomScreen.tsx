import { toaster } from "@decky/api";
import { PanelSection } from "../components/Section";
import { useEffect } from "react";
import type { Dispatch, SetStateAction } from "react";
import {
  getBottomScreenActive,
  getBottomScreenOptions,
  getConfig,
  setBottomScreenBrightness as applyBottomScreenBrightness,
  setBottomScreenBrightnessSync as applyBottomScreenBrightnessSync,
  setBottomScreenButtons,
  setBottomScreenEnabled as applyBottomScreenEnabled,
  setBottomShell as applyBottomShell,
  setDashboardPreference,
} from "../backend";
import { ButtonRow, SectionDescription, SelectEdit, SliderEdit, ToggleRow } from "../components/widgets";
import { useBackendState } from "../hooks/useBackendState";
import { useDebouncedApply } from "../hooks/useDebouncedApply";
import { t, translateLabel, type TranslationKey } from "../i18n";
import { createConfigMutation, markConfigFieldChange } from "../lib/configMutation";
import type { Config, DashboardPreferences } from "../types";

const saveBottomScreenEnabled = createConfigMutation("bottomScreenEnabled", applyBottomScreenEnabled, { read: getConfig });
const saveBottomShell = createConfigMutation("bottomShell", applyBottomShell, { read: getConfig });
const saveBottomScreenBrightnessSync = createConfigMutation("bottomScreenBrightnessSync", applyBottomScreenBrightnessSync, { read: getConfig });

const DIM_CHOICES: [number, TranslationKey][] = [[0, "common.never"], [30, "dashboard.dim30"], [60, "dashboard.dim60"], [300, "dashboard.dim300"]];
// In the order of the dashboard's own tabs, which its saved page number counts.
const PAGES: TranslationKey[] = ["dashboard.pageQuick", "dashboard.pagePower", "dashboard.pageLeds", "dashboard.pageMonitor", "recording.title", "dashboard.pageKeys", "dashboard.pageSettings"];
const CORNERS: Record<string, TranslationKey> = {
  topLeft: "dashboard.topLeft", topRight: "dashboard.topRight", bottomLeft: "dashboard.bottomLeft", bottomRight: "dashboard.bottomRight",
};

function DashboardSettings({ dashboard }: { dashboard: boolean }) {
  const { value: options, setValue, error, refresh } = useBackendState(getBottomScreenOptions);
  if (error) return <PanelSection><ButtonRow layout="below" onClick={() => { void refresh(); }}>{t("common.retry")}</ButtonRow></PanelSection>;
  if (!options) return null;
  const failed = (cause: unknown) => {
    toaster.toast({ title: t("dashboard.error"), body: String(cause) });
    void refresh();
  };
  const setPreference = <K extends keyof DashboardPreferences>(key: K, value: DashboardPreferences[K]) => {
    setValue((current) => current && { ...current, preferences: { ...current.preferences, [key]: value } });
    setDashboardPreference(key, value).catch(failed);
  };
  const saveButtons = (mapping: Record<string, string>) => {
    setBottomScreenButtons(mapping)
      .then((saved) => setValue((current) => current && { ...current, mapping: saved }))
      .catch(failed);
  };
  const { preferences, corners, actions, mapping } = options;
  const positions = Object.keys(CORNERS).filter((corner) => corners[corner]);
  return <>
    {dashboard ? <PanelSection title={t("settings.bottomShellDashboard")}>
      <SelectEdit
        label={t("dashboard.dim")}
        value={preferences.dimSeconds}
        options={DIM_CHOICES.map(([data, label]) => ({ data, label: t(label) }))}
        onChange={(value) => setPreference("dimSeconds", value)}
      />
      <SelectEdit
        label={t("dashboard.startPage")}
        value={preferences.startPage}
        options={PAGES.map((label, data) => ({ data, label: t(label) }))}
        onChange={(value) => setPreference("startPage", value)}
      />
      <ToggleRow label={t("dashboard.autoKeyboard")} value={preferences.autoKeyboard} onChange={(value) => setPreference("autoKeyboard", value)} />
      <ToggleRow label={t("dashboard.clock24")} value={preferences.clock24} onChange={(value) => setPreference("clock24", value)} />
      <ToggleRow bottomSeparator="none" label={t("dashboard.fahrenheit")} value={preferences.fahrenheit} onChange={(value) => setPreference("fahrenheit", value)} />
    </PanelSection> : null}
    {positions.length ? <PanelSection title={t("dashboard.buttons")}>
      {positions.map((corner) => <SelectEdit
        key={corner}
        label={t(CORNERS[corner])}
        value={mapping[corner]}
        options={Object.entries(actions).map(([data, label]) => ({ data, label: translateLabel(label) }))}
        onChange={(action) => {
          const next = { ...mapping, [corner]: action };
          setValue((current) => current && { ...current, mapping: next });
          saveButtons(next);
        }}
      />)}
      <ButtonRow layout="below" bottomSeparator="none" onClick={() => saveButtons({})}>{t("dashboard.resetButtons")}</ButtonRow>
    </PanelSection> : null}
  </>;
}

export function BottomScreen({ config, setConfig }: {
  config: Config;
  setConfig: Dispatch<SetStateAction<Config | null>>;
}) {
  const updateBottomScreenBrightness = useDebouncedApply(
    async () => (await getConfig()).bottomScreenBrightness,
    (value) => setConfig((current) => current ? { ...current, bottomScreenBrightness: value } : current),
    applyBottomScreenBrightness,
    t("settings.bottomScreenBrightnessError"),
    150,
  );
  const setBottomScreenBrightness = (value: number) => {
    markConfigFieldChange(setConfig, "bottomScreenBrightness");
    updateBottomScreenBrightness(value);
  };

  useEffect(() => {
    if (!config.bottomScreenBrightnessSupported) return;
    let cancelled = false;
    const refresh = async () => {
      try {
        const active = await getBottomScreenActive();
        if (!cancelled) {
          markConfigFieldChange(setConfig, "bottomScreenActive");
          setConfig((current) => current && current.bottomScreenActive !== active
            ? { ...current, bottomScreenActive: active } : current);
        }
      } catch (error) {
        if (!cancelled) setConfig((current) => current && current.bottomScreenActive
          ? { ...current, bottomScreenActive: false } : current);
      }
    };
    void refresh();
    const timer = window.setInterval(refresh, 2000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [config.bottomScreenBrightnessSupported, setConfig]);

  const setBottomScreenEnabled = (enabled: boolean) => saveBottomScreenEnabled(config, setConfig, enabled, (error) => {
    toaster.toast({ title: t("settings.bottomScreenError"), body: String(error) });
  });
  const setBottomShell = (shell: string) => saveBottomShell(config, setConfig, shell, (error) => {
    toaster.toast({ title: t("settings.bottomShellError"), body: String(error) });
  });
  const setBottomScreenBrightnessSync = (enabled: boolean) => saveBottomScreenBrightnessSync(config, setConfig, enabled, (error) => {
    toaster.toast({ title: t("settings.syncBrightnessError"), body: String(error) });
  });

  if (!config.bottomScreenSupported) return null;
  return <>
    <PanelSection title={t("settings.dualScreenTitle")}>
      <SectionDescription>{t("settings.dualScreenDescription")}</SectionDescription>
      <ToggleRow
        bottomSeparator="standard"
        label={t("settings.bottomScreen")}
        description={t("settings.bottomScreenDescription")}
        value={!!config.bottomScreenEnabled}
        onChange={setBottomScreenEnabled}
      />
      <SelectEdit
        label={t("settings.bottomShell")}
        bottomSeparator={config.bottomScreenBrightnessSupported && config.bottomScreenActive ? "standard" : "none"}
        value={config.bottomShell || "dashboard"}
        options={[
          { data: "dashboard", label: t("settings.bottomShellDashboard") },
          { data: "plasma", label: t("settings.bottomShellPlasma") },
        ]}
        onChange={setBottomShell}
      />
      {config.bottomScreenBrightnessSupported && config.bottomScreenActive ? (
        <ToggleRow
          bottomSeparator={config.bottomScreenBrightnessSync ? "none" : "standard"}
          label={t("settings.syncBrightness")}
          description={t("settings.syncBrightnessDescription")}
          value={!!config.bottomScreenBrightnessSync}
          onChange={setBottomScreenBrightnessSync}
        />
      ) : null}
      {config.bottomScreenBrightnessSupported && config.bottomScreenActive && !config.bottomScreenBrightnessSync ? (
        <SliderEdit
          label={t("settings.bottomScreenBrightness")}
          value={config.bottomScreenBrightness ?? 0}
          bottomSeparator="none"
          min={0}
          max={100}
          step={1}
          onChange={setBottomScreenBrightness}
        />
      ) : null}
    </PanelSection>
    <DashboardSettings dashboard={!!config.bottomScreenEnabled && (config.bottomShell || "dashboard") === "dashboard"} />
  </>;
}
