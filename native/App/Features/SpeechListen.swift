import Foundation
import Synchronization

/// Listens to one answer and writes it down on the device (docs/app/e5h-voice.md, "The app").
struct SpeechListen: Feature {
    static let name = "speech_listen"

    struct Request: Decodable {
        let language: String

        /// The questions and the rules for answers are German, so nothing else is asked for.
        static func locale(_ data: Data) throws -> Locale {
            guard let request = try? JSONDecoder().decode(Request.self, from: data) else { throw Refusal("invalid") }
            guard request.language == "de-DE" else { throw Refusal("no_language") }
            return Locale(identifier: request.language)
        }
    }

    struct Piece: Codable, Equatable {
        var level: Double?
        var partial: String?
        var heard: String?
    }

    /// When an answer is over, in seconds of sound.
    struct Patience {
        /// Nobody says anything.
        static let beforeFirstWord = 8.0
        static let afterLastWord = 1.4
        /// The recogniser writes nothing more, although it is not quiet: a radio, a street.
        static let noise = 3.0
        static let longest = 40.0
        static let loud = 0.35

        private var time = 0.0
        private var text = ""
        private var lastWord = 0.0
        private var lastLoud = 0.0

        mutating func isOver(after seconds: Double, level: Double, text: String) -> Bool {
            time += seconds
            if text != self.text { (self.text, lastWord) = (text, time) }
            if level >= Self.loud { lastLoud = time }
            if time >= Self.longest { return true }
            if text.isEmpty { return time >= Self.beforeFirstWord }
            return time - max(lastWord, lastLoud) >= Self.afterLastWord || time - lastWord >= Self.noise
        }
    }

    var recogniser: @Sendable (Locale) async throws -> any Recogniser = Recognition.recogniser
    var microphone: @Sendable () async throws -> SoundSource = Microphone.open

    func handle(_ request: Data) async throws -> AsyncThrowingStream<Data, Error> {
        let recogniser = try await recogniser(Request.locale(request))
        let source = try await microphone()
        return AsyncThrowingStream { output in
            let work = Task {
                defer { source.stop() }
                do {
                    try await listen(source, recogniser) { output.yield(try JSONEncoder().encode($0)) }
                    output.finish()
                } catch {
                    output.finish(throwing: error)
                }
            }
            output.onTermination = { _ in work.cancel() }
        }
    }

    private struct Progress {
        var text = ""
        var over = false
    }

    private func listen(_ source: SoundSource, _ recogniser: any Recogniser, say: @escaping @Sendable (Piece) throws -> Void) async throws {
        let (sounds, forward) = AsyncStream.makeStream(of: Sound.self)
        let progress = Mutex(Progress())
        try await withThrowingTaskGroup(of: Void.self) { group in
            group.addTask {
                defer { progress.withLock { $0.over = true } }
                for try await text in recogniser.texts(of: sounds) {
                    progress.withLock { $0.text = text }
                    try say(Piece(partial: text))
                }
            }
            defer { forward.finish() }
            var patience = Patience()
            for await sound in source.sounds {
                forward.yield(sound)
                let level = sound.level
                try say(Piece(level: level))
                let now = progress.withLock { $0 }
                if now.over || patience.isOver(after: sound.seconds, level: level, text: now.text) { break }
            }
            source.stop()
            forward.finish()
            try await group.waitForAll()
        }
        try say(Piece(heard: progress.withLock { $0.text }))
    }
}

/// Loads what the device needs to understand German, once and only if somebody asks for it.
struct SpeechPrepare: Feature {
    static let name = "speech_prepare"

    func handle(_ request: Data) async throws -> AsyncThrowingStream<Data, Error> {
        try await Recognition.load(SpeechListen.Request.locale(request))
        return AsyncThrowingStream { $0.finish() }
    }
}
