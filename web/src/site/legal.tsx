/** Imprint and privacy notice of the public site. The privacy notice describes docs/product/public-site.md; change both together. */
import type { ReactNode } from 'react';
import { Brand } from '../components/Brand';
import { l } from '../landing/texts';
import { t } from '../texts';
import { IMPRINT, PRIVACY, SECURITY } from './info';
import { Path, Site } from './Layout';
import { operator } from './operator';

function Page({ title, here, children }: { title: string; here: string; children: ReactNode }) {
  if (operator.launched)
    return (
      <Site here={here}>
        <div className="lp-wrap lp-legal">
          <Path of={[['/', 'Start'], [here, title]]} />
          <h1>{title}</h1>
          {children}
        </div>
      </Site>
    );
  return (
    <div className="lp">
      <header className="lp-top">
        <div className="lp-header lp-wrap">
          <a href="/" className="brand" aria-label={t.appName}>
            <Brand />
          </a>
          <a href="/">{l.soon.back}</a>
        </div>
      </header>
      <main id="main" className="lp-wrap lp-legal">
        <h1>{title}</h1>
        {children}
      </main>
      <footer className="lp-footer">
        <div className="lp-wrap">
          <p>{l.footer}</p>
          <nav aria-label={l.soon.legal}>
            <a href="/impressum/">{l.soon.imprint}</a>
            <a href="/datenschutz/">{l.soon.privacy}</a>
          </nav>
        </div>
      </footer>
    </div>
  );
}

function Address({ full = false }: { full?: boolean }) {
  return (
    <p>
      {full && (
        <>
          {operator.name}
          <br />
        </>
      )}
      {operator.owner}
      <br />
      {operator.street}
      <br />
      {operator.city}
      {full && (
        <>
          <br />
          {operator.country}
        </>
      )}
    </p>
  );
}

const Mail = () => <a href={`mailto:${operator.email}`}>{operator.email}</a>;

export function Imprint() {
  return (
    <Page title={l.soon.imprint} here={IMPRINT}>
      <h2>Angaben gemäß § 5 DDG</h2>
      <Address full />
      <h2>Kontakt</h2>
      <p>
        E-Mail: <Mail />
      </p>
      <h2>Umsatzsteuer</h2>
      <p>Gemäß § 19 UStG wird keine Umsatzsteuer berechnet (Kleinunternehmerregelung).</p>
      <h2>Verantwortlich für den Inhalt nach § 18 Abs. 2 MStV</h2>
      <Address />
      <h2>Verbraucherstreitbeilegung</h2>
      <p>Wir sind nicht bereit oder verpflichtet, an Streitbeilegungsverfahren vor einer Verbraucherschlichtungsstelle teilzunehmen.</p>
      <h2>Keine Steuerberatung</h2>
      <p>opensteuer ist eine Rechenhilfe. Das Programm und diese Seite ersetzen keine Beratung durch eine Steuerberaterin, einen Steuerberater oder einen Lohnsteuerhilfeverein.</p>
    </Page>
  );
}

const Controller = () => (
  <>
    <h2>Verantwortlich</h2>
    <Address full />
    <p>
      E-Mail: <Mail />
    </p>
  </>
);

