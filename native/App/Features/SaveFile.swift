import SwiftUI
import UniformTypeIdentifiers

/// Hands a file to the person: the share sheet on a phone or tablet, a save dialog on a Mac.
struct SaveFile: Feature {
    static let name = "save"
    static let largestRequest = 220_000_000

    private struct Header: Decodable {
        let name: String
        /// The button that was pressed: left, top, width, height in the page.
        let at: [Double]?

        var button: CGRect? {
            guard let at, at.count == 4, at.allSatisfy(\.isFinite) else { return nil }
            return CGRect(x: at[0], y: at[1], width: at[2], height: at[3])
        }
    }

    let screen: Screen

    /// Answers with a byte 1 if the file went somewhere, 0 if the person closed the sheet.
    func handle(_ request: Data) async throws -> AsyncThrowingStream<Data, Error> {
        let request = try HeadedRequest<Header>(request)
        guard let name = Self.cleaned(request.header.name) else { throw Refusal("invalid") }
        let folder = FileManager.default.temporaryDirectory.appending(path: UUID().uuidString, directoryHint: .isDirectory)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        let file = folder.appending(path: name, directoryHint: .notDirectory)
        try request.content.write(to: file, options: .completeFileProtection)
        return .one(Data([try await screen.save(file, at: request.header.button) ? 1 : 0]))
    }

    /// A plain file name with an ending the program really writes; nil for everything else.
    static func cleaned(_ name: String) -> String? {
        let allowed = CharacterSet.alphanumerics.union(.init(charactersIn: "-_. "))
        guard (1 ... 120).contains(name.count), !name.hasPrefix("."), name.unicodeScalars.allSatisfy(allowed.contains),
              ["opensteuer", "json", "pdf"].contains(URL(filePath: name).pathExtension)
        else { return nil }
        return name
    }
}
