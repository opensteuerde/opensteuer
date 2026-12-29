// The calendars of the device inside the app (native/App/Features/Calendars.swift). The app hands over the events as an iCalendar
// file, so they go the same way as a file somebody picks, and nothing else has to know where they came from.

import type { DeviceCalendars } from '../edition';
import { native, toBase64 } from './native';

const ask = (request: object) => native.ask('calendar', new TextEncoder().encode(JSON.stringify(request)));

export const deviceCalendars: DeviceCalendars = {
  list: async () => JSON.parse(new TextDecoder().decode(await ask({ do: 'list' }))) as Awaited<ReturnType<DeviceCalendars['list']>>,
  events: async (year, calendars) => toBase64(await ask({ do: 'events', year, calendars })),
};
