// A browser that sends the sound to its maker, or reads aloud with a voice of its maker.

import { insideApp } from '../app';
import { browserListener, browserListens, browserSpeaker } from '../browser';
import type { Adapter, Receiver } from '../provider';

/** Who gets the sound when the browser does not keep it on the device. */
export function makerOf(agent = navigator.userAgent): string {
  if (/Edg\//.test(agent)) return 'Microsoft';
  if (/Chrome|Chromium|CriOS/.test(agent)) return 'Google';
  if (/Safari/.test(agent)) return 'Apple';
  return 'den Hersteller deines Browsers';
}

const receiver = (): Receiver => ({ local: false, name: makerOf() });

export const browser: Adapter = {
  id: 'browser',
  name: 'Dein Browser',
  hint: { listen: () => `Was du sagst, geht an ${makerOf()}.`, speak: () => `Was Batzi vorliest, geht an ${makerOf()}.` },
  needs: 'nothing',
  can: { listen: true, speak: true, streaming: true, german: true, onDevice: false, browserEdition: true },
  receiver,
  consent: { note: 'Du kannst das hier jederzeit zurücknehmen.' },
  price: null,
  // The app promises that nothing said aloud leaves the device, and its web view would send it to Apple.
  state: async () => (insideApp() ? { listen: 'none', speak: 'none' } : { listen: browserListens() ? 'ready' : 'none', speak: (await browserSpeaker(receiver())) ? 'ready' : 'none' }),
  listener: () => Promise.resolve(browserListens() ? browserListener(receiver()) : null),
  speaker: () => browserSpeaker(receiver()),
};
