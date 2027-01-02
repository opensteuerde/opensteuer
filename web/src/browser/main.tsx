// Entry of the browser edition: static files only. The same app as with a server; a worker answers its requests.

import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router';
import { App } from '../App';
import { Crash } from '../components/Crash';
import { DisclaimerGate } from '../disclaimer/Disclaimer';
import { setSaving } from '../components/SaveFile';
import { EditionContext, type Edition } from '../edition';
import { setTransport } from '../transport';
import { feelTaps } from '../haptics';
import { IntroGate } from '../intro/IntroGate';
import { queryDefaults } from '../queries';
import { trackInputModality } from '../ui';
import '../app.css';
import { BootGate } from './BootGate';
import { deviceCalendars } from './calendars';
import { deviceRequest, startDevice } from './client';
import { DevicePage } from './DevicePage';
import { connectDeviceModel } from './device-model';
import { dressForApp } from './dress';
import { isPhone, LocalHelp } from './LocalHelp';
import { inApp, native } from './native';
import { registerOffline } from './offline';
import { takeOrders } from './orders';
import { PICTURES, scan } from './photos';
import { PictureStatus } from './PictureStatus';
import { Reminder } from './Reminder';
import { printInApp, saveInApp } from './save-native';
import { speakForApp } from './texts-app';

const edition: Edition = { device: <DevicePage />, reminder: <Reminder />, localHelp: <LocalHelp />, onPhone: !inApp && isPhone(), app: inApp, photos: inApp ? undefined : { types: [], status: <PictureStatus /> } };

/** Inside the app: its own words, its own way to save a file, photos and the model of the device (docs/app/e6-native-app.md). */
async function moveIntoApp() {
  speakForApp();
  dressForApp();
  setSaving(saveInApp);
  printInApp();
  connectDeviceModel((request, signal) => native.call('device-model', request, signal));
  edition.calendars = deviceCalendars;
  const can = await native.available();
  if (can.ocr) edition.photos = { types: PICTURES, scan: can.scan ? scan : undefined };
}

async function main() {
  if (inApp) await moveIntoApp();
  // First, because a new version of the program starts with a fresh page.
  else await registerOffline();
  trackInputModality();
  feelTaps();
  setTransport(deviceRequest);
  await startDevice();
  // Answers come from this device: being offline is no reason to wait.
  const always = { networkMode: 'always' } as const;
  const client = new QueryClient({ defaultOptions: { queries: { ...queryDefaults, ...always }, mutations: always } });
  createRoot(document.getElementById('root') as HTMLElement).render(
    <StrictMode>
      <Crash>
        <QueryClientProvider client={client}>
          <BrowserRouter basename={import.meta.env.BASE_URL}>
            <EditionContext value={edition}>
              <BootGate>
                <IntroGate>
                  <DisclaimerGate>
                    <App />
                  </DisclaimerGate>
                </IntroGate>
              </BootGate>
            </EditionContext>
          </BrowserRouter>
        </QueryClientProvider>
      </Crash>
    </StrictMode>,
  );
  if (inApp) takeOrders();
}

void main();
