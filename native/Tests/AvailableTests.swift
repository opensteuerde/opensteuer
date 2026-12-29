import Foundation
@testable import opensteuer
import Testing

struct AvailableTests {
    @Test func `the start asks no service of the system`() async throws {
        let began = ContinuousClock.now
        for try await piece in try await Available().handle(Data("start".utf8)) {
            let answer = try JSONDecoder().decode(Available.Answer.self, from: piece)
            #expect(answer.ocr)
            #expect(answer.model == "none" && !answer.speech)
        }
        #expect(ContinuousClock.now - began < .seconds(5))
    }

    @Test func `a service that never answers is not waited for`() async {
        let answer = await within(.milliseconds(50), otherwise: "none") {
            // Ignores being cancelled, as a service that hangs does.
            await withCheckedContinuation { (never: CheckedContinuation<Void, Never>) in Self.forever.append(never) }
            return "ready"
        }
        #expect(answer == "none")
    }

    @Test func `an answer in time counts`() async {
        #expect(await within(.seconds(10), otherwise: "none") { "ready" } == "ready")
    }

    /// Kept, because a continuation that is thrown away without an answer is reported as a mistake.
    private static let forever = Forever()

    private final class Forever: @unchecked Sendable {
        private let lock = NSLock()
        private var kept: [CheckedContinuation<Void, Never>] = []

        func append(_ one: CheckedContinuation<Void, Never>) { lock.withLock { kept.append(one) } }
    }
}
