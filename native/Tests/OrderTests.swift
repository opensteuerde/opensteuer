import Foundation
@testable import opensteuer
import Testing

@MainActor
struct OrderTests {
    private func parts(_ message: Data) throws -> (header: [String: String], content: Data) {
        let end = try #require(message.firstIndex(of: 0x0A))
        let header = try #require(try JSONSerialization.jsonObject(with: message[..<end]) as? [String: String])
        return (header, Data(message[message.index(after: end)...]))
    }

    @Test func `what was asked before there is a page waits for it, in order`() async throws {
        let orders = Orders()
        orders.give(.go("/uebersicht"))
        orders.give(.help)
        var page = orders.listen().makeAsyncIterator()
        #expect(try parts(#require(await page.next(isolation: MainActor.shared))).header == ["do": "go", "path": "/uebersicht"])
        #expect(try parts(#require(await page.next(isolation: MainActor.shared))).header == ["do": "help"])
        orders.give(.go("/start"))
        #expect(try parts(#require(await page.next(isolation: MainActor.shared))).header["path"] == "/start")
    }

    @Test func `a page that starts again takes over, and nothing is heard twice`() async throws {
        let orders = Orders()
        var old = orders.listen().makeAsyncIterator()
        var new = orders.listen().makeAsyncIterator()
        orders.give(.help)
        #expect(try await old.next(isolation: MainActor.shared) == nil)
        #expect(try await new.next(isolation: MainActor.shared) != nil)
    }

    /// A new folder that goes with the test.
    private func folder(_ path: String, in place: URL = .temporaryDirectory) throws -> URL {
        let folder = place.appending(path: path, directoryHint: .isDirectory)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        return folder
    }

    private func write(_ name: String, in folder: URL, _ content: Data = Data("%PDF".utf8)) throws -> URL {
        let file = folder.appending(path: name, directoryHint: .notDirectory)
        try content.write(to: file)
        return file
    }

    private func exists(_ url: URL) -> Bool {
        FileManager.default.fileExists(atPath: url.path(percentEncoded: false))
    }

    @Test func `an opened file arrives with its bytes, its name and its kind`() async throws {
        let place = try folder(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: place) }
        let content = Data([0x25, 0x0A, 0x00, 0xFF, 0x0A])
        let order = try #require(await OpenedFile.order(write("Bescheinigung 2025.pdf", in: place, content)))
        #expect(try parts(order.message) == (["do": "file", "name": "Bescheinigung 2025.pdf", "type": "application/pdf"], content))
        #expect(await OpenedFile.order(place.appending(path: "missing.pdf")) == nil)
        #expect(await OpenedFile.order(Website.home) == nil)
    }

    @Test func `a file of the person stays, also in a folder called Inbox`() async throws {
        // On a Mac every file is one of the person, wherever it lies.
        #if os(macOS)
            let place = try folder(UUID().uuidString)
        #else
            let place = try folder(UUID().uuidString, in: .applicationSupportDirectory)
        #endif
        defer { try? FileManager.default.removeItem(at: place) }
        let file = try write("a.pdf", in: folder("Inbox", in: place))
        #expect(await OpenedFile.order(file) != nil)
        #expect(exists(file))
    }

    #if os(iOS)
        @Test func `a copy of the system goes, whatever its folder is called, also when it cannot be read`() async throws {
            let copy = try write("a.pdf", in: folder("\(UUID().uuidString)/de.example-Something"))
            #expect(await OpenedFile.order(copy) != nil)
            #expect(!exists(copy))
            let inbox = try write("b.pdf", in: folder("Inbox", in: .documentsDirectory))
            #expect(await OpenedFile.order(inbox) != nil)
            #expect(!exists(inbox))
            // A folder has a size but no content to read.
            let unreadable = try folder("\(UUID().uuidString)/c.pdf")
            #expect(await OpenedFile.order(unreadable) == nil)
            #expect(!exists(unreadable))
        }

        @Test func `a way out of the folder of copies is no copy`() throws {
            let place = try folder(UUID().uuidString, in: .applicationSupportDirectory)
            defer { try? FileManager.default.removeItem(at: place) }
            let copies = try Copies(folders: [folder("copies", in: place)])
            let own = try write("own.pdf", in: place)
            let link = copies.folders[0].appending(path: "link.pdf")
            try FileManager.default.createSymbolicLink(at: link, withDestinationURL: own)
            for way in [link, copies.folders[0].appending(path: "../own.pdf"), copies.folders[0], place.appending(path: "copies-of-mine/a.pdf")] {
                #expect(copies.inside(way) == nil, "\(way)")
                copies.remove(way)
            }
            #expect(exists(own) && exists(copies.folders[0]))
        }

        @Test func `what was left behind goes, but not the file the app starts with`() throws {
            let place = try folder(UUID().uuidString, in: .applicationSupportDirectory)
            defer { try? FileManager.default.removeItem(at: place) }
            let copies = try Copies(folders: [folder("copies", in: place)])
            let old = try write("old.pdf", in: folder("some-Inbox", in: copies.folders[0]))
            let new = try write("new.pdf", in: folder("other-Inbox", in: copies.folders[0]))
            copies.clear(except: [new])
            #expect(!exists(old) && exists(new))
            copies.clear()
            #expect(!exists(new))
        }

        @Test func `erasing all data erases the copies as well`() async throws {
            let place = try folder(UUID().uuidString, in: .applicationSupportDirectory)
            defer { try? FileManager.default.removeItem(at: place) }
            let copy = try write("a.pdf", in: folder(UUID().uuidString))
            _ = try await VaultFeature(Vault(folder: place)).handle(Data("{\"do\":\"clear\"}\n".utf8))
            #expect(!exists(copy))
        }
    #endif

    @Test func `the kind of a backup is known to the system`() {
        #expect(OpenedFile.types.first?.preferredFilenameExtension == "opensteuer")
        #expect(OpenedFile.types.first?.isDeclared == true)
    }

    @Test func `text grows and shrinks in steps and stops at the ends`() {
        #expect(Sizes.from(1, by: 1) == 1.15)
        #expect(Sizes.from(1.2, by: -1) == 1.15)
        #expect(Sizes.from(2, by: 1) == 2)
        #expect(Sizes.from(0.8, by: -1) == 0.8)
        #expect(Sizes.from(1.5, by: nil) == 1)
    }
}
