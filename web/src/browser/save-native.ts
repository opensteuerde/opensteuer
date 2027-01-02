// Saving a file inside the app: the share sheet on a phone, a save dialog on a Mac. And printing, which a web view leaves to the app.

import { native, withHeader } from './native';

/** Where the last press was: on an iPad the share sheet points at that button. */
let pressed: Element | null = null;
addEventListener('click', ({ target }) => (pressed = target instanceof Element ? target.closest('button, a, label') : null), { capture: true, passive: true });

/** False if the person closed the sheet without choosing anything. */
export async function saveInApp(content: Blob, name: string): Promise<boolean> {
  const place = pressed?.isConnected ? pressed.getBoundingClientRect() : undefined;
  const at = place && [place.x, place.y, place.width, place.height];
  const done = await native.ask('save', withHeader({ name, at }, new Uint8Array(await content.arrayBuffer())));
  return done[0] === 1;
}

export function printInApp(): void {
  window.print = () => void native.ask('print', new Uint8Array()).catch(() => undefined);
}
