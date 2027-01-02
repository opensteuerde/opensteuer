// Fish Audio. The program asks it with the key of the person (speech_providers/fish.py).

import { inApp } from '../../browser/native';
import type { Adapter, Receiver } from '../provider';
import { serverListener, serverSpeaker, serverState } from '../server';

const ID = 'fish';
const NAME = 'Fish Audio';
// Voices Fish Audio itself made for German (author "Fish Official", heard on 24 December 2026). Many others there imitate real people.
// The first one is what the program takes when nothing was chosen (speech_providers/fish.py).
const VOICES = [
  { value: 'b5b77e8422b948efbf13be1e567a406c', label: 'Amelie', hint: 'Freundlich und klar' },
  { value: '164f91694aef42509dc9ba1b7f8e2c7e', label: 'Markus', hint: 'Warm und ruhig' },
  { value: '3937b44b604249f18b94913daef94043', label: 'Lena', hint: 'Klar und zügig' },
  { value: '7b7c88bf825a4ab3bca27d55c26ddf16', label: 'Leon', hint: 'Sachlich und zügig' },
];

// Read on 28 December 2026: https://docs.fish.audio/api-reference/errors
// The app links to no page that sells something (App Store Review Guidelines, 3.1.1).
const receiver = (): Receiver => ({ local: false, name: NAME, account: inApp ? undefined : 'https://fish.audio/app/developers/billing/' });

export const fish: Adapter = {
  id: ID,
  name: NAME,
  hint: {
    listen: 'Auch deine Stimme geht dann an Fish Audio. Besser hört dein Gerät zu.',
    speak: 'Eine natürlichere Stimme. Du brauchst dort einen eigenen Schlüssel und zahlst dort selbst.',
  },
  needs: 'key',
  can: { listen: true, speak: true, streaming: false, german: true, onDevice: false, browserEdition: true },
  fields: {
    key: { label: 'Dein Schlüssel von Fish Audio', hint: 'Er wird nur hier gespeichert und geht nur an Fish Audio.' },
    voice: { label: 'Eigene Stimme', hint: 'Die Kennung einer Stimme, die dir bei Fish Audio gehört.', offered: VOICES },
  },
  receiver,
  // No period is documented for the usual plans (read on 23 December 2026).
  consent: { note: 'Fish Audio sagt nicht, wie lange es das aufbewahrt. Namen und Adressen schicken wir nicht hin. Du kannst das hier jederzeit zurücknehmen.' },
  price: {
    listen: 'Zuhören: 0,06 US-Dollar für eine Stunde Ton, ab 2027 0,16 US-Dollar.',
    speak: 'Vorlesen: 15 US-Dollar für rund eine Million Buchstaben.',
    source: 'https://docs.fish.audio/developer-guide/models-pricing/pricing-and-rate-limits',
    read: '2026-12-23',
  },
  state: (status) => Promise.resolve(serverState(status, ID)),
  listener: () => Promise.resolve(serverListener(ID, receiver())),
  speaker: () => Promise.resolve(serverSpeaker(ID, receiver())),
};

/** The same service through the gateway of the host, which adds its own key; the person needs none. */
export const included: Adapter = {
  ...fish,
  id: 'included',
  name: 'Die Stimme der Beta',
  hint: { listen: 'Empfohlen. Du brauchst keinen Schlüssel. Was du sagst, geht an Fish Audio.', speak: 'Empfohlen. Du brauchst keinen Schlüssel. Der Text geht an Fish Audio.' },
  needs: 'host',
  fields: { voice: { label: '', hint: '', offered: VOICES } },
  receiver: (operator = NAME) => ({ local: false, name: operator }),
  price: null,
  state: (status) => Promise.resolve(status?.providers.included ? serverState(status, 'included') : { listen: 'none', speak: 'none' }),
  listener: (status) => Promise.resolve(serverListener('included', included.receiver(status?.providers.included?.operator))),
  speaker: (status) => Promise.resolve(serverSpeaker('included', included.receiver(status?.providers.included?.operator))),
};
