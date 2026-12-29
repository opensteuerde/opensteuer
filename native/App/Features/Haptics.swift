#if os(iOS)
    import UIKit

    /// Answers a tap in the page the way iOS does. The system leaves it out when somebody switched haptics off.
    struct Haptics: Feature {
        static let name = "haptics"
        static let largestRequest = 16

        /// `Feel` in web/src/haptics.ts.
        enum Feel: String {
            case tap, select, done, wrong, gain, tick, finale
        }

        func handle(_ request: Data) async throws -> AsyncThrowingStream<Data, Error> {
            guard let feel = String(data: request, encoding: .utf8).flatMap(Feel.init(rawValue:)) else { throw Refusal("invalid") }
            await Player.shared.play(feel)
            return .one(Data())
        }

        /// The generators stay ready, otherwise the first tap would answer late.
        @MainActor
        private final class Player {
            static let shared = Player()
            private let impact = UIImpactFeedbackGenerator(style: .light)
            private let selection = UISelectionFeedbackGenerator()
            private let strong = UIImpactFeedbackGenerator(style: .medium)
            private let notice = UINotificationFeedbackGenerator()

            func play(_ feel: Feel) {
                switch feel {
                case .tap:
                    impact.impactOccurred()
                    impact.prepare()
                case .select:
                    selection.selectionChanged()
                    selection.prepare()
                case .done: notice.notificationOccurred(.success)
                case .wrong: notice.notificationOccurred(.error)
                case .gain:
                    // Soft and then firm: something was added.
                    impact.impactOccurred(intensity: 0.5)
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.09) { self.strong.impactOccurred() }
                case .tick:
                    impact.impactOccurred(intensity: 0.4)
                    impact.prepare()
                case .finale:
                    strong.impactOccurred()
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.14) { self.notice.notificationOccurred(.success) }
                }
            }
        }
    }
#endif
