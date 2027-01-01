import { useEdition } from '../edition';
import type { EditionName } from './texts';

export function useEditionName(): EditionName {
  const edition = useEdition();
  return !edition ? 'server' : edition.app ? 'app' : 'browser';
}
