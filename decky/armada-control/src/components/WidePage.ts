import { createContext, useContext } from "react";

// Steam's Settings pages have room for a control beside its label; the Quick Access Menu does not.
export const WidePage = createContext(false);
export const useWidePage = () => useContext(WidePage);
