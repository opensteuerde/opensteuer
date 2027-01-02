import Foundation

/// The steps of "Text größer" and "Text kleiner".
enum Sizes {
    static let all: [CGFloat] = [0.8, 0.9, 1, 1.15, 1.3, 1.5, 1.75, 2]

    /// The next step from any size, also from one between two steps; nil leads back to 1.
    static func from(_ now: CGFloat, by steps: Int?) -> CGFloat {
        guard let steps else { return 1 }
        let next = steps > 0 ? all.first { $0 > now + 0.01 } : all.last { $0 < now - 0.01 }
        return next ?? now
    }
}
