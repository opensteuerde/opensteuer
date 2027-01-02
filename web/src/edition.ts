// What is different when there is no server: the browser edition (browser/main.tsx, docs/app/e5e-browser-edition.md) calculates
// and keeps the data on the device itself. Null in the program with a server.

import { createContext, useContext, type ReactNode } from 'react';

export interface Edition {
  /** The page about the data on this device, in place of the settings of a server. */
  device: ReactNode;
  /** One calm line on the overview while there is something to back up. */
  reminder: ReactNode;
  /** How a program on this computer lets the page ask it (assistant settings); shown when none answers. */
  localHelp: ReactNode;
  /** A phone or tablet runs no model, and a browser does not let an https page ask another computer at home. */
  onPhone: boolean;
  /** The program comes as an app and not as a page. */
  app?: boolean;
  /** Pictures are read on the device, by the app or by the browser. */
  photos?: Photos;
  /** Only inside the app: the calendars of the device. */
  calendars?: DeviceCalendars;
}

export interface DeviceCalendars {
  /** Asks for access the first time, so only after a tap. An Error with the text `denied` says that the person refused. */
  list: () => Promise<{ id: string; name: string; account: string }[]>;
  /** The events of a tax year as an iCalendar file in base64. */
  events: (year: number, calendars: string[]) => Promise<string>;
}

export interface Photos {
  /** Types of files that can be read besides PDF, JPG and PNG. */
  types: string[];
  /** Opens a camera that finds the sheet by itself; null if the person closes it. Undefined without such a camera. */
  scan?: () => Promise<File | null>;
  /** Which photos work and how far the reading is; nothing in the app. */
  status?: ReactNode;
}

export const EditionContext = createContext<Edition | null>(null);
export const useEdition = () => useContext(EditionContext);

export const DEVICE_PATH = '/geraet';
/** Where somebody connects an own AI assistant. */
export const CONNECT_PATH = '/verbinden';
