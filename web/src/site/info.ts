/** The pages about the program itself. They only say what is true today (docs/PRIVACY.md, docs/app/e9-assistants.md). */
import type { Block, Page } from './guide-types';
import type { Operator } from './operator';

const when = <T>(condition: unknown, ...items: T[]): T[] => (condition ? items : []);

export const SECURITY = '/sicherheit/';
export const APPS = '/apps/';
export const ASSISTANTS = '/ki-assistenten/';
export const OPEN_SOURCE = '/open-source/';
export const HELP = '/hilfe/';
export const GUIDES = '/ratgeber/';
export const IMPRINT = '/impressum/';
export const PRIVACY = '/datenschutz/';

/** What can leave the device, and only after somebody asked for it. A new service gets its line here. */
const LEAVES: string[][] = [
  ['Du lässt Batzi mit einem Sprachmodell antworten', 'Deine Frage. Dein Fall erst nach einem Ja, ohne Namen, Adressen und Nummern', 'der Anbieter, den du wählst'],
  ['Deine Frage berührt Religion, Gesundheit, Gewerkschaft oder Partei', 'Diese Angaben nur nach einem zweiten Ja', 'derselbe Anbieter'],
  ['Du sprichst mit Batzi über einen Sprachdienst', 'Deine Aufnahme und der Text zum Vorlesen, nach einem Ja', 'der Anbieter, den du wählst'],
  ['Du nutzt die Spracherkennung deines Browsers', 'Je nach Browser deine Aufnahme. Das Programm sagt es dir vorher', 'der Hersteller des Browsers'],
];

const security = ({ source }: Operator): Page => ({
  path: SECURITY,
  tab: 'about',
  thing: 'safe',
  name: 'So schützen wir deine Daten',
  title: 'Datenschutz und Sicherheit: deine Daten bleiben auf deinem Gerät',
  description: 'Was opensteuer auf deinem Gerät speichert, was nur nach deinem Ja hinausgeht und wie du das selbst in zwei Minuten prüfst.',
  heading: 'So schützen wir deine Daten',
  answer: 'opensteuer rechnet auf deinem Gerät und speichert auch dort. Wir bekommen deine Angaben nicht und können sie weder ansehen noch wiederherstellen.',
  blocks: [
    {
      title: 'Das bleibt auf deinem Gerät',
      list: ['Namen, Adresse, Steuer-ID und Bankverbindung', 'Lohn, Rente, Ausgaben und alle anderen Antworten', 'Fotos und PDFs von deinen Belegen. Das Programm liest sie auf deinem Gerät.', 'Dein Ergebnis und die Zeilen für Mein ELSTER', 'Fragen an Batzi, solange du kein Sprachmodell einrichtest'],
    },
    {
      title: 'Das geht nur hinaus, wenn du es einschaltest',
      text: [
        'Am Anfang ist alles davon aus. Du kannst die ganze Steuererklärung ohne KI machen, und dann verlassen deine Angaben dein Gerät nicht.',
        'Manche Anbieter sitzen in den USA. Du kannst auch einen aus Deutschland wählen oder ein Modell, das auf deinem eigenen Computer läuft. Bevor du einen einschaltest, steht dort, wer er ist.',
      ],
      table: { head: ['Wann', 'Was', 'An wen'], rows: LEAVES },
    },
    {
      title: 'Was wir trotzdem sehen',
      text: [
        'Wenn du die Seite öffnest, lädt dein Browser das Programm von unserem Server. Dabei sieht der Server deine IP-Adresse und den Zeitpunkt, so wie bei jeder Website. Was du einträgst, ist nicht dabei.',
        'Werbung, Besucherzählung und Fehlerberichte gibt es nicht. Die Einzelheiten stehen in der [Datenschutzerklärung](/datenschutz/).',
      ],
    },
    {
      title: 'So prüfst du das selbst',
      steps: [
        ['Internet ausschalten', 'Öffne opensteuer und schalte danach den Flugmodus ein. Du kannst weiter Fragen beantworten, und der Betrag ändert sich wie vorher.'],
        ['Beim Senden zusehen', 'Drück am Computer die Taste F12 und öffne „Netzwerk“. Dort steht jede Anfrage deines Browsers. Beantworte eine Frage: Es kommt keine Anfrage mit deiner Antwort dazu.'],
        ...when<[string, string]>(source, ['Den Code lesen', `Der [Quellcode](${source}) ist öffentlich. Wer programmiert, kann nachsehen, was das Programm speichert und verschickt.`]),
      ],
    },
    {
      title: 'Was das für dich bedeutet',
      text: [
        'Wir haben keine Kopie. Löschst du die Daten deines Browsers oder geht das Gerät kaputt, sind deine Angaben weg.',
        'Speichere deshalb unter „Deine Daten auf diesem Gerät“ eine Sicherung. Mit einem Passwort wird die Datei verschlüsselt. Vergisst du es, können auch wir sie nicht öffnen.',
      ],
    },
    {
      title: 'Worauf du achten solltest',
      list: ['Wer dein Gerät entsperren kann, kann auch deine Angaben öffnen. Nimm eine Gerätesperre.', 'Benutze opensteuer nicht an einem fremden oder gemeinsamen Computer.', 'Nimm ein normales Fenster. In einem privaten gehen deine Angaben beim Schließen verloren.'],
    },
  ],
  questions: [
    ['Warum verlangt ihr kein Konto?', 'Für ein Konto müssten wir etwas über dich speichern. Das Programm braucht keins, weil alles auf deinem Gerät liegt.'],
    ['Könnt ihr meine Angaben zurückholen?', 'Nein. Das geht nur mit einer Sicherung, die du selbst gespeichert hast.'],
    ['Bekommt das Finanzamt etwas von euch?', 'Nein. Du gibst die Steuererklärung selbst ab, bei Mein ELSTER oder auf Papier.'],
  ],
});

