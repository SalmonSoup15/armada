import assert from "node:assert/strict";
import test from "node:test";
import { loadModule } from "./helpers/loadModule.ts";

const element = (type: any, props: any = {}) => ({ $$typeof: "element", type, props });
const react = {
  isValidElement: (node: any) => node?.$$typeof === "element",
  cloneElement: (node: any, props: any, child?: any) => ({ ...node, props: { ...node.props, ...props, ...(child === undefined ? {} : { children: child }) } }),
};
const steamPages = () => ["system", "|", "display", "controller", "|", "friends", "|", "home"]
  .map((id) => id === "|" ? "separator" : { title: id, route: `/settings/${id}`, content: null });
const routes = (pages: any[]) => Array.from(pages, (page) => page === "separator" ? "|" : page.route.replace("/settings/", ""));

function setup(addPatch?: () => void) {
  const patches = new Map<string, (route: any) => any>();
  const module = loadModule("lib/settingsPages.tsx", { react, "@decky/api": { routerHook: {
    addPatch: addPatch || ((path: string, patch: any) => { patches.set(path, patch); }),
    removePatch: (path: string) => patches.delete(path),
  } } });
  return { ...module, patches };
}

const own = [
  { title: "Tuning", icon: null, route: "/settings/armada-profiles", content: "tuning" },
  { title: "Bottom", icon: null, route: "/settings/armada-bottomscreen", content: "bottom", visible: false },
];

// Renders function components until the page list shows, as React would.
function render(node: any): any {
  while (typeof node.type === "function") node = node.type(node.props);
  return node;
}

test("Armada's pages follow Steam's hardware pages, once, and only where supported", () => {
  const { addPages } = setup();
  const once = addPages(steamPages(), own);
  assert.deepEqual(routes(once), ["system", "|", "display", "controller", "|", "armada-profiles", "|", "friends", "|", "home"]);
  assert.equal(routes(addPages(once, own)).filter((route) => route === "armada-profiles").length, 1);
  assert.deepEqual(routes(addPages([{ route: "/settings/system" }], own)), ["system", "|", "armada-profiles"]);
  assert.deepEqual(routes(addPages(steamPages(), [own[1]])), routes(steamPages()));
});

test("the pages are added through the component Decky wraps the route in", () => {
  const { registerSettingsPages, patches } = setup();
  const memo = steamPages();
  const Navigation = "PagedSettings";
  const Settings = () => element("Page", { children: element(Navigation, { title: "Settings", pages: memo }) });
  const unregister = registerSettingsPages(() => own);
  const route = { path: "/settings", children: element((props: any) => element(Settings, props)) };
  const patched = patches.get("/settings")!(route);
  const page = render(patched.children);
  assert.equal(page.props.children.type, Navigation);
  assert.ok(routes(page.props.children.props.pages).includes("armada-profiles"));
  assert.equal(memo.length, steamPages().length, "Steam memoizes its list, so it must not be changed");
  // The same component every render, or the page would be rebuilt and lose its place.
  assert.equal(patched.children.type(patched.children.props).type, patched.children.type(patched.children.props).type);
  unregister();
  assert.equal(patches.size, 0);
  assert.ok(!routes(render(patched.children).props.children.props.pages).includes("armada-profiles"));
});

test("Steam's menu is left alone when its code is not what we expect", () => {
  const { registerSettingsPages, patches } = setup();
  registerSettingsPages(() => { throw new Error("broken"); });
  const Settings = () => element("Page", { children: element("Nav", { pages: steamPages() }) });
  const patched = patches.get("/settings")!({ children: element(Settings) });
  assert.deepEqual(routes(render(patched.children).props.children.props.pages), routes(steamPages()));
  const other = patches.get("/settings")!({ children: element(() => element("Page", { children: null })) });
  assert.equal(render(other.children).props.children, null);
  assert.deepEqual(patches.get("/settings")!({ children: undefined }), { children: undefined });
  assert.equal(typeof setup(() => { throw new Error("no router"); }).registerSettingsPages(() => own), "function");
});
