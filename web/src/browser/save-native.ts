// Saving a file inside the app: the share sheet on a phone, a save dialog on a Mac.

import { native, withHeader } from './native';

/** False if the person closed the sheet without choosing anything. */
export async function saveInApp(content: Blob, name: string): Promise<boolean> {
  const done = await native.ask('save', withHeader({ name }, new Uint8Array(await content.arrayBuffer())));
  return done[0] === 1;
}
