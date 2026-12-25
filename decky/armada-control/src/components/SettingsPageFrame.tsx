import { NavEntryPositionPreferences } from "@decky/ui";
import { useLayoutEffect, useRef } from "react";
import type { ReactNode, RefObject } from "react";
import { t } from "../i18n";
import { registerModalFocusScope } from "../lib/modalFocus";
import { SteamNavigation } from "./SteamNavigation";
import type { NavigationHandle } from "./SteamNavigation";
import { WidePage } from "./WidePage";

export const SETTINGS_CLOSED = "armada-settings-closed";

// One of Armada Control's tabs as a page of Steam's own Settings.
export function SettingsPageFrame({ rootRef, onBack, children }: {
  rootRef: RefObject<HTMLDivElement | null>;
  onBack?: (() => void) | null;
  children: ReactNode;
}) {
  const navigation = useRef<NavigationHandle>(null);
  useLayoutEffect(() => {
    if (!rootRef.current) return;
    const scope = registerModalFocusScope(rootRef.current, () => navigation.current?.TakeFocus() || false, () => navigation.current?.BFocusWithin() || false);
    return () => {
      scope.dispose();
      window.dispatchEvent(new Event(SETTINGS_CLOSED));
    };
  }, [rootRef]);
  return <WidePage.Provider value={true}>
    <SteamNavigation
      ref={rootRef}
      navRef={navigation}
      className="armada-control-tabs armada-control-tab-content armada-settings-page"
      flow-children="column"
      navEntryPreferPosition={NavEntryPositionPreferences.FIRST}
      noFocusRing
      onCancelActionDescription={onBack ? t("gameLibrary.back") : undefined}
      onCancelButton={onBack ? (event) => {
        if (event.defaultPrevented) return;
        event.preventDefault();
        event.stopPropagation();
        onBack();
      } : undefined}
    >
      {children}
    </SteamNavigation>
  </WidePage.Provider>;
}
