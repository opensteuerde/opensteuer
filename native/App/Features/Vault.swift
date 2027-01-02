import Foundation

/// The data of the person as files: each record is replaced as a whole or not at all, is encrypted while the device is locked,
/// and is part of the backup of the device. What is inside is up to the page (web/src/browser/vault-native.ts).
struct Vault: Sendable {
    enum Key: String, Decodable, CaseIterable {
        case state
        case backup
    }

    let folder: URL

    static func ofApp() throws -> Vault {
        let support = try FileManager.default.url(for: .applicationSupportDirectory, in: .userDomainMask, appropriateFor: nil, create: true)
        return Vault(folder: support.appending(path: "vault", directoryHint: .isDirectory))
    }

    private func file(_ key: Key) -> URL {
        folder.appending(path: key.rawValue, directoryHint: .notDirectory)
    }

    /// Nil only if there is no such record. A record that cannot be read is an error, never an empty device.
    func read(_ key: Key) throws -> Data? {
        do {
            return try Data(contentsOf: file(key))
        } catch let error as CocoaError where error.code == .fileReadNoSuchFile {
            return nil
        }
    }

    /// Returns when the record is on the disk: written beside the old one, flushed, then put in its place in one step.
    func write(_ content: Data, _ key: Key) throws {
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true, attributes: [.protectionKey: FileProtectionType.complete])
        let new = folder.appending(path: "\(key.rawValue).new", directoryHint: .notDirectory)
        try content.write(to: new, options: .completeFileProtection)
        try flush(new)
        guard rename(new.path(percentEncoded: false), file(key).path(percentEncoded: false)) == 0 else { throw POSIXError(.init(rawValue: errno) ?? .EIO) }
        try flush(folder)
    }

    func clear() throws {
        for key in Key.allCases where FileManager.default.fileExists(atPath: file(key).path(percentEncoded: false)) {
            try FileManager.default.removeItem(at: file(key))
        }
        try? FileManager.default.removeItem(at: folder)
    }

    private func flush(_ url: URL) throws {
        let descriptor = open(url.path(percentEncoded: false), O_RDONLY)
        guard descriptor >= 0 else { throw POSIXError(.init(rawValue: errno) ?? .EIO) }
        defer { close(descriptor) }
        // Not every volume knows the stronger of the two.
        guard fcntl(descriptor, F_FULLFSYNC) == 0 || fsync(descriptor) == 0 else { throw POSIXError(.init(rawValue: errno) ?? .EIO) }
    }
}

/// An actor, so that one request ends before the next one begins.
actor VaultFeature: Feature {
    static let name = "vault"
    static let largestRequest = 220_000_000

    private struct Header: Decodable {
        enum Order: String, Decodable { case read, write, clear }
        let `do`: Order
        let key: Vault.Key?
    }

    private let vault: Vault

    init(_ vault: Vault) {
        self.vault = vault
    }

    /// `read` answers with a byte 1 and the record, or with a byte 0 if there is none. Everything else answers with a byte 1.
    func handle(_ request: Data) async throws -> AsyncThrowingStream<Data, Error> {
        let request = try HeadedRequest<Header>(request)
        switch (request.header.do, request.header.key) {
        case let (.read, key?):
            guard let content = try vault.read(key) else { return .one(Data([0])) }
            return .one(Data([1]) + content)
        case let (.write, key?):
            // An empty record can only be a mistake.
            guard !request.content.isEmpty || key == .backup else { throw Refusal("invalid") }
            try vault.write(request.content, key)
        case (.clear, nil):
            try vault.clear()
            #if os(iOS)
                // Papers somebody opened belong to what is erased.
                Copies.ofApp.clear()
            #endif
        default:
            throw Refusal("invalid")
        }
        return .one(Data([1]))
    }
}