const apps = ({ app, source, store }: Operator): Page => ({
  path: APPS,
  tab: 'job',
  thing: 'phone',
  name: 'Apps und Installation',
  title: 'Steuererklärung als App: auf Handy, Tablet und Computer',
  description: 'opensteuer läuft im Browser auf iPhone, iPad, Android, Mac, Windows und Linux. So legst du es auf den Startbildschirm und nimmst deine Daten mit.',
  heading: 'Auf welchen Geräten läuft opensteuer?',
  answer: 'In jedem aktuellen Browser, auf dem Handy, dem Tablet und dem Computer. Du öffnest die Seite und fängst an, ein Konto brauchst du nicht.',
  blocks: [
    {
      title: 'Im Browser',
      text: [
        `Öffne [${(app ?? '').replace('https://', '')}](${app}). Beim ersten Mal dauert es etwas länger, weil dein Browser das ganze Programm lädt. Danach geht es auch ohne Internet weiter.`,
        'Für Fotos von Belegen lädt dein Browser beim ersten Bild noch die Texterkennung. Die Seite sagt vorher, wie groß sie ist.',
      ],
    },
    ...when<Block>(store, {
      title: 'Als App für iPhone, iPad und Mac',
      text: [`Die App gibt es kostenlos im [App Store](${store}). Sie braucht iOS\u00a018 oder macOS\u00a015. Deine Angaben liegen in der App und gehören zur Sicherung deines Geräts.`],
    }),
    {
      title: 'Auf den Startbildschirm legen',
      text: ['Mach das am besten, bevor du etwas einträgst. Auf dem iPhone und iPad hat das Symbol einen eigenen Speicher und sieht nicht, was du vorher in Safari eingegeben hast.'],
      steps: [
        ['iPhone und iPad', 'Öffne die Seite in Safari, tippe auf „Teilen“ und dann auf „Zum Home-Bildschirm“.'],
        ['Android', 'Öffne die Seite in Chrome, tippe auf die drei Punkte und dann auf „Zum Startbildschirm hinzufügen“.'],
        ['Mac', 'Öffne die Seite in Safari und wähle „Ablage“, dann „Zum Dock hinzufügen“.'],
        ['Windows und Linux', 'Öffne die Seite in Chrome oder Edge und klick auf das Symbol zum Installieren in der Adresszeile.'],
      ],
    },
    {
      title: 'Auf ein anderes Gerät wechseln',
      text: ['Deine Angaben liegen auf dem Gerät, auf dem du sie eingetragen hast. Geräte tauschen nichts von selbst aus. Speichere dort unter „Deine Daten auf diesem Gerät“ eine Sicherung und lade die Datei auf dem anderen Gerät.'],
    },
    ...when<Block>(source, {
      title: 'Auf dem eigenen Computer installieren',
      text: [`Das ist für dich, wenn du mit Docker umgehen kannst oder opensteuer mit einem [KI-Assistenten](${ASSISTANTS}) benutzen willst. Die ausführliche Anleitung steht beim [Quellcode](${source}).`],
      code: [
        ['Herunterladen', `git clone ${source} opensteuer`],
        ['Im Ordner starten', 'docker compose up -d'],
        ['Im Browser öffnen und ein Passwort festlegen', 'http://localhost:8000'],
      ],
    }),
  ],
  questions: [
    ['Kann ich am Handy anfangen und am Computer weitermachen?', 'Ja, mit der Sicherung als Datei. Danach arbeitest du am besten nur noch auf einem der beiden weiter.'],
    ['Welcher Browser geht?', 'Chrome, Edge, Firefox und Safari in einer aktuellen Version. Ist dein Browser zu alt, sagt dir die Seite das.'],
  ],
});

