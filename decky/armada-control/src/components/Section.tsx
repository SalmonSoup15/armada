import { PanelSection as QuickAccessSection } from "@decky/ui";
import type { ReactNode } from "react";
import { useWidePage } from "./WidePage";

// Steam's Settings pages use these class names themselves, so Steam styles the section.
export function PanelSection({ title, children }: { title?: string; children?: ReactNode }) {
  if (!useWidePage()) return <QuickAccessSection title={title}>{children}</QuickAccessSection>;
  return <div className="DialogControlsSection">
    {title ? <div className="DialogControlsSectionHeader" role="heading" aria-level={2}>{title}</div> : null}
    {children}
  </div>;
}
