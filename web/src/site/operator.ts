/** Who runs the public site. Comes from a file at build time, so that a fork never publishes under somebody else's name. */
export type Operator = { name: string; owner: string; street: string; city: string; country: string; email: string; url: string };

declare const __OPERATOR__: Operator;
export const operator: Operator = __OPERATOR__;