const assistants = ({ source }: Operator): Page => ({
  path: ASSISTANTS,
  tab: 'provision',
  thing: 'laptop',
  name: 'Mit Claude und ChatGPT benutzen',
  title: 'Steuererklärung mit Claude, Copilot oder ChatGPT machen',
  description: 'Mit welchen KI-Assistenten opensteuer zusammenarbeitet, wie du sie verbindest und was der Anbieter dann zu sehen bekommt.',
  heading: 'Kannst du opensteuer mit deinem KI-Assistenten benutzen?',
  answer: 'Ja, mit Claude Desktop, Claude Code, Codex, Cursor und Copilot in VS Code, wenn opensteuer auf deinem Computer installiert ist. ChatGPT im Browser kann nicht darauf zugreifen.',
  blocks: [
    {
      title: 'So arbeiten die beiden zusammen',
      text: [
        'Du erzählst deinem Assistenten von deinem Jahr. Er trägt deine Antworten in opensteuer ein, und opensteuer rechnet. Den Betrag denkt sich der Assistent also nicht aus.',
        'In opensteuer siehst du bei jedem Wert, dass er vom Assistenten kommt. Was du selbst eingetragen hast, überschreibt er nicht ohne Nachfrage.',
      ],
    },
    {
      title: 'Was damit geht',
      table: {
        head: ['Assistent', 'Geht das?'],
        rows: [
          ['Claude Desktop und Claude Code', 'Ja, wenn opensteuer auf demselben Computer installiert ist'],
          ['Cursor, Copilot in VS Code', 'Ja, genauso'],
          ['Codex von OpenAI', 'Ja, genauso. Es läuft auf deinem Computer.'],
          ['ChatGPT im Browser, Claude im Browser', 'Nein. Sie können kein Programm auf deinem Computer starten.'],
          ['opensteuer im Browser', 'Nein. Dafür gibt es dort Batzi, die eingebaute Hilfe.'],
        ],
      },
    },
    ...(source
      ? [
          {
            title: 'Einrichten',
            text: [`Installiere zuerst opensteuer mit Docker, wie es unter [Apps und Installation](${APPS}) steht. Öffne es dann auf demselben Computer.`],
            steps: [
              ['Seite öffnen', 'Klick oben auf das Zahnrad und dann auf „Assistenten verbinden“.'],
              ['Assistent wählen', 'Für Claude Desktop lädst du eine Datei und öffnest sie. Cursor und VS Code öffnen sich über einen Link. Für Codex und andere kopierst du einen Befehl.'],
              ['Ausprobieren', 'Die Seite zeigt „Verbunden“, sobald dein Assistent sich gemeldet hat.'],
            ] as Array<[string, string]>,
            code: [
              ['Dann sagst du zum Beispiel', 'Mach mit mir die Steuererklärung für 2025.'],
            ] as Array<[string, string]>,
          },
        ]
      : [{ title: 'Einrichten', text: ['Dafür brauchst du die Version zum Installieren. Sie ist noch nicht veröffentlicht. Im Browser hilft dir bis dahin Batzi, die eingebaute Hilfe.'] }]),
    {
      title: 'Was der Anbieter sieht',
      text: [
        'Alles, was dein Assistent liest, geht an seinen Anbieter: Namen, Antworten und Beträge. Das gilt nicht, wenn sein Modell auf deinem eigenen Computer läuft.',
        'Religion, Gesundheit, Behinderung, Gewerkschaft und Partei hält opensteuer zurück. Diese Fragen beantwortest du selbst im Programm. Aus dem Ergebnis kann man sie trotzdem manchmal erraten.',
      ],
    },
    {
      title: 'Was der Assistent nicht kann',
      list: ['Die Steuererklärung ans Finanzamt schicken', 'Einen Fall löschen', 'Etwas an einer Erklärung ändern, die du schon als abgegeben markiert hast'],
    },
  ],
  questions: [['Kann ich ChatGPT einfach so nach meiner Steuer fragen?', 'Fragen kannst du. Es rechnet aber nicht mit opensteuer, und du kannst das Ergebnis nicht nachvollziehen. Gib dort auch keine Steuer-ID und keine Kontonummer ein.']],
});

