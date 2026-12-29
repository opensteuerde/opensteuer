import AVFoundation

/// Where sound comes from, and how it is told to end.
struct SoundSource: Sendable {
    let sounds: AsyncStream<Sound>
    let stop: @Sendable () -> Void
}

/// The microphone of the device. It is open only while an answer is heard; nothing is recorded to a file.
enum Microphone {
    static func open() async throws -> SoundSource {
        guard await AVAudioApplication.requestRecordPermission() else { throw Refusal("denied") }
        #if os(iOS)
            let session = AVAudioSession.sharedInstance()
            do {
                try session.setCategory(.playAndRecord, mode: .default, options: [.defaultToSpeaker, .allowBluetoothHFP, .duckOthers])
                try session.setActive(true)
            } catch {
                throw Refusal("no_microphone")
            }
        #endif
        let engine = AVAudioEngine()
        let format = engine.inputNode.outputFormat(forBus: 0)
        guard format.sampleRate > 0, format.channelCount > 0 else { throw Refusal("no_microphone") }
        let (sounds, feed) = AsyncStream.makeStream(of: Sound.self)
        engine.inputNode.installTap(onBus: 0, bufferSize: 4096, format: format) { buffer, _ in feed.yield(Sound(buffer: buffer)) }
        // A call or another microphone ends the answer; what was understood until then counts.
        nonisolated(unsafe) var watching = [NotificationCenter.default.addObserver(forName: .AVAudioEngineConfigurationChange, object: engine, queue: nil) { _ in feed.finish() }]
        #if os(iOS)
            watching.append(NotificationCenter.default.addObserver(forName: AVAudioSession.interruptionNotification, object: session, queue: nil) { _ in feed.finish() })
        #endif
        nonisolated(unsafe) let watched = watching
        let stop: @Sendable () -> Void = {
            watched.forEach(NotificationCenter.default.removeObserver)
            engine.inputNode.removeTap(onBus: 0)
            engine.stop()
            feed.finish()
            #if os(iOS)
                try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
            #endif
        }
        do {
            try engine.start()
        } catch {
            stop()
            throw Refusal("no_microphone")
        }
        return SoundSource(sounds: sounds, stop: stop)
    }
}
