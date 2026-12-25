import { toaster } from "@decky/api";
import { ProgressBar } from "@decky/ui";
import { PanelSection } from "./Section";
import { useCallback, useEffect, useState } from "react";
import { overclockTune } from "../backend";
import { t } from "../i18n";
import type { OverclockStep, OverclockTune } from "../types";
import { showArmadaModal } from "./modalFocusView";
import { ArmadaConfirmModal } from "./ArmadaModalRoot";
import { ButtonRow, ReadOnlyRow, SectionDescription, SupportingText } from "./widgets";

const stepColor: Record<OverclockStep["result"] | "stock", string> = {
  pass: "#59bf40",
  fail: "#e2443a",
  blocked: "#e2443a",
  untested: "#3a404b",
  stock: "#8b929a",
};

interface Bar {
  label: string;
  size: number;
  result: OverclockStep["result"] | "stock";
}

export function barSummary(bars: Bar[]): string {
  return bars.map(bar => `${bar.label} ${bar.result === "pass" ? "+" : bar.result === "untested" || bar.result === "stock" ? "-" : "x"}`).join("  ");
}

// Nothing to show while the firmware caps the clock, or before that is known.
export function clockBars(tune: OverclockTune): Bar[] {
  const { result, mhz } = tune.clockLimit;
  if (!tune.gpu.length || result === "blocked" || (tune.running && mhz > 0 && result !== "open")) return [];
  const low = tune.stockGpuMhz * 0.9;
  const top = Math.max(...tune.gpu.map(step => step.mhz));
  return [{ mhz: tune.stockGpuMhz, result: "stock" as const }, ...tune.gpu]
    .map(step => ({ label: `${step.mhz}`, size: (step.mhz - low) / Math.max(1, top - low), result: step.result }));
}

export function voltageBars(tune: OverclockTune): Bar[] {
  const { available, stockLevel, steps } = tune.voltage;
  if (!available || !steps.length) return [];
  return [{ label: t("overclock.stock"), size: 1, result: "stock" as const },
    ...steps.map((step, index) => ({ label: `-${index + 1}`, size: step.level / Math.max(1, stockLevel), result: step.result }))];
}

export function gainText(tune: OverclockTune): string {
  const { gain, status } = tune;
  if (status !== "passed" || !gain) return "";
  return ([["GPU", gain.gpu], ["CPU", gain.cpu]] as const)
    .filter((part): part is readonly ["GPU" | "CPU", number] => typeof part[1] === "number")
    .map(([name, value]) => `${name} ${value > 0 ? "+" : ""}${value.toFixed(1)}%`).join("  ·  ");
}

// One bar per step tried: green when it passed, red when it failed.
function StepLadder({ bars }: { bars: Bar[] }) {
  return <div className="armada-oc-ladder" role="img" aria-label={barSummary(bars)}
    style={{ display: "flex", alignItems: "flex-end", gap: "6px", height: "86px", padding: "8px 16px 0" }}>
    {bars.map(bar => <div key={bar.label} style={{ flex: 1, display: "flex", flexDirection: "column", alignItems: "center", gap: "4px" }}>
      <div style={{
        width: "70%",
        height: `${16 + 50 * Math.max(0, bar.size)}px`,
        borderRadius: "3px",
        background: stepColor[bar.result],
        opacity: bar.result === "untested" ? 0.6 : 1,
      }} />
      <div style={{ fontSize: "11px", color: "#c3c8ce" }}>{bar.label}</div>
    </div>)}
  </div>;
}

function headline(tune: OverclockTune): string {
  if (tune.running) return t("overclock.statusRunning");
  switch (tune.status) {
    case "passed": return t("overclock.statusPassed");
    case "failed": return t("overclock.statusFailed");
    case "cancelled": return t("overclock.statusCancelled");
    case "interrupted": return t("overclock.statusInterrupted");
    default: return t("overclock.statusIdle");
  }
}

export function OverclockTuning() {
  const [tune, setTune] = useState<OverclockTune | null>(null);
  const [busy, setBusy] = useState(false);

  const act = useCallback(async (action: Parameters<typeof overclockTune>[0]) => {
    setBusy(true);
    try {
      setTune(await overclockTune(action));
    } catch (error) {
      toaster.toast({ title: t("overclock.error"), body: String(error) });
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    void act("get");
  }, [act]);
  useEffect(() => {
    if (!tune?.running) return;
    const timer = window.setInterval(() => { void overclockTune("get").then(setTune).catch(() => undefined); }, 2000);
    return () => window.clearInterval(timer);
  }, [tune?.running]);

  if (!tune?.offered) return null;
  const tuned = tune.result !== null || tune.gpu.some(step => step.result === "fail");
  const gain = gainText(tune);
  const clocks = clockBars(tune);
  const voltages = voltageBars(tune);
  const confirm = (title: string, description: string, action: "start" | "reset") => showArmadaModal(<ArmadaConfirmModal
    title={title}
    description={description}
    confirmText={title}
    cancelText={t("common.cancel")}
    onConfirm={() => { void act(action); }}
  />);

  return <PanelSection title={t("overclock.title")}>
    {tune.fallbackAt ? <>
      <SupportingText>{t("overclock.fallback")}</SupportingText>
      <ButtonRow layout="below" onClick={() => { void act("dismiss"); }}>{t("overclock.dismiss")}</ButtonRow>
    </> : null}
    <SectionDescription>{t("overclock.description")}</SectionDescription>
    <ReadOnlyRow label={headline(tune)} description={tune.running || tune.status !== "idle" ? tune.message : undefined} />
    {tune.running ? <div style={{ padding: "0 16px 8px" }}><ProgressBar nProgress={Math.round((tune.progress || 0) * 100)} /></div> : null}
    {gain ? <ReadOnlyRow label={t("overclock.gain")} description={gain} /> : null}
    {clocks.length ? <>
      <ReadOnlyRow label={t("overclock.clock")} />
      <StepLadder bars={clocks} />
    </> : null}
    {voltages.length ? <>
      <ReadOnlyRow label={t("overclock.voltage", { mhz: tune.voltage.mhz })} />
      <StepLadder bars={voltages} />
    </> : null}
    {tune.clockLimit.result === "blocked"
      ? <ReadOnlyRow label={t("overclock.clockLimit")} description={`${tune.clockLimit.mhz} MHz`} /> : null}
    {tune.cpuBoost.available ? <ReadOnlyRow label={t("overclock.cpuBoost")} description={t(`overclock.boost.${tune.cpuBoost.result}`)} /> : null}
    {!tune.running && tune.blocked ? <SupportingText>{tune.blocked}</SupportingText> : null}
    {tune.running
      ? <ButtonRow layout="below" disabled={busy} onClick={() => { void act("cancel"); }}>{t("overclock.stop")}</ButtonRow>
      : <ButtonRow variant="primary" layout="below" disabled={busy || !!tune.blocked}
          onClick={() => confirm(tuned ? t("overclock.tuneAgain") : t("overclock.start"), t("overclock.startDescription"), "start")}>
          {tuned ? t("overclock.tuneAgain") : t("overclock.start")}
        </ButtonRow>}
    {!tune.running && tuned
      ? <ButtonRow layout="below" bottomSeparator="none" disabled={busy}
          onClick={() => confirm(t("overclock.reset"), t("overclock.resetDescription"), "reset")}>{t("overclock.reset")}</ButtonRow>
      : null}
  </PanelSection>;
}
