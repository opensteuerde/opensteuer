import Foundation
import Testing
import WebKit

/// Not a test of anything: goes to the pages that stand in the App Store and has each of them photographed, in the real app
/// with the invented person of store/make_case.py. On a phone or tablet `store/shots.sh` puts that person into
/// the app before it starts, and takes the pictures.
@MainActor
struct ShotTests {
    private struct Shot {
        let name: String
        let path: String
        /// Words that stand on the page when it is ready.
        let ready: String
        /// A button that has to be pressed first.
        var press: String?
        var paper = false
    }

    /// The page about the device comes first: opening an interview counts as a change since the last backup.
    private static let shots = [
        Shot(name: "6-device", path: "/geraet", ready: "Zuletzt gesichert"),
        Shot(name: "1-result", path: "/uebersicht", ready: "€"),
        Shot(name: "2-year", path: "/fall/1/jahr", ready: "Angestellt"),
        Shot(name: "4-savings", path: "/fall/1/sparen", ready: "Noch möglich"),
        Shot(name: "5-filing", path: "/fall/1/abgeben", ready: "ELSTER", press: "Ohne Vergleich weiter"),
        Shot(name: "3-paper", path: "/fall/1/los?s=f:cert_a:s1", ready: "Bescheinigung", paper: true),
    ]

    @Test(.timeLimit(.minutes(10))) func `the pictures for the App Store`() async throws {
        let web = try #require(Self.webView())
        let folder = FileManager.default.temporaryDirectory.appending(path: "shots", directoryHint: .isDirectory)
        try? FileManager.default.removeItem(at: folder)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        #if os(macOS)
            NSApp.appearance = NSAppearance(named: .aqua)
            NSApp.activate()
            // Nothing moves in a window that is covered by others, so a colour on its way would stay there.
            _ = try await web.callAsyncJavaScript("document.head.append(Object.assign(document.createElement('style'), { textContent: '* { transition: none !important; animation: none !important }' }))", contentWorld: .page)
        #endif
        #if os(macOS)
            // Nobody but the app may write into its folder on a Mac, so it loads the person itself.
            try await loadPerson(into: web)
        #endif
        // The program starts first, and the first page with data needs it.
        try await wait(for: "Übersicht", in: web)
        for shot in Self.shots {
            try await go(to: shot.path, in: web)
            if let press = shot.press {
                try await self.press(press, in: web)
            }
            try await wait(for: shot.ready, in: web)
            if shot.paper { try await drop(on: web) }
            // Pictures fade in, and the bar with the clock takes the colour of the page.
            try await Task.sleep(for: .seconds(2))
            try await take(shot.name, of: web, into: folder)
        }
        try Data().write(to: folder.appending(path: "over"))
        #if os(macOS)
            // Nothing stays behind in the folder of this run.
            try await go(to: "/geraet", in: web)
            try await press("Alles auf diesem Gerät löschen", in: web)
            try await press("Alles löschen", in: web)
            try await Task.sleep(for: .seconds(2))
        #endif
    }

    private func go(to path: String, in web: WKWebView) async throws {
        _ = try await web.callAsyncJavaScript("history.pushState(null, '', path); dispatchEvent(new PopStateEvent('popstate')); scrollTo(0, 0)", arguments: ["path": path], contentWorld: .page)
    }

    /// Waits for the button, too.
    private func press(_ label: String, in web: WKWebView) async throws {
        let script = "const found = [...document.querySelectorAll('button')].find((b) => b.innerText.trim() === label); found?.click(); return Boolean(found)"
        let end = Date.now.addingTimeInterval(patience)
        while try await web.callAsyncJavaScript(script, arguments: ["label": label], contentWorld: .page) as? Bool != true {
            if Date.now > end { throw Missing(words: label, page: await text(of: web)) }
            try await Task.sleep(for: .milliseconds(200))
        }
        try await Task.sleep(for: .milliseconds(500))
    }

    private func wait(for words: String, in web: WKWebView) async throws {
        let end = Date.now.addingTimeInterval(patience)
        while true {
            let text = await text(of: web)
            if text.contains(words) { return }
            if Date.now > end { throw Missing(words: words, page: text) }
            try await Task.sleep(for: .milliseconds(200))
        }
    }

    private let patience: TimeInterval = 90

    private struct Missing: Error { let words, page: String }

    /// What stands on the page; empty while it loads.
    private func text(of web: WKWebView) async -> String {
        (try? await web.callAsyncJavaScript("return document.querySelector('main')?.innerText.length > 0 ? document.body.innerText : ''", contentWorld: .page) as? String) ?? ""
    }

