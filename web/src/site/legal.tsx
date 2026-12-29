/** Imprint and privacy notice of the public site. The privacy notice describes docs/product/public-site.md; change both together. */
import type { ReactNode } from 'react';
import { Brand } from '../components/Brand';
import { l } from '../landing/texts';
import { t } from '../texts';
import { operator } from './operator';

function Page({ title, children }: { title: string; children: ReactNode }) {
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
    <Page title={l.soon.imprint}>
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

export function Privacy() {
  return (
    <Page title={l.soon.privacy}>
      <p>Diese Hinweise gelten für die Website {operator.url.replace('https://', '')}. Du kannst dich hier nicht anmelden und nichts eingeben. Cookies setzen wir nicht, und wir messen auch nicht, wer die Seite besucht.</p>
      <h2>Verantwortlich</h2>
      <Address full />
      <p>
        E-Mail: <Mail />
      </p>
      <h2>Aufruf der Seite</h2>
      <p>Die Seite liegt auf unserem Server bei der Hetzner Online GmbH, Industriestr. 25, 91710 Gunzenhausen, in einem Rechenzentrum in Deutschland. Hetzner stellt uns den Server als Auftragsverarbeiter bereit.</p>
      <p>Bei jedem Aufruf speichert der Server deine IP-Adresse, den Zeitpunkt, die aufgerufene Adresse, den Antwortcode, die Datenmenge, die Browserkennung und die Seite, von der du kommst. Diese Protokolle löschen wir nach spätestens fünf Wochen, Fehlerprotokolle nach spätestens elf Wochen. Wir brauchen sie, um Störungen zu beheben und Angriffe abzuwehren. Rechtsgrundlage ist unser berechtigtes Interesse an einem sicheren Betrieb (Art. 6 Abs. 1 lit. f DSGVO).</p>
      <p>Schriften und Bilder kommen von unserem eigenen Server. Beim Laden der Seite fragt dein Browser keine fremden Server an.</p>
      <h2>Schutz vor Angriffen</h2>
      <p>Die Software CrowdSec wertet die Zugriffe auf unserem Server aus. Erkennt sie einen Angriff, sperrt sie die IP-Adresse für einige Stunden und meldet sie mit Zeitpunkt und Art des Angriffs an die CrowdSec SAS in Frankreich. Bei einem normalen Besuch wird nichts gemeldet. Rechtsgrundlage ist auch hier unser berechtigtes Interesse an einem sicheren Betrieb (Art. 6 Abs. 1 lit. f DSGVO).</p>
      <h2>Wenn du uns schreibst</h2>
      <p>Schickst du uns eine E-Mail, verarbeiten wir deine Adresse und deine Nachricht, um dir zu antworten. Wir löschen sie, wenn die Sache erledigt ist und keine gesetzliche Aufbewahrungspflicht besteht. Rechtsgrundlage ist Art. 6 Abs. 1 lit. f DSGVO.</p>
      <p>Bitte schick uns keine Steuerunterlagen.</p>
      <h2>Deine Rechte</h2>
      <p>Du kannst Auskunft über deine Daten verlangen und sie berichtigen, löschen, einschränken oder dir herausgeben lassen (Art. 15 bis 18 und 20 DSGVO). Einer Verarbeitung, die auf unserem berechtigten Interesse beruht, kannst du aus Gründen widersprechen, die sich aus deiner besonderen Situation ergeben (Art. 21 DSGVO). Eine E-Mail an uns genügt.</p>
      <p>Du kannst dich außerdem bei einer Datenschutzaufsicht beschweren. Für uns zuständig ist der Landesbeauftragte für den Datenschutz und die Informationsfreiheit Baden-Württemberg.</p>
      <p>Stand: Dezember 2026</p>
    </Page>
  );
}

export function Missing() {
  return (
    <Page title={l.soon.missing}>
      <p>
        <a href="/">{l.soon.back}</a>
      </p>
    </Page>
  );
}
