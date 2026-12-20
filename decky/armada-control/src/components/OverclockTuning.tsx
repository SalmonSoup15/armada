import { toaster } from "@decky/api";
import { PanelSection, ProgressBar } from "@decky/ui";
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
  untested: "#3a404b",
  stock: "#8b929a",
};

export function stepSummary(steps: OverclockStep[]): string {
  return steps.map(step => `${step.mhz} ${step.result === "pass" ? "+" : step.result === "fail" ? "x" : "-"}`).join("  ");
}

// The GPU ladder: one bar per step above stock, green when it passed, red when it failed.
function StepLadder({ tune }: { tune: OverclockTune }) {
  const steps = [{ mhz: tune.stockGpuMhz, result: "stock" as const }, ...tune.gpu];
  const top = Math.max(...steps.map(step => step.mhz), 1);
  const floor = tune.stockGpuMhz * 0.9;
  return <div className="armada-oc-ladder" role="img" aria-label={stepSummary(tune.gpu)}
    style={{ display: "flex", alignItems: "flex-end", gap: "6px", height: "86px", padding: "8px 16px 0" }}>
    {steps.map(step => <div key={step.mhz} style={{ flex: 1, display: "flex", flexDirection: "column", alignItems: "center", gap: "4px" }}>
      <div style={{
        width: "70%",
        height: `${20 + 46 * Math.max(0, step.mhz - floor) / Math.max(1, top - floor)}px`,
        borderRadius: "3px",
        background: stepColor[step.result],
        opacity: step.result === "untested" ? 0.6 : 1,
      }} />
      <div style={{ fontSize: "11px", color: "#c3c8ce" }}>{step.mhz}</div>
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
    {tune.gpu.length ? <StepLadder tune={tune} /> : null}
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
