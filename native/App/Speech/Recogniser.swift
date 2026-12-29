import AVFoundation
import Speech
import Synchronization

/// A short stretch of sound. Nobody changes it after it was made.
struct Sound: @unchecked Sendable {
    let buffer: AVAudioPCMBuffer

    var seconds: Double { Double(buffer.frameLength) / buffer.format.sampleRate }

    /// From 0 for silence to 1; -50 dB and less counts as silence.
    var level: Double {
        guard let samples = buffer.floatChannelData?[0], buffer.frameLength > 0 else { return 0 }
        let power = (0 ..< Int(buffer.frameLength)).reduce(0.0) { $0 + Double(samples[$1 * buffer.stride] * samples[$1 * buffer.stride]) } / Double(buffer.frameLength)
        return power > 0 ? min(max((10 * log10(power) + 50) / 50, 0), 1) : 0
    }
}

/// Writes down speech without sending it anywhere.
protocol Recogniser: Sendable {
    /// Everything understood so far, again and again; ends when the sound has ended and the last word is written.
    func texts(of sounds: AsyncStream<Sound>) -> AsyncThrowingStream<String, Error>
}

/// Which of the two recognisers of the system can be used for a language.
enum Recognition: Equatable {
    case ready
    /// A language pack has to be loaded once.
    case pack
    case none

    static func state(_ locale: Locale) async -> Recognition {
        let modern = await modern(locale)
        return modern == .ready || Dictation.possible(locale) ? .ready : modern
    }

    private static func modern(_ locale: Locale) async -> Recognition {
        guard #available(iOS 26, macOS 26, *) else { return .none }
        return switch await Transcriber.status(locale) {
        case .installed: .ready
        case .supported, .downloading: .pack
        default: .none
        }
    }

    static func recogniser(_ locale: Locale) async throws -> any Recogniser {
        let modern = await modern(locale)
        if #available(iOS 26, macOS 26, *), modern != .none {
            if modern == .ready { return Transcriber(locale: locale) }
            // The better one is there next time; until then the older one listens.
            Task(priority: .utility) { try? await Transcriber.load(locale) }
        }
        guard Dictation.possible(locale) else { throw Refusal("no_language") }
        guard await Dictation.mayListen() else { throw Refusal("denied") }
        return Dictation(locale: locale)
    }

    static func load(_ locale: Locale) async throws {
        if Dictation.possible(locale) { return }
        guard #available(iOS 26, macOS 26, *), await modern(locale) != .none else { throw Refusal("no_language") }
        try await Transcriber.load(locale)
    }
}

/// The recogniser since version 26. It works on the device only.
@available(iOS 26, macOS 26, *)
struct Transcriber: Recogniser {
    let locale: Locale

    private static func module(_ locale: Locale) async -> SpeechTranscriber? {
        guard SpeechTranscriber.isAvailable, let locale = await SpeechTranscriber.supportedLocale(equivalentTo: locale) else { return nil }
        return SpeechTranscriber(locale: locale, transcriptionOptions: [], reportingOptions: [.volatileResults, .fastResults], attributeOptions: [])
    }

    static func status(_ locale: Locale) async -> AssetInventory.Status {
        guard let module = await module(locale) else { return .unsupported }
        return await AssetInventory.status(forModules: [module])
    }

    static func load(_ locale: Locale) async throws {
        guard let module = await module(locale) else { throw Refusal("no_language") }
        try await AssetInventory.assetInstallationRequest(supporting: [module])?.downloadAndInstall()
    }

    func texts(of sounds: AsyncStream<Sound>) -> AsyncThrowingStream<String, Error> {
        AsyncThrowingStream { output in
            let work = Task {
                do {
                    try await write(sounds, output)
                    output.finish()
                } catch {
                    output.finish(throwing: error)
                }
            }
            output.onTermination = { _ in work.cancel() }
        }
    }

