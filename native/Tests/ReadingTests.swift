import CoreGraphics
import CoreText
import Foundation
import ImageIO
@testable import opensteuer
import Testing
import UniformTypeIdentifiers

struct ReadingTests {
    private let whole = CGRect(x: 100, y: 10, width: 90, height: 20)

    @Test func `a line becomes words with boxes of their own`() {
        let line = "3.  Brutto 51.266"
        let words = ReadWord.split(line, page: 1, confidence: 90, whole: whole) { range in
            CGRect(x: line.distance(from: line.startIndex, to: range.lowerBound) * 10, y: 5, width: line.distance(from: range.lowerBound, to: range.upperBound) * 10, height: 8)
        }
        #expect(words.map(\.text) == ["3.", "Brutto", "51.266"])
        #expect(words.map(\.box.minX) == [0, 40, 110])
        #expect(words.allSatisfy { $0.page == 1 && $0.confidence == 90 })
    }

    @Test func `a word without a box of its own does not count as certain`() {
        let words = ReadWord.split("abc def", page: 0, confidence: 100, whole: whole) { _ in nil }
        #expect(words.map(\.confidence) == [0, 0])
        #expect(words[0].box.minX == 100)
        #expect(words[1].box.minX > 140 && words[1].box.maxX <= 190)
    }

    @Test func `endless words are left out`() {
        #expect(ReadWord.split(String(repeating: "x", count: 101) + " a", page: 0, confidence: 100, whole: whole) { _ in nil }.map(\.text) == ["a"])
    }

    @Test func `words travel as short lists of whole numbers`() throws {
        let word = ReadWord(page: 2, box: CGRect(x: -3.2, y: 4.6, width: 10, height: 5), text: "ä\"1", confidence: 50)
        let json = try JSONSerialization.jsonObject(with: JSONEncoder().encode(Readings(readings: [[word], []]))) as? [String: [[[Any]]]]
        let list = try #require(json?["readings"]?.first?.first)
        #expect(list.map { "\($0)" } == ["2", "0", "5", "7", "10", "ä\"1", "50"])
    }

    @Test func `only pictures and PDFs are opened`() {
        #expect(throws: Refusal("unsupported_type")) { try Pictures.of(Data("GIF89a".utf8)) }
        #expect(throws: Refusal("unsupported_type")) { try Pictures.of(Data("%PDF-1.4 and nothing else".utf8)) }
        #expect(throws: Refusal("too_large")) { try Pictures.of(Data(count: Pictures.mostBytes + 1)) }
    }

    /// A page with two lines of text, as an iPhone would save it.
    private func photo(_ type: UTType) throws -> Data {
        let context = try #require(CGContext(data: nil, width: 1200, height: 800, bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        context.setFillColor(CGColor(red: 1, green: 1, blue: 1, alpha: 1))
        context.fill(CGRect(x: 0, y: 0, width: 1200, height: 800))
        for (text, y) in [("Einbehaltene Lohnsteuer 8.013,00", 500), ("Bruttoarbeitslohn 51.266,00", 300)] {
            let font = CTFontCreateWithName("Helvetica" as CFString, 48, nil)
            let line = CTLineCreateWithAttributedString(NSAttributedString(string: text, attributes: [.init(kCTFontAttributeName as String): font]))
            context.textPosition = CGPoint(x: 100, y: y)
            CTLineDraw(line, context)
        }
        let data = NSMutableData()
        let target = try #require(CGImageDestinationCreateWithData(data, type.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(target, try #require(context.makeImage()), nil)
        try #require(CGImageDestinationFinalize(target))
        return data as Data
    }

    @Test(arguments: [UTType.jpeg, .png, .heic]) func `a photo is read twice, with the place of every word`(type: UTType) async throws {
        let answer = try await TextReader().read(try Pictures.of(try photo(type)))
        let json = try #require(try JSONSerialization.jsonObject(with: answer) as? [String: [[[Any]]]])
        let readings = try #require(json["readings"])
        #expect(readings.count == 2)
        for reading in readings {
            let words = reading.compactMap { $0[5] as? String }
            #expect(words.contains("8.013,00") && words.contains("51.266,00") && words.contains("Lohnsteuer"), "\(words)")
            let tax = try #require(reading.first { $0[5] as? String == "8.013,00" })
            let gross = try #require(reading.first { $0[5] as? String == "51.266,00" })
            #expect(try #require(tax[2] as? Int) < (try #require(gross[2] as? Int)))
        }
    }
}
