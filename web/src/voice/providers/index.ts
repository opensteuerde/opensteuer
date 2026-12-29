// Everybody who can listen or speak, in the order they are offered (docs/app/e5h-voice.md, "Adding a provider").

import type { Adapter } from '../provider';
import { browser } from './browser';
import { compatible } from './compatible';
import { device } from './device';
import { fish, included } from './fish';

/** The one that needs no choice and steps in for the others. */
export const DEVICE = device;
export const ADAPTERS: readonly Adapter[] = [device, compatible, browser, fish, included];