/** What the server notes and what happens to mail; the same before and after the start. */
const Visit = () => (
  <>
    <h2>Aufruf der Seite</h2>
    <p>Die Seite liegt auf unserem Server bei der Hetzner Online GmbH, Industriestr. 25, 91710 Gunzenhausen, in einem Rechenzentrum in Deutschland. Hetzner stellt uns den Server als Auftragsverarbeiter bereit.</p>
    <p>Bei jedem Aufruf speichert der Server deine IP-Adresse, den Zeitpunkt, die aufgerufene Adresse, den Antwortcode, die Datenmenge, die Browserkennung und die Seite, von der du kommst. Diese Protokolle löschen wir nach spätestens fünf Wochen, Fehlerprotokolle nach spätestens elf Wochen. Wir brauchen sie, um Störungen zu beheben und Angriffe abzuwehren. Rechtsgrundlage ist unser berechtigtes Interesse an einem sicheren Betrieb (Art. 6 Abs. 1 lit. f DSGVO).</p>
    <p>Schriften und Bilder kommen von unserem eigenen Server. Beim Laden der Seite fragt dein Browser keine fremden Server an.</p>
    <h2>Schutz vor Angriffen</h2>
    <p>Die Software CrowdSec wertet die Zugriffe auf unserem Server aus. Erkennt sie einen Angriff, sperrt sie die IP-Adresse für einige Stunden und meldet sie mit Zeitpunkt und Art des Angriffs an die CrowdSec SAS in Frankreich. Bei einem normalen Besuch wird nichts gemeldet. Rechtsgrundlage ist auch hier unser berechtigtes Interesse an einem sicheren Betrieb (Art. 6 Abs. 1 lit. f DSGVO).</p>
  </>
);

const Rights = () => (
  <>
    <h2>Wenn du uns schreibst</h2>
    <p>Schickst du uns eine E-Mail, verarbeiten wir deine Adresse und deine Nachricht, um dir zu antworten. Wir löschen sie, wenn die Sache erledigt ist und keine gesetzliche Aufbewahrungspflicht besteht. Rechtsgrundlage ist Art. 6 Abs. 1 lit. f DSGVO.</p>
    <p>Bitte schick uns keine Steuerunterlagen.</p>
    <h2>Deine Rechte</h2>
    <p>Du kannst Auskunft über deine Daten verlangen und sie berichtigen, löschen, einschränken oder dir herausgeben lassen (Art. 15 bis 18 und 20 DSGVO). Einer Verarbeitung, die auf unserem berechtigten Interesse beruht, kannst du aus Gründen widersprechen, die sich aus deiner besonderen Situation ergeben (Art. 21 DSGVO). Eine E-Mail an uns genügt.</p>
    <p>Du kannst dich außerdem bei einer Datenschutzaufsicht beschweren. Für uns zuständig ist der Landesbeauftragte für den Datenschutz und die Informationsfreiheit Baden-Württemberg.</p>
  </>
);

const site = operator.url.replace('https://', '');

export function Privacy() {
  return operator.launched ? <PrivacyNow /> : <PrivacyBefore />;
}

function PrivacyBefore() {
  return (
    <Page title={l.soon.privacy} here={PRIVACY}>
      <p>Diese Hinweise gelten für die Website {site}. Du kannst dich hier nicht anmelden und nichts eingeben. Cookies setzen wir nicht, und wir messen auch nicht, wer die Seite besucht.</p>
      <Controller />
      <Visit />
      <Rights />
      <p>Stand: Dezember 2026</p>
    </Page>
  );
}

