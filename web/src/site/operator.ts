/** Who runs the public site. Comes from a file at build time, so that a fork never publishes under somebody else's name. */
export type Operator = {
  name: string;
  owner: string;
  street: string;
  city: string;
  country: string;
  email: string;
  url: string;
  /** Whether anybody can use the program already. Until then the site only says that it is coming. */
  launched?: boolean;
  /** Invited testers sign in at the program and use a language model and a voice through the server of the operator: who gets their questions. */
  testers?: { model: string; speech: string };
  /** Where the program runs in the browser; required once it is launched. */
  app?: string;
  /** Repository with the source code and the page in the App Store. Without them the site does not mention either. */
  source?: string;
  store?: string;
};

declare const __OPERATOR__: Operator;
export const operator: Operator = __OPERATOR__;
