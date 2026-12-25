import { routerHook } from "@decky/api";
import { cloneElement, isValidElement } from "react";
import type { ComponentType, ReactElement, ReactNode } from "react";

export interface SettingsPage {
  title: string;
  icon: ReactNode;
  route: string;
  content: ReactNode;
  visible?: boolean;
}

type Entry = SettingsPage | "separator";
type Element = ReactElement<any, any>;

const ROUTE = "/settings";
const MAX_DEPTH = 6;

function isPageList(value: unknown): value is Entry[] {
  return Array.isArray(value) && value.some((page) => typeof page?.route === "string" && page.route.startsWith(`${ROUTE}/`));
}

// After Steam's hardware pages (Display, Power, Controller...), where the same kind of setting lives.
export function addPages(steam: Entry[], ours: SettingsPage[]): Entry[] {
  const pages = steam.filter((page) => page === "separator" || !ours.some((own) => own.route === page.route));
  const visible = ours.filter((page) => page.visible !== false);
  if (!visible.length) return pages;
  const gaps = pages.flatMap((page, index) => page === "separator" ? [index] : []);
  const at = gaps.length > 1 ? gaps[1] : pages.length;
  return [...pages.slice(0, at), "separator", ...visible, ...pages.slice(at)];
}

function addToTree(node: any, ours: () => SettingsPage[], depth = 0): any {
  if (!isValidElement(node) || depth > MAX_DEPTH) return node;
  const { props } = node as Element;
  if (isPageList(props.pages)) return cloneElement(node as Element, { pages: addPages(props.pages, ours()) });
  if (isValidElement(props.children)) {
    const child = addToTree(props.children, ours, depth + 1);
    return child === props.children ? node : cloneElement(node as Element, undefined, child);
  }
  return node;
}

// Steam's Settings page is internal and unversioned: if its page list is not found, Steam's own
// menu shows unchanged.
export function registerSettingsPages(ours: () => SettingsPage[]): () => void {
  let active = true;
  const hosts = new WeakMap<object, ComponentType<any>>();
  const host = (inner: any, depth: number): any => {
    if (typeof inner !== "function" || inner.prototype?.isReactComponent) return inner;
    const known = hosts.get(inner);
    if (known) return known;
    const Host = (props: any) => {
      const out = inner(props);
      if (!active) return out;
      try {
        const added = addToTree(out, ours);
        if (added !== out || depth <= 0 || !isValidElement(out)) return added;
        // Decky renders the real page from a component of its own.
        const type = host((out as Element).type, depth - 1);
        return type === (out as Element).type ? out : { ...(out as Element), type };
      } catch {
        return out;
      }
    };
    hosts.set(inner, Host);
    return Host;
  };
  const patch = (route: any) => {
    const child = route?.children;
    if (!active || !isValidElement(child)) return route;
    return { ...route, children: { ...(child as Element), type: host((child as Element).type, 2) } };
  };
  try {
    routerHook.addPatch(ROUTE, patch);
  } catch {
    return () => {};
  }
  return () => {
    active = false;
    routerHook.removePatch(ROUTE, patch);
  };
}
