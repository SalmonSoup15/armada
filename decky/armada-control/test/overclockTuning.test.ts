import assert from "node:assert/strict";
import test from "node:test";
import { loadModule } from "./helpers/loadModule.ts";

const { barSummary, clockBars, gainText, voltageBars } = loadModule("components/OverclockTuning.tsx", {
  "@decky/api": {}, "@decky/ui": {}, react: {}, "react/jsx-runtime": {}, "../backend": {}, "./modalFocusView": {},
  "./ArmadaModalRoot": {}, "./widgets": {}, "../i18n": { t: (key: string) => key },
}, {});

const tune = (extra: Record<string, unknown> = {}) => ({
  running: false, status: "passed", stockGpuMhz: 680,
  gpu: [{ mhz: 692, result: "pass" }, { mhz: 719, result: "blocked" }],
  clockLimit: { mhz: 692, result: "blocked" },
  voltage: { available: true, mhz: 692, stockLevel: 224, steps: [{ level: 192, result: "pass" }, { level: 144, result: "fail" }] },
  gain: { gpu: 1.84, cpu: null }, ...extra,
});

test("a capped chip shows its voltage steps, not the clocks it cannot reach", () => {
  assert.equal(clockBars(tune()).length, 0);
  assert.equal(barSummary(voltageBars(tune())), "overclock.stock -  -1 +  -2 x");
});

test("a chip past the limit shows its clocks once the check is done", () => {
  const open = { clockLimit: { mhz: 692, result: "open" } };
  assert.equal(barSummary(clockBars(tune(open))), "680 -  692 +  719 x");
  assert.equal(clockBars(tune({ running: true, clockLimit: { mhz: 692, result: "untested" } })).length, 0);
});

test("the gain is shown only for a finished run", () => {
  assert.equal(gainText(tune()), "GPU +1.8%");
  assert.equal(gainText(tune({ gain: { gpu: -0.4, cpu: 4.8 } })), "GPU -0.4%  ·  CPU +4.8%");
  assert.equal(gainText(tune({ status: "failed" })), "");
  assert.equal(gainText(tune({ gain: null })), "");
});
