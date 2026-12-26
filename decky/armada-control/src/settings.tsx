import { getBottomScreenOptions, getStartupConfig } from "./backend";
import { Content, type PageId } from "./Content";
import { t, type TranslationKey } from "./i18n";
import { tabIcons } from "./icons";
import { registerSettingsPages } from "./lib/settingsPages";

const PAGES: [PageId, TranslationKey, keyof typeof tabIcons][] = [
  ["Profiles", "steamSettings.performance", "Performance"],
  ["Compatibility", "navigation.games", "Compatibility"],
  ["Controller", "steamSettings.controls", "Controller"],
  ["RGB", "steamSettings.lighting", "RGB"],
  ["BottomScreen", "settings.bottomScreen", "BottomScreen"],
  ["Settings", "steamSettings.system", "DeviceSettings"],
];

// Armada Control's tabs in Steam's Settings menu, beside Display and Power.
export function registerArmadaSettings(): () => void {
  const supported: Partial<Record<PageId, boolean>> = { RGB: false, BottomScreen: false };
  getStartupConfig().then((config) => { supported.RGB = !!config.rgbSupported; }).catch(() => {});
  getBottomScreenOptions().then((options) => { supported.BottomScreen = options.supported; }).catch(() => {});
  return registerSettingsPages(() => PAGES.map(([id, title, icon]) => ({
    title: t(title),
    icon: tabIcons[icon],
    route: `/settings/armada-${id.toLowerCase()}`,
    content: <Content key={id} page={id} />,
    visible: supported[id] !== false,
  })));
}
