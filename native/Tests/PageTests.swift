import Foundation
@testable import opensteuer
import Testing
import WebKit

struct PageTests {
    private let page = Bundle.main.url(forResource: "Page", withExtension: nil)!

    private func file(_ address: String) -> String? {
        PageFiles.file(for: URL(string: address)!, in: page)?.lastPathComponent
    }

    @Test func `the addresses of the app get the page, files get themselves`() {
        #expect(file("opensteuer://app/") == "index.html")
        #expect(file("opensteuer://app/fall/1/los?s=f%3Acert_a") == "index.html")
        #expect(file("opensteuer://app/sender.html") == "sender.html")
        #expect(file("opensteuer://app/assets") == "index.html")
        #expect(file("opensteuer://app/assets/missing.js") == nil)
    }

    @Test func `nothing outside of the page is served`() {
        for address in ["opensteuer://app/../Info.plist", "opensteuer://app/%2e%2e/Info.plist", "opensteuer://app/assets%2f..%2f..%2fInfo.plist", "opensteuer://other/sender.html", "https://app/sender.html", "file:///etc/hosts"] {
            let found = PageFiles.file(for: URL(string: address)!, in: page)
            #expect(found == nil || found!.path().hasPrefix(page.path()), "\(address)")
            #expect(found?.lastPathComponent != "Info.plist" && found?.lastPathComponent != "hosts")
        }
    }

    @Test func `modules and WebAssembly come with their type`() {
        #expect(PageFiles.type(of: URL(filePath: "/a/pyodide.mjs")) == "text/javascript")
        #expect(PageFiles.type(of: URL(filePath: "/a/index.js")) == "text/javascript")
        #expect(PageFiles.type(of: URL(filePath: "/a/a.css")) == "text/css")
        #expect(PageFiles.type(of: URL(filePath: "/a/a.woff2")) == "font/woff2")
    }

    @MainActor
    @Test func `only addresses for people open outside`() {
        #expect(Shell.mayOpenOutside(URL(string: "https://www.elster.de")!))
        #expect(!Shell.mayOpenOutside(URL(string: "file:///etc/hosts")!))
        #expect(!Shell.mayOpenOutside(URL(string: "tel:110")!))
    }

    @Test func `files to save have plain names`() {
        #expect(SaveFile.cleaned("opensteuer-2026-12-23.opensteuer") != nil)
        #expect(SaveFile.cleaned("Steuererklaerung-2025.pdf") != nil)
        #expect(SaveFile.cleaned("opensteuer-jörg-2025.json") != nil)
        for name in ["", "../a.pdf", "a/b.pdf", ".hidden.pdf", "program.sh", "a", String(repeating: "a", count: 200) + ".pdf"] {
            #expect(SaveFile.cleaned(name) == nil, "\(name)")
        }
    }

    /// What the page relies on, asked in the real web view with the real page.
    @MainActor
    @Test(.timeLimit(.minutes(2))) func `the page may encrypt, but not reach other servers or lend the app to a frame`() async throws {
        let folder = FileManager.default.temporaryDirectory.appending(path: UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: folder) }
        let shell = Shell(vault: Vault(folder: folder), page: page)
        shell.start()
        while shell.webView.isLoading || shell.webView.url == nil { try await Task.sleep(for: .milliseconds(100)) }
        let found = try await shell.webView.callAsyncJavaScript("""
            const blocked = new Promise((done) => addEventListener('securitypolicyviolation', (e) => done(e.effectiveDirective), { once: true }));
            const fetched = await fetch('https://example.org/').then(() => 'reached', () => 'refused');
            const frame = document.createElement('iframe');
            frame.src = '/sender.html';
            await new Promise((done) => { frame.onload = done; document.body.append(frame); });
            const inside = frame.contentWindow;
            const violated = new Promise((done) => inside.addEventListener('securitypolicyviolation', (e) => done(e.effectiveDirective), { once: true }));
            inside.fetch(location.origin + '/index.html').catch(() => null);
            const ask = inside.webkit.messageHandlers.opensteuer;
            const message = { do: 'start', id: crypto.randomUUID(), feature: 'available', request: '' };
            const answer = await ask.postMessage(message).then(() => 'answered', (e) => String(e.message ?? e));
            return {
                secure: String(isSecureContext),
                digest: String((await crypto.subtle.digest('SHA-256', new Uint8Array(1))).byteLength),
                fetched, blocked: await blocked, frame: answer, frameBlocked: await violated,
            };
            """, contentWorld: .page) as? [String: String]
        #expect(found == ["secure": "true", "digest": "32", "fetched": "refused", "blocked": "connect-src", "frame": "refused", "frameBlocked": "connect-src"])
    }
}