/** Describes docs/PRIVACY.md and docs/app/e6-native-app.md. */
function PrivacyNow() {
  const program = (operator.app as string).replace('https://', '');
  return (
    <Page title={l.soon.privacy} here={PRIVACY}>
      <p>
        Diese Hinweise gelten für die Website {site}, für das Programm im Browser unter {program} und für die App für iPhone, iPad und Mac. Einfacher erklärt steht das Wichtigste unter <a href={SECURITY}>So schützen wir deine Daten</a>.
      </p>
      <h2>Das Wichtigste</h2>
      <p>Was du in opensteuer einträgst, bleibt auf deinem Gerät. Wir bekommen es nicht. Du brauchst kein Konto, und es gibt keine Werbung, keine Besucherzählung und keine Fehlerberichte an uns.{' '}
        {operator.testers ? 'Cookies gibt es nur für eingeladene Tester, die sich anmelden.' : 'Cookies setzen wir nicht.'}</p>
      <Controller />
      <h2>Website und Programm im Browser</h2>
      <p>Was hier steht, gilt für den Aufruf der Website und für das Herunterladen des Programms.</p>
      <Visit />
      <h2>Deine Angaben im Programm</h2>
      <p>Das Programm läuft in deinem Browser und speichert deine Angaben in dessen Speicher (IndexedDB). Dort liegen auch die Programmdateien, damit es ohne Internet startet. Beides ist nötig, damit das Programm funktioniert (§ 25 Abs. 2 Nr. 2 TDDDG). Löschen kannst du alles im Programm oder in deinem Browser.</p>
      <p>Belege liest das Programm auf deinem Gerät. Eine Sicherung speicherst du selbst als Datei, auf Wunsch mit Passwort. Wir erhalten davon keine Kopie.</p>
      <h2>Sprachmodell und Sprachdienst</h2>
      <p>Die eingebaute Hilfe Batzi antwortet ohne Internet. Du kannst ihr ein Sprachmodell oder einen Sprachdienst geben. Dann schickt dein Gerät deine Fragen oder deine Aufnahme direkt an den Anbieter, den du ausgewählt hast.</p>
      <p>Angaben aus deinem Steuerfall gehen erst nach deiner Zustimmung mit. Namen, Adressen und Nummern werden vorher ersetzt. Für Religion, Gesundheit, Gewerkschaft und Parteien fragt das Programm noch einmal extra. Du kannst alles jederzeit wieder ausschalten. Was der Anbieter damit macht, steht in seinen eigenen Hinweisen.</p>
      <p>Benutzt du die Spracherkennung deines Browsers, kann die Aufnahme an dessen Hersteller gehen. Das Programm weist dich vorher darauf hin.</p>
      {operator.testers && (
        <>
          <h2>Eingeladene Tester</h2>
          <p>Einige Leute testen auf Einladung unsere KI. Nur sie haben ein Konto. Dafür speichern wir Name, E-Mail-Adresse und Anmeldedaten, bis der Test endet oder du uns bittest, das Konto zu löschen. Nach der Anmeldung merkt sich ein Cookie für höchstens zwölf Stunden, dass du angemeldet bist.</p>
          <p>
            Deine Fragen gehen über unseren Server weiter an {operator.testers.model}, Aufnahmen und Vorlesetexte an {operator.testers.speech}. Das passiert erst, wenn du zustimmst. Unser Server leitet sie weiter und speichert sie nicht. Er zählt nur, wie viel du am Tag nutzt, und was alle zusammen kosten.
          </p>
          <p>Rechtsgrundlage ist deine Einwilligung, auch für die Übermittlung in die USA (Art. 6 Abs. 1 lit. a, Art. 9 Abs. 2 lit. a und Art. 49 Abs. 1 lit. a DSGVO). Dort haben Behörden unter Umständen leichter Zugriff als in der EU. Du kannst die KI jederzeit im Programm ausschalten.</p>
        </>
      )}
      <h2>App für iPhone, iPad und Mac</h2>
      <p>In der App liegen deine Angaben in Dateien auf dem Gerät. Sie gehören zur Sicherung deines Geräts, also je nach Einstellung auch zur iCloud-Sicherung von Apple. Wir erhalten nichts davon.</p>
      <p>Auf Kamera, Mikrofon und Kalender greift die App erst zu, wenn du die passende Funktion benutzt und es erlaubst. Texte auf Fotos und gesprochene Sprache erkennt das Gerät selbst. Für ein Sprachmodell eines Anbieters gilt dasselbe wie im Browser.</p>
      <h2>Eigener KI-Assistent</h2>
      <p>Auf dem eigenen Computer kannst du opensteuer mit einem KI-Assistenten verbinden. Der Assistent liest dann deine Angaben, und sein Anbieter bekommt sie. Das richtest du selbst ein, und du kannst die Verbindung dort wieder entfernen.</p>
      <Rights />
      <p>Stand: Januar 2027</p>
    </Page>
  );
}

export function Missing() {
  return (
    <Page title={l.soon.missing} here="">
      <p>
        <a href="/">{l.soon.back}</a>
      </p>
    </Page>
  );
}
