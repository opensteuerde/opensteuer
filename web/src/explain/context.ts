import { createContext, useContext } from 'react';
import type { Term } from './api';

interface Explain {
  terms: Term[];
  open: (id: string) => void;
}

/** Without explanations (landing page, still loading, not reachable) every text stays plain. */
export const ExplainContext = createContext<Explain>({ terms: [], open: () => {} });

export const useExplain = () => useContext(ExplainContext);
