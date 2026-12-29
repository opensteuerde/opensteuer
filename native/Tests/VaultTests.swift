import Foundation
@testable import opensteuer
import Testing

struct VaultTests {
    private let folder = FileManager.default.temporaryDirectory.appending(path: "vault-\(UUID().uuidString)", directoryHint: .isDirectory)
    private var vault: Vault { Vault(folder: folder) }

    @Test func `nothing is there at first`() throws {
        #expect(try vault.read(.state) == nil)
        try vault.clear()
    }

    @Test func `a record is replaced as a whole and stays after a new start`() throws {
        try vault.write(Data(repeating: 1, count: 300_000), .state)
        try vault.write(Data([2, 3]), .state)
        try vault.write(Data([4]), .backup)
        let later = Vault(folder: folder)
        #expect(try later.read(.state) == Data([2, 3]))
        #expect(try later.read(.backup) == Data([4]))
        // The file beside the old one is gone, too.
        #expect(try FileManager.default.contentsOfDirectory(atPath: folder.path()).sorted() == ["backup", "state"])
        try later.clear()
        #expect(try later.read(.state) == nil)
    }

    @Test func `a write that fails leaves the old record and says so`() throws {
        try vault.write(Data([1]), .state)
        let path = folder.path(percentEncoded: false)
        try FileManager.default.setAttributes([.posixPermissions: 0o500], ofItemAtPath: path)
        defer { try? FileManager.default.setAttributes([.posixPermissions: 0o700], ofItemAtPath: path) }
        #expect(throws: (any Error).self) { try vault.write(Data([2]), .state) }
        #expect(try vault.read(.state) == Data([1]))
    }

    @Test func `a record that cannot be read is an error and not an empty device`() throws {
        try FileManager.default.createDirectory(at: folder.appending(path: "state"), withIntermediateDirectories: true)
        #expect(throws: (any Error).self) { try vault.read(.state) }
    }

    @Test func `it is part of the backup of the device`() throws {
        try vault.write(Data([1]), .state)
        for url in [folder, folder.appending(path: "state")] {
            #expect(try url.resourceValues(forKeys: [.isExcludedFromBackupKey]).isExcludedFromBackup != true)
        }
        #expect(try Vault.ofApp().folder.path().contains("Application%20Support/vault"))
    }

    @Test func `the feature speaks the language of the page`() async throws {
        let feature = VaultFeature(vault)
        func ask(_ header: String, _ content: Data = Data()) async throws -> Data? {
            var pieces = try await feature.handle(Data("\(header)\n".utf8) + content).makeAsyncIterator()
            return try await pieces.next()
        }
        #expect(try await ask(#"{"do":"read","key":"state"}"#) == Data([0]))
        #expect(try await ask(#"{"do":"write","key":"state"}"#, Data([10, 10, 7])) == Data([1]))
        #expect(try await ask(#"{"do":"read","key":"state"}"#) == Data([1, 10, 10, 7]))
        for wrong in [#"{"do":"write","key":"state"}"#, #"{"do":"read","key":"../state"}"#, #"{"do":"read"}"#, #"{"do":"clear","key":"state"}"#, "state"] {
            await #expect(throws: Refusal("invalid")) { try await ask(wrong) }
        }
        #expect(try await ask(#"{"do":"clear"}"#) == Data([1]))
        #expect(try await ask(#"{"do":"read","key":"state"}"#) == Data([0]))
    }
}
