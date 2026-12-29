import CoreImage
import CoreImage.CIFilterBuiltins
import Foundation
import Vision

/// Reads the words of a picture twice. A digit that one reading sees differently is no digit for the checks that follow, so the
/// two must not share their mistakes: they look at different pictures, in different sizes, cut into different parts.
///
/// The parts matter for a second reason: Vision overlooks small print on a whole page. RecognizeDocumentsRequest is no third
/// reading; it finds the same words as RecognizeTextRequest, letter by letter (docs/app/e6-native-app.md, "Measured").
struct TextReader: Sendable {
    func read(_ pictures: [CGImage]) async throws -> Data {
        var readings = Readings(readings: [[], []])
        for (page, picture) in pictures.enumerated() {
            let level = await Self.straightened(picture)
            let even = try Self.even(level, scale: 0.75)
            readings.readings[0] += try await Self.words(in: level, page: page, columns: 2, rows: 3, overlap: CGSize(width: 0.12, height: 0.02))
            readings.readings[1] += try await Self.words(in: even, page: page, columns: 1, rows: 5, overlap: CGSize(width: 0, height: 0.02), enlarged: 1.6, unit: 0.75)
        }
        guard readings.readings.allSatisfy({ !$0.isEmpty }) else { throw Refusal("no_text") }
        return try JSONEncoder().encode(readings)
    }

    /// Reads the picture in `columns` times `rows` parts that overlap, so that no word is cut in both of its neighbours; it counts
    /// where its middle lies. Boxes come in pixels of the first picture, which are `unit` pixels here.
    private static func words(in picture: CGImage, page: Int, columns: Int, rows: Int, overlap: CGSize, enlarged: CGFloat = 1, unit: CGFloat = 1) async throws -> [ReadWord] {
        let whole = CGRect(x: 0, y: 0, width: picture.width, height: picture.height)
        let size = CGSize(width: whole.width / CGFloat(columns), height: whole.height / CGFloat(rows))
        var found: [ReadWord] = []
        for index in 0 ..< columns * rows {
            try Task.checkCancellation()
            let core = CGRect(x: CGFloat(index / rows) * size.width, y: CGFloat(index % rows) * size.height, width: size.width, height: size.height)
            let part = core.insetBy(dx: -whole.width * overlap.width, dy: -whole.height * overlap.height).intersection(whole).integral
            guard var image = picture.cropping(to: part) else { throw Refusal("no_text") }
            if enlarged != 1 { image = try drawn(CIImage(cgImage: image).transformed(by: CGAffineTransform(scaleX: enlarged, y: enlarged), highQualityDownsample: true)) }
            func place(_ box: NormalizedRect) -> CGRect {
                box.toImageCoordinates(part.size, origin: .upperLeft).offsetBy(dx: part.minX, dy: part.minY)
            }
            for line in try await request().perform(on: image) {
                guard let best = line.topCandidates(1).first else { continue }
                found += ReadWord.split(best.string, page: page, confidence: Int(best.confidence * 100), whole: place(line.boundingBox)) {
                    best.boundingBox(for: $0).map { place($0.boundingBox) }
                }.filter { core.contains(CGPoint(x: $0.box.midX, y: $0.box.midY)) }
            }
        }
        return found.map {
            var word = $0
            word.box = word.box.applying(CGAffineTransform(scaleX: 1 / unit, y: 1 / unit))
            return word
        }
    }

    private static func request() -> RecognizeTextRequest {
        var request = RecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.recognitionLanguages = [Locale.Language(identifier: "de-DE")]
        request.automaticallyDetectsLanguage = false
        // Without it a comma in an amount often comes back as a full stop.
        request.usesLanguageCorrection = true
        return request
    }

    /// The sheet of paper alone and seen from above, if there is one in the picture.
    private static func straightened(_ picture: CGImage) async -> CGImage {
        guard let sheet = try? await DetectDocumentSegmentationRequest().perform(on: picture), sheet.confidence > 0.9,
              sheet.boundingBox.width * sheet.boundingBox.height > 0.3
        else { return picture }
        let size = CGSize(width: picture.width, height: picture.height)
        let filter = CIFilter.perspectiveCorrection()
        filter.inputImage = CIImage(cgImage: picture)
        filter.topLeft = sheet.topLeft.toImageCoordinates(size, origin: .lowerLeft)
        filter.topRight = sheet.topRight.toImageCoordinates(size, origin: .lowerLeft)
        filter.bottomRight = sheet.bottomRight.toImageCoordinates(size, origin: .lowerLeft)
        filter.bottomLeft = sheet.bottomLeft.toImageCoordinates(size, origin: .lowerLeft)
        return filter.outputImage.flatMap { try? drawn($0) } ?? picture
    }

    /// Without colour and without the shadows of a photo: what is left when a picture is divided by its paper is the ink.
    private static func even(_ picture: CGImage, scale: CGFloat) throws -> CGImage {
        let gray = CIImage(cgImage: picture).applyingFilter("CIPhotoEffectMono").transformed(by: CGAffineTransform(scaleX: scale, y: scale), highQualityDownsample: true)
        let paper = gray.clampedToExtent().applyingFilter("CIMorphologyMaximum", parameters: ["inputRadius": 12]).applyingGaussianBlur(sigma: 16).cropped(to: gray.extent)
        return try drawn(paper.applyingFilter("CIDivideBlendMode", parameters: [kCIInputBackgroundImageKey: gray]))
    }

    private static func drawn(_ picture: CIImage) throws -> CGImage {
        guard let image = CIContext().createCGImage(picture, from: picture.extent) else { throw Refusal("no_text") }
        return image
    }
}
