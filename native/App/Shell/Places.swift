import Foundation

/// The pages that menus, shortcuts and Siri lead to, with the words the page uses for them (`Routes` in web/src/App.tsx).
enum Place: String, CaseIterable, Sendable {
    case overview = "/uebersicht"
    case people = "/personen"
    case terms = "/begriffe"
    case assistant = "/assistent"
    case device = "/geraet"
    case about = "/ueber"
    case start = "/start"

    var order: Order { .go(rawValue) }
}

/// Addresses on the website.
enum Website {
    static let home = URL(string: "https://opensteuer.de/")!
    static let help = URL(string: "https://opensteuer.de/hilfe/")!
    static let privacy = URL(string: "https://opensteuer.de/datenschutz/")!
}