    /// The way a person drops a file onto the window.
    private func drop(on web: WKWebView) async throws {
        let paper = try #require(Bundle(for: Here.self).url(forResource: "certificate", withExtension: "pdf"), "see store/README.md")
        _ = try await web.callAsyncJavaScript("""
            const files = new DataTransfer();
            files.items.add(new File([Uint8Array.from(atob(paper), (c) => c.charCodeAt(0))], 'Lohnsteuerbescheinigung.pdf', { type: 'application/pdf' }));
            document.body.dispatchEvent(new DragEvent('drop', { dataTransfer: files, bubbles: true, cancelable: true }));
            """, arguments: ["paper": Data(contentsOf: paper).base64EncodedString()], contentWorld: .page)
        try await wait(for: "Stimmt das so?", in: web)
    }

    private final class Here {}

    #if os(iOS)
        private static func webView() -> WKWebView? {
            let scene = UIApplication.shared.connectedScenes.first as? UIWindowScene
            return scene?.windows.first?.rootViewController?.view.subviews.compactMap { $0 as? WKWebView }.first
        }

        /// Asks for a picture of the whole screen with a file, and goes on when the file is gone.
        private func take(_ name: String, of _: WKWebView, into folder: URL) async throws {
            let request = folder.appending(path: "\(name).wanted")
            try Data().write(to: request)
            while FileManager.default.fileExists(atPath: request.path(percentEncoded: false)) { try await Task.sleep(for: .milliseconds(100)) }
        }
    #else
        private static func webView() -> WKWebView? {
            func first(in view: NSView?) -> WKWebView? {
                view.flatMap { $0 as? WKWebView ?? $0.subviews.lazy.compactMap(first).first }
            }
            return NSApp.windows.lazy.compactMap { first(in: $0.contentView) }.first
        }

        private func loadPerson(into web: WKWebView) async throws {
            let backup = try #require(Bundle(for: Here.self).url(forResource: "beispiel", withExtension: "opensteuer"), "see store/README.md")
            try await press("Überspringen", in: web)
            try await press("Verstanden, weiter", in: web)
            try await wait(for: "Für welches Jahr?", in: web)
            try await go(to: "/geraet", in: web)
            try await wait(for: "Sicherung laden", in: web)
            _ = try await web.callAsyncJavaScript("""
                const files = new DataTransfer();
                files.items.add(new File([Uint8Array.from(atob(backup), (c) => c.charCodeAt(0))], 'beispiel.opensteuer'));
                const input = document.querySelector('main input[type=file]');
                input.files = files.files;
                input.dispatchEvent(new Event('change', { bubbles: true }));
                """, arguments: ["backup": Data(contentsOf: backup).base64EncodedString()], contentWorld: .page)
            try await wait(for: "Mara", in: web)
        }

        /// The window as it is: its frame with the three buttons, and the page in it, which the system draws elsewhere.
        private func take(_ name: String, of web: WKWebView, into _: URL) async throws {
            let window = try #require(web.window)
            if window.frame.size != CGSize(width: 1240, height: 780) {
                window.setFrame(NSRect(origin: window.frame.origin, size: CGSize(width: 1240, height: 780)), display: true)
                try await Task.sleep(for: .seconds(1))
            }
            let wanted = WKSnapshotConfiguration()
            wanted.snapshotWidth = NSNumber(value: web.bounds.width * 2 / window.backingScaleFactor)
            let page = try await web.takeSnapshot(configuration: wanted)
            let inner = try await web.evaluateJavaScript("innerHeight") as? Double
            #expect(abs((inner ?? 0) - web.bounds.height) < 1, "the page does not fill the window")
            let size = web.bounds.size
            let picture = try Self.sheet(size)
            let bar = try #require(window.standardWindowButton(.closeButton)?.superview)
            let buttons = try Self.sheet(bar.bounds.size)
            bar.cacheDisplay(in: bar.bounds, to: buttons)
            NSGraphicsContext.saveGraphicsState()
            NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: picture)
            page.draw(in: NSRect(origin: .zero, size: size))
            buttons.draw(in: NSRect(x: 0, y: size.height - bar.bounds.height, width: bar.bounds.width, height: bar.bounds.height), from: .zero, operation: .sourceOver, fraction: 1, respectFlipped: false, hints: nil)
            NSGraphicsContext.restoreGraphicsState()
            Attachment.record([UInt8](try #require(picture.representation(using: .png, properties: [:]))), named: "\(name).png")
        }

        /// Empty, with two dots per point.
        private static func sheet(_ size: CGSize) throws -> NSBitmapImageRep {
            let sheet = try #require(NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: Int(size.width * 2), pixelsHigh: Int(size.height * 2), bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0))
            sheet.size = size
            return sheet
        }
    #endif
}