    private func write(_ sounds: AsyncStream<Sound>, _ output: AsyncThrowingStream<String, Error>.Continuation) async throws {
        guard let module = await Self.module(locale), let format = await SpeechAnalyzer.bestAvailableAudioFormat(compatibleWith: [module]) else { throw Refusal("no_language") }
        let analyzer = SpeechAnalyzer(modules: [module])
        let (inputs, feed) = AsyncStream.makeStream(of: AnalyzerInput.self)
        try await analyzer.start(inputSequence: inputs)
        async let fed: Void = {
            defer { feed.finish() }
            let converter = Converter(to: format)
            for await sound in sounds {
                if let buffer = try converter.convert(sound) { feed.yield(AnalyzerInput(buffer: buffer)) }
            }
            feed.finish()
            try await analyzer.finalizeAndFinishThroughEndOfInput()
        }()
        var settled = ""
        for try await result in module.results {
            let text = settled + String(result.text.characters)
            if result.isFinal { settled = text }
            output.yield(text)
        }
        try await fed
    }
}

/// Changes the sound of a microphone into the format a recogniser wants.
final class Converter {
    private let format: AVAudioFormat
    private var converter: AVAudioConverter?

    init(to format: AVAudioFormat) {
        self.format = format
    }

    func convert(_ sound: Sound) throws -> AVAudioPCMBuffer? {
        let from = sound.buffer.format
        if from == format { return sound.buffer }
        if converter?.inputFormat != from {
            converter = AVAudioConverter(from: from, to: format)
            // Otherwise the first words come late.
            converter?.primeMethod = .none
        }
        let frames = AVAudioFrameCount((sound.seconds * format.sampleRate).rounded(.up)) + 32
        guard let converter, let result = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: frames) else { throw Refusal("failed") }
        var problem: NSError?
        // It is called back before `convert` returns, on the same thread.
        nonisolated(unsafe) var given = false
        converter.convert(to: result, error: &problem) { _, status in
            defer { given = true }
            status.pointee = given ? .noDataNow : .haveData
            return given ? nil : sound.buffer
        }
        if let problem { throw problem }
        return result.frameLength > 0 ? result : nil
    }
}

/// The recogniser before version 26, held to the device.
struct Dictation: Recogniser {
    let locale: Locale

    static func possible(_ locale: Locale) -> Bool {
        SFSpeechRecognizer(locale: locale)?.supportsOnDeviceRecognition == true
    }

    static func mayListen() async -> Bool {
        await withCheckedContinuation { answer in
            SFSpeechRecognizer.requestAuthorization { answer.resume(returning: $0 == .authorized) }
        }
    }

    /// After a pause the system begins a new text and forgets the one before.
    struct Said {
        private var settled = ""

        mutating func hear(_ text: String, ended: Bool) -> String {
            let whole = settled.isEmpty || text.hasPrefix(settled) ? text : text.isEmpty ? settled : "\(settled) \(text)"
            if ended { settled = whole }
            return whole
        }
    }

    func texts(of sounds: AsyncStream<Sound>) -> AsyncThrowingStream<String, Error> {
        AsyncThrowingStream { output in
            guard let recogniser = SFSpeechRecognizer(locale: locale), recogniser.supportsOnDeviceRecognition else { return output.finish(throwing: Refusal("no_language")) }
            nonisolated(unsafe) let request = SFSpeechAudioBufferRecognitionRequest()
            request.requiresOnDeviceRecognition = true
            request.shouldReportPartialResults = true
            request.taskHint = .dictation
            let said = Mutex(Said())
            nonisolated(unsafe) let task = recogniser.recognitionTask(with: request) { result, error in
                if let result {
                    let text = result.bestTranscription.formattedString
                    output.yield(said.withLock { $0.hear(text, ended: result.speechRecognitionMetadata != nil) })
                    if result.isFinal { output.finish() }
                } else if let error {
                    // Silence is no failure: nobody said anything.
                    let nothing = (error as NSError).domain == "kAFAssistantErrorDomain" && (error as NSError).code == 1110
                    output.finish(throwing: nothing ? nil : error)
                }
            }
            let feeding = Task {
                for await sound in sounds { request.append(sound.buffer) }
                request.endAudio()
            }
            output.onTermination = { _ in
                feeding.cancel()
                task.cancel()
            }
        }
    }
}
