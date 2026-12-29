import Foundation
import OnDeviceModel

#if os(iOS)
    import VisionKit
#endif

/// What this device can do (`Available` in web/src/browser/native.ts).
struct Available: Feature {
    static let name = "available"

    struct Answer: Codable, Equatable {
        var ocr = true
        /// ready, off, loading or none
        var model = "none"
        /// Understands and speaks German without sending anything away.
        var speech = false
        /// It would, once a language pack is loaded.
        var speechPack = false
        var scan = false
    }

    /// Speech and the model belong to services of the system. One that never answers must not take the app with it.
    static let patience = Duration.seconds(10)

    /// `start` is what the first screen needs. It asks no service, so the page never waits for one.
    func handle(_ request: Data) async throws -> AsyncThrowingStream<Data, Error> {
        var answer = Answer()
        #if os(iOS)
            answer.scan = await MainActor.run { VNDocumentCameraViewController.isSupported }
        #endif
        if request != Data("start".utf8) {
            async let model = within(Self.patience, otherwise: "none") { (try? await OnDeviceModel().state()) ?? "none" }
            async let ears = within(Self.patience, otherwise: Recognition.none) {
                SpeechSpeak.voice("de-DE") == nil ? .none : await Recognition.state(Locale(identifier: "de-DE"))
            }
            answer.model = await model
            (answer.speech, answer.speechPack) = await (ears == .ready, ears == .pack)
        }
        return .one(try JSONEncoder().encode(answer))
    }
}

/// The answer of the work, or the other one when time is up. Work that ignores being cancelled is left behind, not waited for;
/// a task group would wait.
func within<Value: Sendable>(_ time: Duration, otherwise: Value, _ work: @escaping @Sendable () async -> Value) async -> Value {
    let (answers, answer) = AsyncStream<Value>.makeStream()
    let working = Task { answer.yield(await work()) }
    let clock = Task {
        try await Task.sleep(for: time)
        answer.yield(otherwise)
    }
    defer {
        working.cancel()
        clock.cancel()
    }
    for await first in answers { return first }
    return otherwise
}
