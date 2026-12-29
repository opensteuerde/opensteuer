import Foundation

#if canImport(FoundationModels)
    import FoundationModels
#endif

/// The language model of the system. It answers one request at a time from scratch and keeps nothing.
///
/// Fits `Feature` of the app shell: `extension OnDeviceModel: Feature {}`.
public struct OnDeviceModel: Sendable {
    public static let name = "device-model"

    public init() {}

    /// Lines of JSON (`Event`). The stream ends after `end`, `error` or `status`; whoever stops reading ends the model too.
    public func handle(_ request: Data) async throws -> AsyncThrowingStream<Data, any Error> {
        let asked = try? JSONDecoder().decode(Request.self, from: request)
        return AsyncThrowingStream { continuation in
            let work = Task {
                await answer(asked) { continuation.yield($0.line) }
                continuation.finish()
            }
            continuation.onTermination = { _ in work.cancel() }
        }
    }

    private func answer(_ request: Request?, say: @escaping @Sendable (Event) -> Void) async {
        guard let request else { return say(.error(.badRequest)) }
        #if canImport(FoundationModels)
            if #available(iOS 26.0, macOS 26.0, *) {
                let model = SystemModel()
                switch request.task {
                case .status: say(model.status)
                case .write: await model.write(request, say: say)
                }
                return
            }
        #endif
        say(request.task == .status ? .status(available: false, reason: .osTooOld, context: nil) : .error(.osTooOld))
    }
}
