import CoreGraphics
import Foundation
import ImageIO

/// Turns an untrusted file into upright pictures of its pages.
enum Pictures {
    static let mostBytes = 10 * 1024 * 1024
    static let mostPages = 3
    private static let mostPixels = 50_000_000
    /// Long side of a picture; A4 at about 300 dpi.
    private static let side = 3500
    private static let imageTypes = ["public.jpeg", "public.png", "public.heic", "public.heif"]

    static func of(_ file: Data) throws -> [CGImage] {
        guard file.count <= mostBytes else { throw Refusal("too_large") }
        // A PDF may start with a few other bytes.
        return file.prefix(1024).range(of: Data("%PDF-".utf8)) != nil ? try pages(file) : [try image(file)]
    }

    private static func image(_ file: Data) throws -> CGImage {
        guard let source = CGImageSourceCreateWithData(file as CFData, nil),
              let type = CGImageSourceGetType(source) as String?, imageTypes.contains(type),
              let facts = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any],
              let width = facts[kCGImagePropertyPixelWidth] as? Int, let height = facts[kCGImagePropertyPixelHeight] as? Int
        else { throw Refusal("unsupported_type") }
        guard width * height <= mostPixels else { throw Refusal("too_large") }
        let options: [CFString: Any] = [
            kCGImageSourceCreateThumbnailFromImageAlways: true,
            // Phones store the picture as the sensor saw it and note the rotation beside it.
            kCGImageSourceCreateThumbnailWithTransform: true,
            kCGImageSourceThumbnailMaxPixelSize: min(side, max(width, height)),
        ]
        guard let picture = CGImageSourceCreateThumbnailAtIndex(source, 0, options as CFDictionary) else { throw Refusal("unsupported_type") }
        return picture
    }

    private static func pages(_ file: Data) throws -> [CGImage] {
        guard let provider = CGDataProvider(data: file as CFData), let document = CGPDFDocument(provider) else { throw Refusal("unsupported_type") }
        guard document.isUnlocked || document.unlockWithPassword("") else { throw Refusal("encrypted") }
        guard document.numberOfPages <= mostPages else { throw Refusal("too_large") }
        return try (0 ..< document.numberOfPages).map { index in
            guard let page = document.page(at: index + 1) else { throw Refusal("unsupported_type") }
            return try draw(page)
        }
    }

    private static func draw(_ page: CGPDFPage) throws -> CGImage {
        let box = page.getBoxRect(.cropBox)
        let turned = page.rotationAngle % 180 != 0
        let size = turned ? CGSize(width: box.height, height: box.width) : box.size
        guard size.width >= 1, size.height >= 1 else { throw Refusal("unsupported_type") }
        let scale = CGFloat(side) / max(size.width, size.height)
        let width = Int(size.width * scale), height = Int(size.height * scale)
        guard width > 0, height > 0,
              let context = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue)
        else { throw Refusal("unsupported_type") }
        context.setFillColor(gray: 1, alpha: 1)
        context.fill(CGRect(x: 0, y: 0, width: width, height: height))
        context.interpolationQuality = .high
        context.scaleBy(x: scale, y: scale)
        // Turns and moves the page, but never enlarges it; the scale above does that.
        context.concatenate(page.getDrawingTransform(.cropBox, rect: CGRect(origin: .zero, size: size), rotate: 0, preserveAspectRatio: true))
        context.drawPDFPage(page)
        guard let picture = context.makeImage() else { throw Refusal("unsupported_type") }
        return picture
    }
}
