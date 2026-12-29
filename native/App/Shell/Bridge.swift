import WebKit

/// The one way from the page to the app (web/src/browser/native.ts). The page starts a feature and then asks for one piece of the
/// answer after the other; bytes travel as base64. Only our own page may ask, and every message has to look exactly as expected.
@MainActor
final class Bridge: NSObject, WKScriptMessageHandlerWithReply {
    static let name = "opensteuer"
    /// More at the same time can only be a mistake.
    static let mostRunning = 8

    enum Message: Equatable {
        case start(UUID, feature: String, request: Data)
        case next(UUID)
        case cancel(UUID)
    }

    @MainActor
    private final class Running {
        var pieces: AsyncThrowingStream<Data, Error>.Iterator?
        var work: Task<Data?, Error>?
    }

    private let features: [String: any Feature]
    private var running: [UUID: Running] = [:]

    init(_ features: [any Feature]) {
        self.features = Dictionary(uniqueKeysWithValues: features.map { (type(of: $0).name, $0) })
    }

    // MARK: Checks

    /// Whether the message comes from the page itself: not from a frame in it and not from another address.
    static func mayAsk(isMainFrame: Bool, scheme: String, host: String) -> Bool {
        isMainFrame && scheme == PageFiles.scheme && host == PageFiles.host
    }

    /// Nil for everything that is not exactly one of the three messages. `largest` says how long the request of a feature may be.
    static func message(_ body: Any, largest: (String) -> Int?) -> Message? {
        guard let fields = body as? [String: Any], let order = fields["do"] as? String,
              let text = fields["id"] as? String, let id = UUID(uuidString: text)
        else { return nil }
        switch (order, fields.count) {
        case ("next", 2): return .next(id)
        case ("cancel", 2): return .cancel(id)
        case ("start", 4):
            guard let feature = fields["feature"] as? String, let largest = largest(feature),
                  let encoded = fields["request"] as? String, encoded.utf8.count <= (largest + 2) / 3 * 4,
                  let request = Data(base64Encoded: encoded), request.count <= largest
            else { return nil }
            return .start(id, feature: feature, request: request)
        default: return nil
        }
    }

    // MARK: Answers

    func userContentController(_: WKUserContentController, didReceive message: WKScriptMessage) async -> (Any?, String?) {
        let origin = message.frameInfo.securityOrigin
        guard Self.mayAsk(isMainFrame: message.frameInfo.isMainFrame, scheme: origin.protocol, host: origin.host) else { return (nil, "refused") }
        return (await answer(message.body), nil)
    }

    /// `{piece: base64 or null}` or `{error: code}`.
    func answer(_ body: Any) async -> [String: Any] {
        do {
            guard let message = Self.message(body, largest: { features[$0].map { type(of: $0).largestRequest } }) else { throw Refusal("invalid") }
            let piece = try await piece(message)
            return ["piece": piece.map { $0.base64EncodedString() as Any } ?? NSNull()]
        } catch let refusal as Refusal {
            return ["error": refusal.code]
        } catch is CancellationError {
            return ["error": "cancelled"]
        } catch {
            // What went wrong may name files; the page only needs to know that it did.
            return ["error": "failed"]
        }
    }

    private func piece(_ message: Message) async throws -> Data? {
        switch message {
        case let .start(id, feature, request):
            guard running[id] == nil, running.count < Self.mostRunning, let feature = features[feature] else { throw Refusal("invalid") }
            let one = Running()
            running[id] = one
            return try await run(id, one) {
                one.pieces = try await feature.handle(request).makeAsyncIterator()
                return try await Self.next(one)
            }
        case let .next(id):
            guard let one = running[id], one.work == nil else { throw Refusal("invalid") }
            return try await run(id, one) { try await Self.next(one) }
        case let .cancel(id):
            stop(id)
            return nil
        }
    }

    private func run(_ id: UUID, _ one: Running, _ work: @escaping @MainActor () async throws -> Data?) async throws -> Data? {
        let task = Task { try await work() }
        one.work = task
        do {
            let piece = try await task.value
            one.work = nil
            if piece == nil { running[id] = nil }
            return piece
        } catch {
            running[id] = nil
            throw error
        }
    }

    private static func next(_ one: Running) async throws -> Data? {
        guard var pieces = one.pieces else { return nil }
        let piece = try await pieces.next(isolation: MainActor.shared)
        try Task.checkCancellation()
        one.pieces = pieces
        return piece
    }

    private func stop(_ id: UUID) {
        guard let one = running.removeValue(forKey: id) else { return }
        one.work?.cancel()
        // Without a listener the stream ends, and the feature hears of it.
        one.pieces = nil
    }

    /// The page is gone or starts again: nobody waits for the answers any more.
    func stopAll() {
        running.keys.forEach(stop)
    }
}
