// A server that speaks the format of OpenAI, at home or elsewhere. The program asks it (speech_providers/compatible.py).

import type { Adapter, Receiver } from '../provider';
import { serverListener, serverSpeaker, serverState } from '../server';

const ID = 'compatible';

/** Only for what the page says; the program checks the address itself. */
const atHome = (host: string) => /^(localhost|127\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|\[(::1|f[cd]))/.test(host);

function receiver(address = ''): Receiver {
  const host = URL.canParse(address) ? new URL(address).hostname : address;
  return !host || atHome(host) ? { local: true } : { local: false, name: host };
}

export const compatible: Adapter = {
  id: ID,
  name: 'Eigener Sprachserver',
  hint: { listen: 'Ein Server oder Dienst, dessen Adresse du kennst.', speak: 'Ein Server oder Dienst, dessen Adresse du kennst.' },
  needs: 'address',
  can: { listen: true, speak: true, streaming: false, german: true, onDevice: false, browserEdition: true },
  fields: {
    address: { label: 'Adresse deines Sprachservers', hint: 'Er muss die Schnittstelle von OpenAI verstehen.' },
    key: { label: 'Schlüssel für deinen Sprachserver', hint: 'Nur wenn er einen verlangt.' },
    voice: { label: 'Stimme auf deinem Sprachserver', hint: 'Leer lassen geht auch.' },
  },
  receiver,
  consent: { note: 'Du kannst das hier jederzeit zurücknehmen.' },
  price: null,
  state: (status) => Promise.resolve(serverState(status, ID)),
  listener: (status) => Promise.resolve(serverListener(ID, receiver(status?.providers[ID]?.url))),
  speaker: (status) => Promise.resolve(serverSpeaker(ID, receiver(status?.providers[ID]?.url))),
};
