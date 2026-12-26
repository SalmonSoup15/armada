import { useEffect, useState } from "react";
import { PanelSection } from "../components/Section";
import { ButtonRow, ReadOnlyRow, SelectEdit, ToggleRow } from "../components/widgets";
import { t, type TranslationKey } from "../i18n";
import { recorder, reportRecordingError, type RecorderChange } from "../lib/recorder";

const LENGTHS = [10, 20, 30, 45, 60, 120, 300];
const QUALITIES: [string, TranslationKey][] = [["low", "recording.low"], ["medium", "options.medium"], ["high", "recording.high"], ["ultra", "recording.ultra"]];

export function Recording({ active }: { active: boolean }) {
  const [state, setState] = useState(() => recorder.state());
  useEffect(() => {
    if (!active) return;
    recorder.applyDefaults();
    const refresh = () => setState(recorder.state());
    refresh();
    const timer = window.setInterval(refresh, 1000);
    return () => window.clearInterval(timer);
  }, [active]);
  if (!state) return <PanelSection><ReadOnlyRow bottomSeparator="none" label={t("recording.unavailable")} /></PanelSection>;
  const apply = (change: RecorderChange) => {
    recorder.apply(change).catch(reportRecordingError).finally(() => setState(recorder.state()));
    setState(recorder.state());
  };
  const lengths = LENGTHS.includes(state.seconds) ? LENGTHS : [...LENGTHS, state.seconds].sort((a, b) => a - b);
  return <>
    <PanelSection title="Flashback">
      <ToggleRow label={t("recording.keep")} value={state.flashback} onChange={(flashback) => apply({ set: { flashback } })} />
      <ButtonRow layout="below" variant="primary" disabled={!state.flashback || !state.game || state.saving} onClick={() => apply({ save: true })}>
        {state.saving ? t("recording.saving") : t("recording.saveLast", { seconds: state.seconds })}
      </ButtonRow>
      <SelectEdit
        bottomSeparator="none"
        label={t("recording.length")}
        value={state.seconds}
        options={lengths.map((data) => ({ data, label: t("recording.seconds", { seconds: data }) }))}
        onChange={(seconds) => apply({ set: { seconds } })}
      />
    </PanelSection>
    <PanelSection title={t("recording.title")}>
      <ButtonRow layout="below" disabled={!state.game || state.saving} onClick={() => apply({ record: !state.since })}>
        {t(state.since ? "recording.stop" : "recording.start")}
      </ButtonRow>
      <SelectEdit
        label={t("recording.quality")}
        value={state.quality}
        options={QUALITIES.map(([data, label]) => ({ data, label: t(label) }))}
        onChange={(quality) => apply({ set: { quality } })}
      />
      <SelectEdit
        label={t("recording.fps")}
        value={state.fps}
        options={[30, 60].map((data) => ({ data, label: String(data) }))}
        onChange={(fps) => apply({ set: { fps } })}
      />
      <ButtonRow layout="below" onClick={() => apply({ open: "media" })}>{t("recording.openMedia")}</ButtonRow>
      <ButtonRow layout="below" bottomSeparator="none" onClick={() => apply({ open: "settings" })}>{t("recording.openSettings")}</ButtonRow>
    </PanelSection>
  </>;
}
