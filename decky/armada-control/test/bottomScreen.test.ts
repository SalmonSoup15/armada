import assert from "node:assert/strict";
import test from "node:test";
import { elements } from "./helpers/elements.ts";
import { loadModule } from "./helpers/loadModule.ts";

function setup(config: any = {}) {
  const calls: any[] = [];
  let options: any = {
    supported: true,
    preferences: { dimSeconds: 0, startPage: 0, clock24: false, fahrenheit: false, autoKeyboard: true },
    corners: { topLeft: { label: "Select", source: "Select" }, bottomRight: { label: "Back", source: "QuickAccess" } },
    actions: { Select: "View", QuickAccess: "Quick Access", None: "Nothing" },
    mapping: { topLeft: "Select", bottomRight: "QuickAccess" },
  };
  const { BottomScreen } = loadModule("tabs/BottomScreen.tsx", {
    "@decky/api": { toaster: { toast: (toast: any) => calls.push(["toast", toast.title]) } }, "@decky/ui": { PanelSection: "Section" },
    react: { useEffect: () => {} },
    "../backend": {
      setDashboardPreference: async (...args: any[]) => { calls.push(["preference", ...args]); if (args[0] === "clock24") throw new Error("no"); },
      setBottomScreenButtons: async (mapping: any) => { calls.push(["buttons", { ...mapping }]); return Object.keys(mapping).length ? mapping : { topLeft: "Select", bottomRight: "QuickAccess" }; },
    },
    "../components/widgets": { ButtonRow: "Button", SectionDescription: "Description", SelectEdit: "Select", SliderEdit: "Slider", ToggleRow: "Toggle" },
    "../hooks/useBackendState": { useBackendState: () => ({ value: options, error: "", refresh: async () => { calls.push(["refresh"]); },
      setValue: (next: any) => { options = typeof next === "function" ? next(options) : next; } }) },
    "../hooks/useDebouncedApply": { useDebouncedApply: () => () => {} },
    "../i18n": { t: (key: string) => key, translateLabel: (text: string) => text },
    "../lib/configMutation": { createConfigMutation: () => () => {}, markConfigFieldChange: () => {} },
  });
  const rows = () => {
    const tree = BottomScreen({ config: { bottomScreenSupported: true, bottomScreenEnabled: true, bottomShell: "dashboard", ...config }, setConfig: () => {} });
    return elements(tree).flatMap((node: any) => typeof node.type === "function" ? elements(node.type(node.props)) : [node]);
  };
  return { rows, calls, row: (label: string) => rows().find((row) => row.props?.label === label)!, get options() { return options; } };
}

test("the dashboard's own settings are saved from Steam", async () => {
  const app = setup();
  assert.equal(app.row("dashboard.startPage").props.options.length, 7);
  app.row("dashboard.dim").props.onChange(60);
  assert.equal(app.row("dashboard.dim").props.value, 60);
  app.row("dashboard.clock24").props.onChange(true);
  await new Promise((resolve) => setImmediate(resolve));
  assert.deepEqual(app.calls, [["preference", "dimSeconds", 60], ["preference", "clock24", true], ["toast", "dashboard.error"], ["refresh"]]);
});

test("screen buttons are remapped and reset", async () => {
  const app = setup();
  assert.equal(app.row("dashboard.topRight"), undefined, "only the buttons this device has");
  app.row("dashboard.topLeft").props.onChange("None");
  app.rows().find((row) => row.props?.children === "dashboard.resetButtons")!.props.onClick();
  await new Promise((resolve) => setImmediate(resolve));
  assert.deepEqual(app.calls, [["buttons", { topLeft: "None", bottomRight: "QuickAccess" }], ["buttons", {}]]);
  assert.equal(app.options.mapping.topLeft, "Select");
});

test("dashboard settings hide while Plasma has the screen, and all of it without one", () => {
  assert.equal(setup({ bottomShell: "plasma" }).row("dashboard.dim"), undefined);
  assert.ok(setup({ bottomShell: "plasma" }).row("dashboard.topLeft"));
  assert.equal(setup({ bottomScreenSupported: false }).rows().length, 0);
});
