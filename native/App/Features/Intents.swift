import AppIntents

/// Keeps what Siri or a shortcut asked for until the window is there.
@MainActor
final class WaitingIntents {
    static let shared = WaitingIntents()
    private var waiting: [Order] = []

    weak var orders: Orders? {
        didSet {
            waiting.forEach { orders?.give($0) }
            waiting = []
        }
    }

    func give(_ order: Order) {
        if let orders { orders.give(order) } else { waiting.append(order) }
    }
}

// They only open the place where the person goes on. An amount or an answer is never read out or entered from here: both belong
// in front of the eyes of the person, and the data are locked while the device is.

struct ShowWhatIsMissing: AppIntent {
    static let title: LocalizedStringResource = "Was fehlt noch?"
    static let description = IntentDescription("Öffnet deine Übersicht. Dort steht, was deiner Steuererklärung noch fehlt.")
    static let openAppWhenRun = true

    @MainActor
    func perform() async throws -> some IntentResult {
        WaitingIntents.shared.give(Place.overview.order)
        return .result()
    }
}

struct AskForHelp: AppIntent {
    static let title: LocalizedStringResource = "Batzi fragen"
    static let description = IntentDescription("Öffnet die Hilfe. Batzi beantwortet Fragen zu deiner Steuererklärung.")
    static let openAppWhenRun = true

    @MainActor
    func perform() async throws -> some IntentResult {
        WaitingIntents.shared.give(.help)
        return .result()
    }
}

struct SaveBackup: AppIntent {
    static let title: LocalizedStringResource = "Sicherung speichern"
    static let description = IntentDescription("Öffnet die Seite, auf der du alle deine Angaben in eine Datei sicherst.")
    static let openAppWhenRun = true

    @MainActor
    func perform() async throws -> some IntentResult {
        WaitingIntents.shared.give(Place.device.order)
        return .result()
    }
}

struct Shortcuts: AppShortcutsProvider {
    static let shortcutTileColor = ShortcutTileColor.yellow

    static var appShortcuts: [AppShortcut] {
        AppShortcut(intent: ShowWhatIsMissing(), phrases: ["Was fehlt noch in \(.applicationName)?", "Zeig meine Steuererklärung in \(.applicationName)"], shortTitle: "Was fehlt noch?", systemImageName: "checklist")
        AppShortcut(intent: AskForHelp(), phrases: ["Frag Batzi in \(.applicationName)", "Hilfe in \(.applicationName)"], shortTitle: "Batzi fragen", systemImageName: "questionmark.bubble")
        AppShortcut(intent: SaveBackup(), phrases: ["Sicher meine Angaben in \(.applicationName)"], shortTitle: "Sicherung speichern", systemImageName: "externaldrive")
    }
}
