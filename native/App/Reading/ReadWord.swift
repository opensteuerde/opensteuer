import CoreGraphics
import Foundation

/// A word of a picture as the checks in Python take it (`Word` in opensteuer_app/wage_certificate.py): pixels from the upper left
/// corner, confidence from 0 to 100. In JSON it is a list.
struct ReadWord: Encodable, Equatable {
    var page: Int
    var box: CGRect
    var text: String
    var confidence: Int

    func encode(to encoder: Encoder) throws {
        var list = encoder.unkeyedContainer()
        try list.encode(page)
        for edge in [box.minX, box.minY, box.maxX, box.maxY] {
            try list.encode(min(100_000, max(0, Int(edge.rounded()))))
        }
        try list.encode(text)
        try list.encode(confidence)
    }

    /// The longest word the program takes; a longer one is a drawing.
    static let longest = 100

    /// Splits a line at its spaces. `box` measures a part of the line; a word without a box of its own gets the share of `whole`
    /// that its letters have, and no confidence, because then nobody knows for sure in which column it stands.
    static func split(_ line: String, page: Int, confidence: Int, whole: CGRect, box: (Range<String.Index>) -> CGRect?) -> [ReadWord] {
        line.split(whereSeparator: \.isWhitespace).filter { $0.count <= longest }.map { part in
            if let measured = box(part.startIndex ..< part.endIndex), !measured.isEmpty {
                return ReadWord(page: page, box: measured, text: String(part), confidence: confidence)
            }
            let length = CGFloat(line.count)
            let start = CGFloat(line.distance(from: line.startIndex, to: part.startIndex)) / length
            let guessed = CGRect(x: whole.minX + whole.width * start, y: whole.minY, width: whole.width * CGFloat(part.count) / length, height: whole.height)
            return ReadWord(page: page, box: guessed, text: String(part), confidence: 0)
        }
    }
}

/// What the independent readings of all pages found (`ReadWords` in opensteuer_app/documents.py).
struct Readings: Encodable {
    var readings: [[ReadWord]]
}
