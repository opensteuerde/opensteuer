import Foundation

/// What the person asks for outside the page: in a menu, with a shortcut, on the icon, by opening a file.
enum Order: Equatable, Sendable {
    /// A page of the app.
    case go(String)
    /// Batzi, with the question on screen if there is one.
    case help
    case file(name: String, type: String, content: Data)

    private struct Header: Encodable {
        let `do`: String
        var path: String?
        var name: String?
        var type: String?
    }

    /// One line of JSON and the bytes it is about, as the page sends its own requests.
    var message: Data {
        let (header, content) = switch self {
        case let .go(path): (Header(do: "go", path: path), Data())
        case .help: (Header(do: "help"), Data())
        case let .file(name, type, content): (Header(do: "file", name: name, type: type), content)
        }
        // A header of plain texts can always be written.
        return try! JSONEncoder().encode(header) + Data([0x0A]) + content
    }
}

/// Keeps what was asked for until the page takes it: opening a file may start the app, long before there is a page.
@MainActor
final class Orders {
    private var waiting: [Order] = []
    private var page: AsyncThrowingStream<Data, Error>.Continuation?

    func give(_ order: Order) {
        if let page, case .enqueued = page.yield(order.message) { return }
        waiting.append(order)
    }

    func listen() -> AsyncThrowingStream<Data, Error> {
        // Only the newest page is there; a page that starts again asks anew.
        page?.finish()
        let (orders, page) = AsyncThrowingStream<Data, Error>.makeStream()
        waiting.forEach { page.yield($0.message) }
        waiting = []
        self.page = page
        return orders
    }
}

/// The page listens as long as it is there (web/src/browser/orders.ts).
struct TakeOrders: Feature {
    static let name = "orders"
    static let largestRequest = 0

    let orders: Orders

    func handle(_: Data) async throws -> AsyncThrowingStream<Data, Error> {
        await orders.listen()
    }
}
