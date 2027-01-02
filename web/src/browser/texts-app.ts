/** German texts that are different inside the app (native/): there is no browser, no page to load and no tab to close. */
import { texts as s } from '../assistant/texts';
import { ct } from '../car/texts';
import { l } from '../landing/texts';
import { t } from '../texts';
import { tt } from '../trips/texts';
import { v } from '../voice/texts';
import { b } from './texts';

/** Puts the sentences of the app in the place of those that speak of a browser. Once, before the first screen. */
export function speakForApp(): void {
  Object.assign(b.problem, {
    download: ['opensteuer ist nicht vollständig', 'Hol dir die neueste Version der App und öffne sie noch einmal. Deine Angaben sind noch da.'],
    storage: ['Deine Angaben lassen sich gerade nicht öffnen', 'Entsperr dein Gerät und versuch es noch einmal. Es wurde nichts gelöscht.'],
    start: ['opensteuer konnte nicht starten', 'Schließ die App ganz und öffne sie wieder. Deine Angaben sind noch da.'],
  });
  Object.assign(b.device, {
    text: 'Sie liegen nur hier in der App. Sicherst du dein Gerät, sind sie dabei.',
    saveText: 'Alle Personen und Jahre in einer Datei, zum Beispiel für ein neues Gerät.',
    saveAction: 'Sichern',
    saved: 'Die Sicherung ist gespeichert.',
    limits: 'Was die App anders macht als ein eigener Server',
    limitItems: [
      ['Weg zur Arbeit', 'Die Kilometer trägst du selbst ein, denn deine Adressen verlassen das Gerät nicht.'],
      ['Batzi', 'Richtest du ein Sprachmodell ein, fragt die App den Anbieter direkt. Nicht jeder lässt das zu.'],
      ['Steuerregeln', 'Neue Regeln kommen mit einer neuen Version der App.'],
    ],
  });
  Object.assign(b.device.errors, { newer: 'Diese Sicherung stammt aus einer neueren Version. Aktualisiere die App und versuch es noch einmal.' });
  Object.assign(s.setup.inBrowser, {
    keyHint: 'Er liegt nur in dieser App und geht direkt an den Anbieter. In deiner Sicherungsdatei steht er nicht.',
    keyStored: 'Schlüssel in dieser App gespeichert',
    permission: 'Dein Gerät fragt vielleicht, ob opensteuer dein Heimnetz sehen darf. Erlaube es, sonst findet die App das Modell nicht.',
  });
  Object.assign(s.setup.inBrowser.errors, {
    unreachable: 'Von dort kommt keine Antwort. Stimmt die Adresse, lässt der Anbieter wohl keine Fragen direkt aus der App zu. Nimm dann einen anderen.',
    browser_refused: 'Dein Konto bei Anthropic lässt keine Fragen aus der App zu. Nimm ein anderes Konto oder einen anderen Anbieter.',
  });
  // The app neither sells nor sends anybody to buy (App Store Review Guidelines, 3.1.1): where a key is made, and no more.
  s.setup.help.openai!.steps = ['Melde dich auf der Seite von OpenAI an.', 'Leg einen Schlüssel an und kopiere ihn hierher.'];
  s.setup.help.anthropic!.steps = ['Melde dich in der Claude Console an.', 'Leg einen Schlüssel an und kopiere ihn hierher.'];
  s.setup.help.ionos!.steps = ['Melde dich in der IONOS Cloud an.', ...s.setup.help.ionos!.steps.slice(1)];
  s.setup.errors.no_credit = 'Dein Guthaben beim Anbieter ist leer.';
  Object.assign(l.browser, {
    upload: 'Fotografier deine Lohnsteuerbescheinigung. opensteuer liest die Beträge ab, und du prüfst sie.',
    data: [
      ['Beim Öffnen der App', 'Alles ist schon da. Du brauchst kein Internet.'],
      ['Fotos und PDFs', 'Dein Gerät liest sie selbst. Das Bild wird danach nicht aufgehoben.'],
      ['Fragen an Batzi', 'Die eingebaute Hilfe antwortet auf deinem Gerät. Richtest du ein Sprachmodell ein, gehen deine Fragen direkt an dessen Anbieter.'],
      ...l.browser.data.slice(2, 3),
    ],
  });
  t.calendar.offer = 'Wir zählen die Tage in deinem Kalender für dich. Du prüfst alles, bevor es gilt.';
  ct.days.calendar = 'Aus deinem Kalender lesen wir, wann du im Betrieb warst. Du prüfst die Tage, bevor sie gelten.';
  tt.calendar.intro = 'Wir lesen deinen Kalender und zeigen dir, was nach Reisen aussieht.';
  Object.assign(v.problems, { denied: 'opensteuer darf dich nicht hören. Erlaube Mikrofon und Spracherkennung in den Einstellungen deines Geräts oder tippe weiter.' });
  Object.assign(v.setup, {
    pack: 'Zum Zuhören lädt dein Gerät einmal ein Sprachpaket.',
    download: 'Empfohlen. Dein Gerät lädt dafür einmal ein Sprachpaket.',
    none: 'Dieses Gerät versteht noch kein Deutsch, ohne es zu verschicken. Tippen geht immer.',
  });
  Object.assign(t.certificate.errors, {
    unsupported_type: 'Diese Datei lässt sich nicht öffnen. Möglich sind Fotos und PDFs.',
    no_text: 'Auf dem Bild war nichts zu erkennen. Fotografier das Blatt noch einmal gerade von oben.',
  });
}
