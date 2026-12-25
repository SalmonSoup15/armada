import { toaster } from "@decky/api";
import { PanelSection } from "../components/Section";
import { useState } from "react";
import type { ReactNode } from "react";
import type { Dispatch, SetStateAction } from "react";
import {
  getConfig,
  setDesktopMode as applyDesktopMode,
  setMtpEnabled as applyMtpEnabled,
  setSshEnabled as applySshEnabled,
  setSwipeGesturesEnabled as applySwipeGesturesEnabled,
} from "../backend";
import { ConfigSection } from "../components/ConfigSection";
import type { ConfigSectionState } from "../hooks/useConfigSection";
import { hasExperimentalConfig } from "../lib/configSections";
import { SectionDescription, SelectEdit, ToggleRow } from "../components/widgets";
import { t, translateLabel } from "../i18n";
import { createConfigMutation } from "../lib/configMutation";
import type { AboutConfig, Config } from "../types";

const saveMtpEnabled = createConfigMutation("mtpEnabled", applyMtpEnabled, { read: getConfig });
const saveDesktopMode = createConfigMutation("desktopMode", applyDesktopMode, { read: getConfig });
const saveSshEnabled = createConfigMutation("sshEnabled", applySshEnabled, { read: getConfig });
const saveSwipeGesturesEnabled = createConfigMutation("swipeGesturesEnabled", applySwipeGesturesEnabled, { read: getConfig, optimistic: false });

export function SshSetting({ config, setConfig }: {
  config: Config & Pick<AboutConfig, "sshEnabled">;
  setConfig: Dispatch<SetStateAction<Config | null>>;
}) {
  return <ToggleRow label={t("settings.enableSsh")} value={config.sshEnabled} onChange={(enabled) => saveSshEnabled(config, setConfig, enabled)} />;
}

export function Settings({ config, setConfig, state, ssh }: {
  config: Config;
  state: ConfigSectionState;
  ssh: ReactNode;
  setConfig: Dispatch<SetStateAction<Config | null>>;
}) {
  const [swipeGesturesSaving, setSwipeGesturesSaving] = useState(false);
  const setMtpEnabled = (enabled: boolean) => saveMtpEnabled(config, setConfig, enabled);
  const setSwipeGesturesEnabled = async (enabled: boolean) => {
    if (swipeGesturesSaving) return;
    setSwipeGesturesSaving(true);
    try {
      await saveSwipeGesturesEnabled(config, setConfig, enabled, (error) => {
        toaster.toast({ title: t("settings.swipeGesturesError"), body: String(error) });
      });
    } finally {
      setSwipeGesturesSaving(false);
    }
  };
  const setDesktopMode = (value: string) => saveDesktopMode(config, setConfig, value, (error) => {
    toaster.toast({ title: t("settings.desktopModeError"), body: String(error) });
  });

  return (
    <>
      <PanelSection title={t("settings.general")}>
        {ssh}
        <ConfigSection config={config} state={state} loaded={hasExperimentalConfig} compact>
          {current => <>
            <ToggleRow
              label={t("settings.usbFileTransfer")}
              description={current.mtpEnabled ? t("settings.enabledUntilShutdown") : t("settings.usbDescription")}
              value={current.mtpEnabled}
              onChange={setMtpEnabled}
            />
            <ToggleRow
              label={t("settings.swipeGestures")}
              description={t("settings.swipeGesturesDescription")}
              value={current.swipeGesturesEnabled}
              disabled={swipeGesturesSaving}
              onChange={setSwipeGesturesEnabled}
              bottomSeparator="none"
            />
          </>}
        </ConfigSection>
      </PanelSection>
      {(config.desktopModes?.length || 0) > 1 ? (
        <PanelSection title={t("settings.desktopMode")}>
          <SectionDescription>{t("settings.desktopDescription")}</SectionDescription>
          <SelectEdit
            bottomSeparator="none"
            value={config.desktopMode || "desktop"}
            options={(config.desktopModes || []).map((option) => ({ ...option, label: translateLabel(option.label) }))}
            onChange={setDesktopMode}
          />
        </PanelSection>
      ) : null}
    </>
  );
}
