// German texts of the assistant: the panel and its settings page.

import type { ProviderName, Status } from './api';
import type { IconName } from '../ui/Icon';

const PROVIDERS: Record<ProviderName, string> = {
  off: 'Ohne Sprachmodell',
  device: 'Dieses Gerät',
  local: 'Mein Computer',
  openai: 'OpenAI',
  anthropic: 'Anthropic',
  ionos: 'IONOS',
  compatible: 'Eigener Server',
  included: 'In der Beta dabei',
};

const provider = (name: ProviderName) => PROVIDERS[name];
/** Who gets the questions; these two have no name of their own. */
const receiver = (status: Status) => (status.provider === 'compatible' || status.provider === 'included' ? (status.host ?? '') : provider(status.provider));

/** What the host includes for invited people, and why it does not answer (Included.tsx, also in the voice dialog). */
const included = {
  title: 'In der Beta dabei',
  free: 'Du brauchst keinen Schlüssel.',
  goes: {
    model: (name: string) => `Deine Fragen an Batzi gehen an die KI von ${name}.`,
    speech: (name: string) => `Was du sagst und was Batzi vorliest, geht an ${name}.`,
  },
  more: {
    model: () => 'Deine Angaben sieht sie nur, wenn du unten den Haken setzt.',
    speech: (name: string) => `Auch Werte, die Batzi vorliest, aber keine Namen und Adressen. ${name} sagt nicht, wie lange es das aufbewahrt.`,
  },
  seesCase: 'Batzi darf auch meine Angaben sehen.',
  seesCaseMore: (name: string) => `Dann erklärt er dein Ergebnis. Auch das geht an ${name}, ohne Namen und Adressen.`,
  agree: 'Einverstanden',
  begin: 'Einverstanden, loslegen',
  only: { model: 'Nur Schreiben', speech: 'Nur die Stimme' },
  own: 'Oder richte selbst etwas ein',
  /** Why it is not there any more although somebody chose it. */
  gone: {
    not_included: 'Die KI der Beta ist hier gerade nicht dabei. Batzi antwortet aus der eingebauten Hilfe.',
    new_receiver: 'Die KI der Beta kommt jetzt von jemand anderem. Deshalb fragen wir dich noch einmal.',
  } as Record<string, string>,
  errors: {
    logged_out: 'Deine Anmeldung ist abgelaufen. Lade die Seite neu und melde dich wieder an.',
    daily_limit: 'Für heute ist dein Anteil aufgebraucht. Morgen geht es weiter.',
    no_credit: 'Das Guthaben dafür ist gerade leer. Versuch es später noch einmal.',
    unavailable: 'Das klappt gerade nicht. Versuch es später noch einmal.',
    not_included: 'Das ist hier gerade nicht dabei. Lade die Seite neu.',
    offline: 'Du bist gerade offline. Versuch es mit Internet noch einmal.',
    unreachable: 'Das klappt gerade nicht. Versuch es später noch einmal.',
    timeout: 'Das hat zu lange gedauert. Versuch es noch einmal.',
  } as Record<string, string>,
};

