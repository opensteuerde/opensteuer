// One assistant for the whole app: the pages say what is on screen, the shell opens the panel.

import { createContext, useContext, useEffect } from 'react';

export interface About {
  /** Key of the question on screen. */
  questionKey?: string;
  /** Engine node of a "Why?" page. */
  node?: string;
}

interface Help {
  open: () => void;
  setAbout: (about: About) => void;
}

export const HelpContext = createContext<Help>({ open: () => {}, setAbout: () => {} });

export const useHelp = () => useContext(HelpContext);

/** Tells the assistant what the user is looking at. */
export function useHelpAbout({ questionKey, node }: About): void {
  const { setAbout } = useHelp();
  useEffect(() => {
    setAbout({ questionKey, node });
    return () => setAbout({});
  }, [setAbout, questionKey, node]);
}
