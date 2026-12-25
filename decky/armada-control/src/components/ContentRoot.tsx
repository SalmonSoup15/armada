import { useEffect, useState } from "react";
import { Content } from "../Content";
import { SETTINGS_CLOSED } from "./SettingsPageFrame";

// Decky keeps the panel mounted, so it is rebuilt after the same settings were open in Steam's Settings.
export function ContentRoot() {
  const [visit, setVisit] = useState(0);
  useEffect(() => {
    const closed = () => setVisit((current) => current + 1);
    window.addEventListener(SETTINGS_CLOSED, closed);
    return () => window.removeEventListener(SETTINGS_CLOSED, closed);
  }, []);
  return <Content key={visit} />;
}
