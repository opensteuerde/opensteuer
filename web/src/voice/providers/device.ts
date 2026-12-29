// The device itself: the app around the page, or a browser that recognises German without sending the sound away.

import { appListener, appPrepares, appSpeaker, appTalks, insideApp } from '../app';
import { browserSpeaker, installPack, onDevice, browserListener } from '../browser';
import { HERE, type Adapter } from '../provider';

export const device: Adapter = {
  id: 'device',
  name: 'Dein Gerät',
  hint: { listen: 'Empfohlen. Was du sagst, bleibt auf dem Gerät.', speak: 'Es bleibt alles auf dem Gerät.' },
  needs: 'nothing',
  can: { listen: true, speak: true, streaming: true, german: true, onDevice: true, browserEdition: true },
  receiver: () => HERE,
  consent: null,
  price: null,
  async state() {
    const app = await appTalks();
    if (app !== 'none') return { listen: app, speak: 'ready' };
    const [ears, voice] = await Promise.all([onDevice(), browserSpeaker(HERE)]);
    return { listen: ears, speak: voice ? 'ready' : 'none' };
  },
  prepare: () => (insideApp() ? appPrepares() : installPack()),
  async listener() {
    if ((await appTalks()) === 'ready') return appListener;
    return (await onDevice()) === 'ready' ? browserListener(HERE) : null;
  },
  speaker: async () => ((await appTalks()) !== 'none' ? appSpeaker : browserSpeaker(HERE)),
};