const help = ({ email, source }: Operator): Page => ({
  path: HELP,
  tab: 'family',
  thing: 'lifebuoy',
  person: 'hilfe',
  name: 'Hilfe',
  title: 'Hilfe zu opensteuer: Kontakt und häufige Probleme',
  description: 'So erreichst du uns, und das kannst du selbst tun, wenn deine Angaben weg sind, etwas nicht lädt oder ein Betrag nicht stimmt.',
  heading: 'Wie können wir dir helfen?',
  answer: `Schreib uns an [${email}](mailto:${email}). Im Programm beantwortet Batzi viele Fragen sofort, auch ohne Internet.`,
  blocks: [
    {
      title: 'Was du uns schreiben solltest',
      card: ['envelope', 'about'],
      list: ['Was du gemacht hast und was dann passiert ist', 'Welches Gerät und welchen Browser du benutzt', 'Ein Bildschirmfoto, auf dem keine echten Namen und Beträge stehen'],
      text: ['Schick uns bitte keine Steuerunterlagen und keine Sicherung. Darin steht alles, was du eingetragen hast.'],
    },
    {
      title: 'Meine Angaben sind weg',
      card: ['safe', 'home'],
      text: [
        'Schau zuerst, ob du im selben Browser und auf demselben Gerät bist. Auf dem iPhone haben Safari und das Symbol auf dem Startbildschirm getrennte Speicher.',
        'Hast du eine Sicherung, lade sie unter „Deine Daten auf diesem Gerät“. Ohne sie lassen sich gelöschte Angaben nicht zurückholen, weil [wir keine Kopie haben](/sicherheit/).',
      ],
    },
    {
      title: 'Die Seite lädt nicht',
      card: ['laptop', 'health'],
      text: ['Aktualisiere deinen Browser und lade die Seite neu. Hilft das nicht, versuch einen anderen Browser. Lösch dabei nicht die Browserdaten, sonst sind deine Angaben weg.'],
    },
    {
      title: 'Ein Betrag sieht falsch aus',
      card: ['glasses', 'money'],
      text: [
        'Tipp auf den Betrag. Dann siehst du, aus welchen Angaben er entstanden ist und welcher Paragraf dahintersteht. Oft ist nur eine Zahl vertippt.',
        'Glaubst du, dass opensteuer falsch rechnet, schreib uns mit erfundenen Zahlen, wie es dazu kommt. Solche Hinweise helfen allen.',
      ],
    },
    ...when<Block>(source, { title: 'Fehler direkt melden', card: ['megaphone', 'job'], text: [`Wenn du ein Konto dort hast, kannst du Fehler auch [beim Quellcode](${source}/issues) melden. Was du dort schreibst, kann jeder lesen.`] }),
    {
      title: 'Fragen zu deinem Steuerfall',
      card: ['books', 'provision'],
      text: ['Wie du etwas in deinem Fall versteuern solltest, dürfen wir dir nicht sagen. Dafür gibt es Steuerberatung und Lohnsteuerhilfevereine. Allgemeine Antworten findest du im [Ratgeber](/ratgeber/).'],
    },
  ],
});

