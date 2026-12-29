import AVFoundation
@testable import opensteuer
import Speech
import Testing

/// All sound here is made by a voice of the system and goes straight to the recogniser: no microphone is opened, and nothing is heard.
struct SpeechTests {
    /// What a voice says, in pieces as a microphone sends them, with silence at the end.
    @MainActor
    private func spoken(_ text: String, _ voice: AVSpeechSynthesisVoice) async throws -> [Sound] {
        let synthesizer = AVSpeechSynthesizer()
        let utterance = AVSpeechUtterance(string: text)
        utterance.voice = voice
        let (pieces, feed) = AsyncStream.makeStream(of: Sound.self)
        synthesizer.write(utterance) { buffer in
            guard let buffer = buffer as? AVAudioPCMBuffer, buffer.frameLength > 0 else { return feed.finish() }
            feed.yield(Sound(buffer: buffer))
        }
        var sounds: [Sound] = []
        for await piece in pieces { sounds.append(piece) }
        let format = try #require(sounds.first?.buffer.format)
        return sounds + (0 ..< 20).compactMap { _ in silence(0.1, format) }
    }

    private func silence(_ seconds: Double, _ format: AVAudioFormat) -> Sound? {
        let frames = AVAudioFrameCount(seconds * format.sampleRate)
        guard let buffer = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: frames) else { return nil }
        buffer.frameLength = frames
        for channel in UnsafeMutableAudioBufferListPointer(buffer.mutableAudioBufferList) { memset(channel.mData, 0, Int(channel.mDataByteSize)) }
        return Sound(buffer: buffer)
    }

    private func stream(_ sounds: [Sound]) -> AsyncStream<Sound> {
        AsyncStream { feed in
            sounds.forEach { feed.yield($0) }
            feed.finish()
        }
    }

    private func pieces(_ answer: AsyncThrowingStream<Data, Error>) async throws -> [SpeechListen.Piece] {
        var all: [SpeechListen.Piece] = []
        for try await piece in answer { all.append(try JSONDecoder().decode(SpeechListen.Piece.self, from: piece)) }
        return all
    }

    private let german = Data(#"{"language":"de-DE"}"#.utf8)

    // MARK: Listening

    /// Nothing is loaded for a test: German where its pack is installed, otherwise English shows that the way works.
    @Test(.timeLimit(.minutes(3))) func `an invented answer becomes text on the device`() async throws {
        guard #available(iOS 26, macOS 26, *) else { return }
        for (language, text, expected) in [("de-DE", "Ich bin achtzehn Kilometer gefahren", ["18", "Kilometer"]), ("en-US", "I drove eighteen miles to work", ["18", "miles"])] {
            guard await Transcriber.status(Locale(identifier: language)) == .installed, let voice = AVSpeechSynthesisVoice(language: language) else { continue }
            var texts: [String] = []
            for try await text in Transcriber(locale: Locale(identifier: language)).texts(of: stream(try await spoken(text, voice))) { texts.append(text) }
            let heard = try #require(texts.last)
            #expect(expected.allSatisfy(heard.contains), "\(heard)")
            return
        }
    }

    private struct Invented: Recogniser {
        var texts: [String]
        var problem: Refusal?

        func texts(of sounds: AsyncStream<Sound>) -> AsyncThrowingStream<String, Error> {
            AsyncThrowingStream { output in
                Task {
                    texts.forEach { output.yield($0) }
                    if problem == nil { for await _ in sounds {} }
                    output.finish(throwing: problem)
                }
            }
        }
    }

    /// Silence that goes on until somebody closes it, as a microphone does.
    private func quietRoom(_ closed: @escaping @Sendable () -> Void = {}) throws -> SoundSource {
        let format = try #require(AVAudioFormat(standardFormatWithSampleRate: 16000, channels: 1))
        let quiet = try #require(silence(0.1, format))
        let (sounds, feed) = AsyncStream.makeStream(of: Sound.self)
        let work = Task {
            while !Task.isCancelled {
                feed.yield(quiet)
                try? await Task.sleep(for: .milliseconds(2))
            }
        }
        return SoundSource(sounds: sounds) {
            work.cancel()
            feed.finish()
            closed()
        }
    }

    @Test(.timeLimit(.minutes(1))) func `the answer ends by itself after a pause, and the microphone closes`() async throws {
        let (ended, end) = AsyncStream.makeStream(of: Void.self)
        let room = try quietRoom { end.yield() }
        let listen = SpeechListen(recogniser: { _ in Invented(texts: ["achtzehn", "achtzehn Kilometer"]) }, microphone: { room })
        let answer = try await pieces(listen.handle(german))
        #expect(answer.compactMap(\.partial) == ["achtzehn", "achtzehn Kilometer"])
        #expect(answer.compactMap(\.level).allSatisfy { $0 == 0 })
        #expect(answer.last == .init(heard: "achtzehn Kilometer"))
        for await _ in ended { break }
    }

    @Test(.timeLimit(.minutes(1))) func `silence is an empty answer and a failure is told`() async throws {
        let room = try quietRoom()
        let silent = SpeechListen(recogniser: { _ in Invented(texts: []) }, microphone: { room })
        #expect(try await pieces(silent.handle(german)).last == .init(heard: ""))
        let other = try quietRoom()
        let broken = SpeechListen(recogniser: { _ in Invented(texts: [], problem: Refusal("failed")) }, microphone: { other })
        await #expect(throws: Refusal("failed")) { try await pieces(broken.handle(german)) }
    }

    @MainActor @Test(.timeLimit(.minutes(1))) func `the page can close the microphone at once`() async throws {
        let (ended, end) = AsyncStream.makeStream(of: Void.self)
        let room = try quietRoom { end.yield() }
        let bridge = Bridge([SpeechListen(recogniser: { _ in Invented(texts: []) }, microphone: { room })])
        let id = UUID().uuidString
        #expect(await bridge.answer(["do": "start", "id": id, "feature": "speech_listen", "request": german.base64EncodedString()])["piece"] is String)
        _ = await bridge.answer(["do": "cancel", "id": id])
        for await _ in ended { break }
    }

    @Test func `another language is refused before the microphone opens`() async {
        let listen = SpeechListen(recogniser: { _ in Invented(texts: []) }, microphone: { throw Refusal("opened") })
        await #expect(throws: Refusal("no_language")) { try await listen.handle(Data(#"{"language":"fr-FR"}"#.utf8)) }
        await #expect(throws: Refusal("invalid")) { try await listen.handle(Data()) }
    }

    @Test func `an answer is over after a pause, not while somebody speaks`() {
        func over(_ steps: [(level: Double, text: String)]) -> Int? {
            var patience = SpeechListen.Patience()
            return steps.firstIndex { patience.isOver(after: 0.125, level: $0.level, text: $0.text) }
        }
        #expect(over(Array(repeating: (0, ""), count: 63)) == nil)
        #expect(over(Array(repeating: (0, ""), count: 90)) == 63)
        #expect(over(Array(repeating: (0.6, "acht"), count: 20)) == nil)
        #expect(over([(0.6, "acht")] + Array(repeating: (0, "acht"), count: 20)) == 12)
        // It stays loud, but nobody says a word any more.
        #expect(over(Array(repeating: (0.6, "acht"), count: 40)) == 24)
    }

    @Test func `the older recogniser keeps what was said before a pause`() {
        var said = Dictation.Said()
        #expect(said.hear("achtzehn", ended: false) == "achtzehn")
        #expect(said.hear("achtzehn Kilometer", ended: true) == "achtzehn Kilometer")
        #expect(said.hear("an fünf", ended: false) == "achtzehn Kilometer an fünf")
        #expect(said.hear("achtzehn Kilometer an fünf Tagen", ended: true) == "achtzehn Kilometer an fünf Tagen")
        #expect(said.hear("", ended: true) == "achtzehn Kilometer an fünf Tagen")
    }

    // MARK: Speaking

    private func sentence(_ text: String) -> Data {
        Data("{\"language\":\"de-DE\",\"text\":\"\(text)\"}".utf8)
    }

    @Test func `a German voice is there, and none is better`() throws {
        let voice = try #require(SpeechSpeak.voice("de-DE"))
        #expect(voice.language == "de-DE")
        #expect(AVSpeechSynthesisVoice.speechVoices().filter { $0.language == "de-DE" }.allSatisfy { $0.quality.rawValue <= voice.quality.rawValue })
        #expect(SpeechSpeak.voice("xx-XX") == nil)
    }

    @Test(.timeLimit(.minutes(2))) func `a sentence ends after its last word, and a new one takes its place`() async throws {
        let speak = await SpeechSpeak(volume: 0)
        let first = try await speak.handle(sentence(String(repeating: "Wie weit ist dein Weg zur Arbeit? ", count: 40)))
        let start = ContinuousClock.now
        let second = try await speak.handle(sentence("Wie weit?"))
        for try await _ in first {}
        #expect(ContinuousClock.now - start < .seconds(20))
        for try await _ in second {}
        #expect(ContinuousClock.now - start > .milliseconds(300))
        for try await _ in try await speak.handle(sentence(" ")) {}
    }
}