export const texts = {
  open: 'Frag Batzi',
  title: 'Frag Batzi',
  close: 'Schließen',
  settings: 'Einstellungen von Batzi',
  hello: {
    question: 'Was möchtest du zu dieser Frage wissen?',
    node: 'Was möchtest du zu diesem Betrag wissen?',
    case: 'Was möchtest du wissen?',
    general: 'Was möchtest du wissen?',
  },
  intro: 'Ich erkläre dir Fragen, Beträge und Begriffe.',
  /** Under the name: who answers. */
  answers: (status: Status) => (status.configured ? `Antwortet mit ${texts.fromModel(status)}` : 'Antwortet aus der eingebauten Hilfe'),
  limits: (status: Status | undefined) => `${status?.configured ? 'KI kann sich irren. ' : ''}Batzi ersetzt keine Steuerberatung.`,
  terms: 'Alle Begriffe ansehen',
  starters: {
    question: ['Was ist gemeint?', 'Wo finde ich das?', 'Wo steht das im Formular?'],
    node: ['Was bedeutet das?', 'Wie setzt sich das zusammen?', 'Was fehlt noch?'],
    case: ['Was fehlt noch?', 'Was senkt meine Steuer?', 'Bis wann muss ich abgeben?'],
    general: ['Muss ich eine Steuererklärung abgeben?', 'Bis wann muss ich abgeben?', 'Was kann ich beim Homeoffice absetzen?'],
  },
  starterLabel: 'Beispiele',
  inputLabel: 'Deine Frage',
  /** On a step, if the model of the device can read answers out of a sentence. */
  tellLabel: 'Deine Frage oder Antwort',
  tellIntro: 'Erzähl mir einfach, was du weißt. Ich schlage Antworten vor, du entscheidest.',
  sendAny: 'Senden',
  send: 'Fragen',
  stop: 'Anhalten',
  stopped: 'Angehalten',
  busy: 'Batzi schaut nach',
  you: 'Du',
  fromCatalogue: 'Eingebaute Hilfe',
  fromModel: (status: Status): string => (status.provider === 'device' ? 'KI auf diesem Gerät' : status.local ? 'KI auf deinem Computer' : `KI von ${receiver(status)}`),
  sources: 'Quellen',
  unchecked: 'noch nicht am Gesetz geprüft',
  readSource: 'Quelle lesen',
  more: 'Passt auch dazu',
  toQuestion: 'Zur Frage',
  proposal: 'Vorschlag für deine Angaben',
  accept: 'Übernehmen',
  accepted: 'Übernommen',
  notAccepted: 'Das ließ sich nicht speichern. Trag es bitte selbst ein.',
  notice: (status: Status) =>
    `Deine Nachricht und der Chat gehen an ${provider(status.provider)} (Server ${status.host}, Modell ${status.model}${status.region ? `, Region ${status.region}` : ''}). ${
      status.case_data ? 'Deine Angaben gehen mit, Namen und Nummern ersetzen wir vorher.' : 'Deine Angaben und Ergebnisse gehen nicht mit.'
    } Tipp bitte keine persönlichen Daten ein.`,
  consent: 'Verstanden, senden',
  cancel: 'Abbrechen',
  failed: 'Das hat nicht geklappt. Versuch es noch einmal.',
  tooMany: 'Das waren zu viele Fragen auf einmal. Bitte warte eine Minute.',

  included,
  receiver,

  setup: {
    title: 'Womit soll Batzi antworten?',
    points: [
      ['help', 'Ohne Sprachmodell nutzt Batzi die eingebaute Hilfe.'],
      ['speak', 'Mit einem kannst du frei fragen.'],
    ] satisfies Array<[IconName, string]>,
    provider,
    options: [
      { value: 'off', label: 'Nein', hint: 'Die eingebaute Hilfe reicht mir' },
      { value: 'local', label: 'Ein Modell auf meinem Computer', hint: 'Deine Daten bleiben bei dir. Braucht das Programm Ollama' },
      { value: 'openai', label: 'OpenAI', hint: 'Die Firma hinter ChatGPT, USA' },
      { value: 'anthropic', label: 'Anthropic', hint: 'Die Firma hinter Claude, USA' },
      { value: 'ionos', label: 'IONOS', hint: 'Anbieter aus Deutschland' },
      { value: 'compatible', label: 'Ein anderer Server', hint: 'Er muss die Schnittstelle von OpenAI verstehen' },
    ] satisfies { value: ProviderName; label: string; hint: string }[],
    device: { value: 'device' as ProviderName, label: 'Das Modell auf diesem Gerät', hint: 'Kostet nichts und deine Daten bleiben hier' },
    /** Why the model of the device cannot be chosen now. */
    deviceOff: {
      os_too_old: 'Dafür brauchst du ein neueres Gerät mit mindestens iOS 26 oder macOS 26.',
      device_not_eligible: 'Das Sprachmodell von Apple läuft auf diesem Gerät nicht, dafür ist es zu alt.',
      intelligence_off: 'Schalte in den Einstellungen deines Geräts „Apple Intelligence“ ein. Dann kann Batzi es benutzen.',
      model_not_ready: 'Dein Gerät lädt das Sprachmodell noch. Lass es am Strom und im WLAN.',
      language_missing: 'Das Sprachmodell deines Geräts kann noch kein Deutsch. Ein Update des Geräts hilft vielleicht.',
    } as Record<string, string>,
    deviceOffElse: 'Das Sprachmodell deines Geräts antwortet gerade nicht.',
    next: 'Weiter',
    back: 'Zurück',
    save: 'Speichern',
    loading: 'Wird geladen',

    keyTitle: (name: string) => `Dein Schlüssel von ${name}`,
    keyLabel: 'Schlüssel',
    keyOptional: 'Schlüssel, falls der Server einen will',
    keyHint: 'Er bleibt hier gespeichert und wird nie wieder angezeigt.',
    keyKept: 'Ein Schlüssel ist gespeichert. Lass das Feld leer, um ihn zu behalten.',
    keyRequired: 'Füg hier deinen Schlüssel ein.',
    helpTitle: 'So bekommst du ihn',
    help: {
      openai: {
        steps: ['Melde dich auf der Seite von OpenAI an.', 'Hinterlege Guthaben. Bezahlt wird nach Verbrauch, ein ChatGPT-Abo zählt hier nicht.', 'Leg einen Schlüssel an und kopiere ihn hierher.'],
        link: 'Schlüssel bei OpenAI anlegen',
        url: 'https://platform.openai.com/api-keys',
      },
      anthropic: {
        steps: ['Melde dich in der Claude Console an.', 'Hinterlege Guthaben. Bezahlt wird nach Verbrauch, ein Claude-Abo zählt hier nicht.', 'Leg einen Schlüssel an und kopiere ihn hierher.'],
        link: 'Schlüssel bei Anthropic anlegen',
        url: 'https://platform.claude.com/settings/keys',
      },
      ionos: {
        steps: ['Du brauchst einen Vertrag für die IONOS Cloud. Bezahlt wird nach Verbrauch.', 'Erlaube deinem Nutzer dort den „AI Model Hub“.', 'Leg im Token Manager einen Token an und kopiere ihn hierher.'],
        link: 'Anleitung von IONOS (Englisch)',
        url: 'https://docs.ionos.com/cloud/ai/ai-model-hub/how-tos/access-management',
      },
    } as Partial<Record<ProviderName, { steps: string[]; link: string; url: string }>>,

    serverTitle: 'Wo läuft der Server?',
    urlLabel: 'Adresse',
    urlHint: 'Zum Beispiel https://ki.example.org',
    urlRequired: 'Trag die Adresse ein.',

    localTitle: 'Ein Modell auf deinem Computer',
    localIntro: 'Mit dem Programm Ollama läuft das Modell bei dir. Eine Antwort dauert etwas.',
    search: 'Nach Ollama suchen',
    localMissing: 'Hier läuft kein Ollama. Installiere und starte es, dann such noch einmal.',
    localEmpty: 'Ollama läuft, hat aber noch kein Modell. Lade in Ollama eines, das Werkzeuge kann („Tools“).',
    localLink: 'Ollama herunterladen',
    localUrl: 'https://ollama.com/download',
    localOther: 'Anderes Programm oder anderes Gerät im Heimnetz?',
    localOtherHint: 'LM Studio: http://localhost:1234, anderes Gerät: http://192.168.1.20:11434',

    modelTitle: 'Welches Modell?',
    modelLabel: 'Modell',
    modelPick: 'Bitte wählen',
    modelHint: 'Für diese Fragen reicht ein kleines, günstiges Modell.',
    modelRequired: 'Wähl ein Modell.',

    /** The model the host includes, once it is on. */
    includedModel: (name: string) => `Die KI von ${name}`,
    readyTitle: 'Batzi ist eingerichtet',
    byOperator: 'Das hat der Betreiber dieses Servers eingerichtet.',
    operatorOnly: 'Hier lässt sich kein Sprachmodell einrichten. Batzi nutzt die eingebaute Hilfe.',
    onComputer: 'Läuft auf deinem Computer',
    check: 'Verbindung prüfen',
    checking: 'Verbindung wird geprüft',
    works: 'Die Verbindung steht.',
    worksWithoutTools: 'Die Verbindung steht. Dieses Modell antwortet aber ungenauer.',
    change: 'Ändern',
    turnOff: 'Abschalten',
    turnOffWithKey: 'Abschalten und Schlüssel löschen',
    keyStored: 'Schlüssel gespeichert',

    seesTitle: 'Was Batzi sehen darf',
    deviceModel: 'Das Sprachmodell von Apple',
    onDevice: 'Läuft auf diesem Gerät, auch ohne Internet',
    seesDevice: 'Batzi kennt deine Angaben. Alles bleibt auf diesem Gerät, auch deine Fragen.',
    deviceLimits: 'Das Modell ist klein. Passt eine Antwort nicht, zeigt Batzi dir die eingebaute Hilfe.',
    seesLocal: 'Batzi kennt deine Angaben und dein Ergebnis. Nichts davon verlässt dein Netz.',
    caseData: (name: string) => `Darf Batzi deine Angaben an ${name} schicken?`,
    caseDataHint: 'Dann erklärt er dein Ergebnis. Namen, Adressen, Konto- und Steuernummern ersetzen wir vorher.',
    sensitive: 'Auch Angaben zu Religion, Gesundheit, Gewerkschaft und Parteien?',
    sensitiveHint: 'Zum Beispiel Kirchensteuer, Arztkosten oder eine Behinderung.',
    yes: 'Ja',
    no: 'Nein',

    /** The edition without a server: the browser itself asks the provider. */
    inBrowser: {
      keyHint: 'Er bleibt in diesem Browser und geht nur an den Anbieter, nicht in deine Sicherung.',
      keyRisk: 'Jeder an diesem Gerät kann ihn benutzen. Setz beim Anbieter ein Kostenlimit.',
      keyStored: 'Schlüssel in diesem Browser gespeichert',
      phoneTitle: 'Das geht nur am Computer',
      phoneText: 'Für Handy und Tablet ist es zu groß. Nimm hier einen Anbieter aus dem Internet.',
      phoneAction: 'Anbieter wählen',
      permission: 'Fragt der Browser nach Zugriff auf dein Gerät oder Heimnetz? Erlaube es.',
      errors: {
        unreachable: 'Keine Antwort. Prüfe die Adresse oder nimm einen anderen Anbieter.',
        browser_refused: 'Dein Konto bei Anthropic erlaubt das im Browser nicht. Nimm ein anderes.',
      } as Record<string, string>,
    },

    errors: {
      ...included.errors,
      offline: 'Du bist gerade offline. Versuch es mit Internet noch einmal.',
      invalid_key: 'Der Anbieter kennt diesen Schlüssel nicht. Kopier ihn noch einmal vollständig.',
      no_credit: 'Dein Guthaben beim Anbieter ist leer. Lade es dort auf.',
      missing_key: 'Es fehlt der Schlüssel.',
      forbidden: 'Dieser Schlüssel darf das nicht. Prüfe beim Anbieter seine Rechte.',
      model_not_found: 'Dieses Modell gibt es dort nicht mehr. Wähl ein anderes.',
      missing_model: 'Wähl ein Modell.',
      limit: 'Dein Limit beim Anbieter ist erreicht. Meist fehlt dort Guthaben.',
      overloaded: 'Der Anbieter hat gerade eine Störung. Versuch es später noch einmal.',
      rejected: 'Der Anbieter hat die Anfrage abgelehnt. Prüfe dort dein Guthaben oder wähl ein anderes Modell.',
      unreachable: 'Unter dieser Adresse antwortet niemand. Läuft der Server, und bist du online?',
      timeout: 'Das hat zu lange gedauert. Ein kleineres Modell antwortet schneller.',
      no_model_server: 'Dort läuft kein passender Server. Prüfe die Adresse.',
      invalid_url: 'Das ist keine gültige Adresse. Sie beginnt mit https://',
      missing_url: 'Trag die Adresse ein.',
      https_required: 'Außerhalb deines Netzes muss die Adresse mit https:// beginnen.',
      not_local: 'Diese Adresse liegt nicht in deinem Netz.',
    } as Record<string, string>,
    failed: 'Das hat nicht geklappt. Versuch es noch einmal.',
  },
};