const open = ({ source }: Operator): Page => ({
  path: OPEN_SOURCE,
  tab: 'home',
  thing: 'glasses',
  name: 'Open Source',
  title: 'Steuerprogramm als Open Source: kostenlos und nachprüfbar',
  description: 'opensteuer ist ein freies Steuerprogramm unter der AGPL. Was du im Quellcode nachprüfen kannst, woher die Steuerregeln kommen und wie du mitmachst.',
  heading: 'Gibt es ein Steuerprogramm als Open Source?',
  answer: `Ja, opensteuer. Der [Quellcode](${source}) ist öffentlich, und du darfst das Programm kostenlos benutzen, prüfen und verändern.`,
  blocks: [
    {
      title: 'Warum der Code offen ist',
      text: ['Ein Steuerprogramm sagt dir, wie viel Geld du bekommst. Du solltest nachsehen können, wie es darauf kommt und was es mit deinen Angaben macht.', 'Wer einen Fehler findet, kann ihn zeigen, und die Korrektur hilft danach allen.'],
    },
    {
      title: 'Was du nachprüfen kannst',
      list: ['Jeden Betrag aus dem Steuerrecht. Er steht mit Paragraf und amtlicher Quelle in einer eigenen Datei für jedes Jahr.', 'Jeden Rechenschritt. Im Programm tippst du auf ein Ergebnis und siehst, woraus es entstanden ist.', 'Was gespeichert und verschickt wird', 'Die Beispiele auf dieser Website. Sie kommen aus demselben Rechenkern.'],
    },
    { title: 'Was die Lizenz erlaubt', text: ['opensteuer steht unter der AGPL. Du darfst es benutzen, weitergeben und ändern. Bietest du eine geänderte Version im Internet an, musst du deren Code auch veröffentlichen.'] },
    { title: 'Selbst betreiben', text: [`Mit Docker läuft opensteuer auf deinem eigenen Computer. Die Befehle stehen unter [Apps und Installation](${APPS}).`] },
    { title: 'Mitmachen', text: [`Programmieren musst du dafür nicht können. Hilfreich sind auch [Hinweise](${source}/issues) auf unklare Fragen und falsche Beträge. Bitte nimm dafür erfundene Zahlen.`] },
  ],
  questions: [
    ['Ist ein offenes Programm unsicher?', 'Nein. Im Code stehen keine Angaben von Nutzern, und deine bleiben auf deinem Gerät.'],
    ['Wer haftet, wenn es falsch rechnet?', 'Für deine Steuererklärung bist du selbst verantwortlich, wie bei jedem Steuerprogramm. Vergleich das Ergebnis mit der Berechnung in Mein ELSTER.'],
  ],
});

/** Nobody can look at source code without an address, so its page waits for one. */
export const info = (operator: Operator): Page[] => [security(operator), apps(operator), assistants(operator), help(operator), ...when(operator.source, open(operator))];
