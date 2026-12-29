// The way to the API. With a server it is HTTP; in the browser edition a worker answers (browser/client.ts). No
// screen needs to know which one it is.

type Transport = (path: string, init?: RequestInit) => Promise<Response>;

let transport: Transport = (path, init) => (init ? fetch(`/api${path}`, init) : fetch(`/api${path}`));

export function setTransport(other: Transport) {
  transport = other;
}

/** One request to the API, `path` without `/api`. */
export const request: Transport = (path, init) => transport(path, init);
