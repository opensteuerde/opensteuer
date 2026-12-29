import AVFoundation

/// Reads one sentence aloud with a voice of the device (docs/app/e5h-voice.md, "The app").
@MainActor
final class SpeechSpeak: NSObject, Feature {
    nonisolated static let name = "speech_speak"

    private struct Request: Decodable {
        let language: String
        let text: String
    }

    private let volume: Float
    private let synthesizer = AVSpeechSynthesizer()
    private var speaking: (utterance: ObjectIdentifier, output: AsyncThrowingStream<Data, Error>.Continuation)?

    init(volume: Float = 1) {
        self.volume = volume
        super.init()
        synthesizer.delegate = self
    }

    /// The best voice that is installed. Among equals the one the system would take; no joke voices.
    nonisolated static func voice(_ language: String) -> AVSpeechSynthesisVoice? {
        let usual = AVSpeechSynthesisVoice(language: language)
        let voices = AVSpeechSynthesisVoice.speechVoices().filter { $0.language == language && !$0.voiceTraits.contains(.isNoveltyVoice) }
        let best = voices.max { $0.quality.rawValue < $1.quality.rawValue }
        guard let best, best.quality.rawValue > (usual?.quality.rawValue ?? 0) else { return usual }
        return best
    }

    func handle(_ request: Data) async throws -> AsyncThrowingStream<Data, Error> {
        guard let request = try? JSONDecoder().decode(Request.self, from: request) else { throw Refusal("invalid") }
        guard let voice = Self.voice(request.language) else { throw Refusal("no_language") }
        let (pieces, output) = AsyncThrowingStream.makeStream(of: Data.self)
        guard !request.text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
            output.finish()
            return pieces
        }
        #if os(iOS)
            try? AVAudioSession.sharedInstance().setCategory(.playback, mode: .spokenAudio, options: .duckOthers)
        #endif
        let utterance = AVSpeechUtterance(string: request.text)
        utterance.voice = voice
        utterance.volume = volume
        // One sentence at a time: a new one takes the place of the old one.
        stop()
        let one = ObjectIdentifier(utterance)
        speaking = (one, output)
        output.onTermination = { reason in
            guard case .cancelled = reason else { return }
            Task { @MainActor in if self.speaking?.utterance == one { self.stop() } }
        }
        synthesizer.speak(utterance)
        return pieces
    }

    private func stop() {
        guard let speaking else { return }
        self.speaking = nil
        speaking.output.finish()
        synthesizer.stopSpeaking(at: .immediate)
    }

    private func ended(_ utterance: ObjectIdentifier) {
        guard speaking?.utterance == utterance else { return }
        speaking?.output.finish()
        speaking = nil
        #if os(iOS)
            try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
        #endif
    }
}

extension SpeechSpeak: AVSpeechSynthesizerDelegate {
    nonisolated func speechSynthesizer(_: AVSpeechSynthesizer, didFinish utterance: AVSpeechUtterance) {
        let one = ObjectIdentifier(utterance)
        Task { @MainActor in ended(one) }
    }

    nonisolated func speechSynthesizer(_: AVSpeechSynthesizer, didCancel utterance: AVSpeechUtterance) {
        let one = ObjectIdentifier(utterance)
        Task { @MainActor in ended(one) }
    }
}
