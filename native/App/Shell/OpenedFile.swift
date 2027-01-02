import Foundation
import UniformTypeIdentifiers

extension UTType {
    /// A backup of everything on this device (`UTExportedTypeDeclarations` in native/project.yml).
    static let opensteuerBackup = UTType(exportedAs: "de.opensteuer.backup")
}

/// A file that came from outside: opened in Files or Mail, chosen in a menu, dropped on the icon in the Dock.
enum OpenedFile {
    /// What the page takes; the endings are those of `CFBundleDocumentTypes`.
    static let types: [UTType] = [.opensteuerBackup, .pdf, .jpeg, .png, .heic]
    /// The page refuses larger backups itself and says so.
    static let largest = 220_000_000

    /// Nil for what cannot be read. On an iPhone or iPad the system hands over a copy, which goes again in any case.
    static func order(_ url: URL) async -> Order? {
        guard url.isFileURL else { return nil }
        #if os(iOS)
            defer { Copies.ofApp.remove(url) }
        #endif
        let access = url.startAccessingSecurityScopedResource()
        defer { if access { url.stopAccessingSecurityScopedResource() } }
        let content = await Task.detached { () -> Data? in
            guard let size = try? url.resourceValues(forKeys: [.fileSizeKey]).fileSize, size <= largest else { return nil }
            return try? Data(contentsOf: url)
        }.value
        guard let content else { return nil }
        let type = UTType(filenameExtension: url.pathExtension)?.preferredMIMEType ?? "application/octet-stream"
        return .file(name: url.lastPathComponent, type: type, content: content)
    }
}

#if os(iOS)
    /// The copies of papers and backups the system puts into the container of the app. A Mac makes none: there every file is the
    /// one of the person, and nothing here may touch it.
    struct Copies: Sendable {
        /// Only these two folders, both inside the container.
        let folders: [URL]

        static let ofApp = Copies(folders: [.temporaryDirectory, .documentsDirectory.appending(path: "Inbox", directoryHint: .isDirectory)])

        private static func real(_ url: URL) -> URL {
            url.resolvingSymlinksInPath().standardizedFileURL
        }

        /// Where the file really lies, if that is inside one of the folders. What its own folder is called says nothing.
        func inside(_ url: URL) -> URL? {
            let file = Self.real(url)
            return folders.contains { folder in
                let parts = Self.real(folder).pathComponents
                return file.pathComponents.count > parts.count && file.pathComponents.starts(with: parts)
            } ? file : nil
        }

        func remove(_ url: URL) {
            guard let file = inside(url) else { return }
            try? FileManager.default.removeItem(at: file)
        }

        /// Everything an earlier run left behind, also what the web view copied for a photo somebody chose. `kept` are the files
        /// the app was started with.
        func clear(except kept: [URL] = []) {
            let kept = kept.map { Self.real($0).pathComponents }
            for folder in folders {
                for left in (try? FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)) ?? [] {
                    let parts = Self.real(left).pathComponents
                    if !kept.contains(where: { $0.starts(with: parts) }) { try? FileManager.default.removeItem(at: left) }
                }
            }
        }
    }
#endif
