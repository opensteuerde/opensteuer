/** The start page with what the operator file says. Runs at build time and in the browser. */
import { EditionContext, type Edition } from '../edition';
import { LandingPage, questionsOf, type PublicSite } from '../landing/LandingPage';
import { operator } from './operator';

const site: PublicSite | undefined = operator.launched ? { start: `${operator.app}/start`, security: '/sicherheit/', guides: '/ratgeber/', groups: '/steuererklaerung/', years: '/steuererklaerung/nachholen/', helpers: '/ki-assistenten/', source: operator.source } : undefined;
/** The public program is the one in the browser, so its words are the right ones. */
const browser: Edition | null = site ? { device: null, reminder: null, localHelp: null, onPhone: false } : null;

export const questions = () => questionsOf({ site, edition: browser });

export function StartPage() {
  return (
    <EditionContext value={browser}>
      <LandingPage soon={!site} site={site} />
    </EditionContext>
  );
}
