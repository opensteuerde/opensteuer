/** German texts of the door in front of the program. */
export const a = {
  setupTitle: 'Wähl ein Passwort',
  setupText: 'Andere in deinem Netz können diese Seite auch öffnen. Mit dem Passwort kommst nur du hinein.',
  loginTitle: 'Willkommen zurück',
  loginText: 'Gib dein Passwort ein.',
  password: 'Passwort',
  hint: (length: number) => `Mindestens ${length} Zeichen. Am besten ein ganzer Satz.`,
  tooShort: (length: number) => `Bitte mindestens ${length} Zeichen eingeben.`,
  show: 'Passwort anzeigen',
  setup: 'Passwort speichern',
  login: 'Öffnen',
  forgotten: 'Passwort vergessen?',
  forgottenText: 'Deine Daten sind noch da. Wer das Programm eingerichtet hat, setzt ein neues Passwort.',
  errors: {
    wrong_password: 'Das Passwort stimmt nicht.',
    too_many_tries: 'Das war zu oft falsch. Warte kurz und versuch es dann noch einmal.',
    foreign_name: 'Öffne die Seite über die Adresse im Heimnetz, zum Beispiel http://192.168.178.20:8000.',
    already_set: 'Es gibt schon ein Passwort.',
  } as Record<string, string>,
  failed: 'Das hat nicht geklappt. Versuch es noch einmal.',
};
