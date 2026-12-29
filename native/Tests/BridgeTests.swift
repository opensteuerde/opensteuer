import Foundation
@testable import opensteuer
import Testing

/// Counts up to the number in the request, one piece each; `endless` tells when nobody listens any more.
private struct Counting: Feature {
    static let name = "count"
    static let largestRequest = 4
    let stopped: @Sendable () -> Void

    func handle(_ request: Data) async throws -> AsyncThrowingStream<Data, Error> {
        guard let end = request.first else { throw Refusal("empty") }
        return AsyncThrowingStream { stream in
            stream.onTermination = { if case .cancelled = $0 { stopped() } }
            for number in 0 ..< end { stream.yield(Data([number])) }
            // 255 never comes to an end.
            if end < 255 { stream.finish() }
        }
    }
}

@MainActor
struct BridgeTests {
    private let id = UUID().uuidString

    private func start(_ request: [UInt8]) -> [String: Any] {
        ["do": "start", "id": id, "feature": "count", "request": Data(request).base64EncodedString()]
    }

    @Test func `only the page itself may ask`() {
        #expect(Bridge.mayAsk(isMainFrame: true, scheme: "opensteuer", host: "app"))
        #expect(!Bridge.mayAsk(isMainFrame: false, scheme: "opensteuer", host: "app"))
        #expect(!Bridge.mayAsk(isMainFrame: true, scheme: "https", host: "app"))
        #expect(!Bridge.mayAsk(isMainFrame: true, scheme: "opensteuer", host: "example.org"))
        #expect(!Bridge.mayAsk(isMainFrame: true, scheme: "", host: ""))
    }

    @Test func `every message has to look exactly as expected`() {
        let largest: (String) -> Int? = { $0 == "count" ? 4 : nil }
        #expect(Bridge.message(start([1, 2]), largest: largest) == .start(UUID(uuidString: id)!, feature: "count", request: Data([1, 2])))
        #expect(Bridge.message(["do": "next", "id": id], largest: largest) == .next(UUID(uuidString: id)!))
        let wrong: [Any] = [
            "next", 1, [], [String: Any](),
            ["do": "next"], ["do": "next", "id": "1"], ["do": "next", "id": 1], ["do": "delete", "id": id],
            ["do": "next", "id": id, "more": 1],
            start([1]).merging(["feature": "unknown"]) { $1 },
            start([1]).merging(["request": "no base64!"]) { $1 },
            start([1]).merging(["request": 1]) { $1 },
            start([1]).merging(["more": 1]) { $1 },
            start([1, 2, 3, 4, 5]), start(Array(repeating: 0, count: 400)),
        ]
        for body in wrong { #expect(Bridge.message(body, largest: largest) == nil, "\(body)") }
    }

    @Test func `an answer comes piece by piece and ends with null`() async {
        let bridge = Bridge([Counting {}])
        #expect(await bridge.answer(start([2]))["piece"] as? String == Data([0]).base64EncodedString())
        #expect(await bridge.answer(["do": "next", "id": id])["piece"] as? String == Data([1]).base64EncodedString())
        #expect(await bridge.answer(["do": "next", "id": id])["piece"] is NSNull)
        // It is over, so there is nothing more to ask for.
        #expect(await bridge.answer(["do": "next", "id": id])["error"] as? String == "invalid")
    }

    @Test func `a refusal arrives as its code`() async {
        let bridge = Bridge([Counting {}])
        #expect(await bridge.answer(start([]))["error"] as? String == "empty")
        #expect(await bridge.answer(["do": "start", "id": id])["error"] as? String == "invalid")
    }

    @Test(.timeLimit(.minutes(1))) func `cancelling ends the feature, also while the page waits`() async {
        let (ended, end) = AsyncStream.makeStream(of: Void.self)
        let bridge = Bridge([Counting { end.yield() }])
        for number in 0 ..< 255 {
            let message = number == 0 ? start([255]) : ["do": "next", "id": id]
            #expect(await bridge.answer(message)["piece"] is String)
        }
        let waiting = Task { await bridge.answer(["do": "next", "id": id])["error"] as? String }
        try? await Task.sleep(for: .milliseconds(100))
        _ = await bridge.answer(["do": "cancel", "id": id])
        #expect(await waiting.value == "cancelled")
        for await _ in ended { break }
    }

    @Test func `not everything runs at once`() async {
        let bridge = Bridge([Counting {}])
        for number in 0 ... Bridge.mostRunning {
            let answer = await bridge.answer(start([255]).merging(["id": UUID().uuidString]) { $1 })
            #expect((answer["error"] == nil) == (number < Bridge.mostRunning))
        }
        bridge.stopAll()
        #expect(await bridge.answer(start([1]))["error"] == nil)
    }
}
