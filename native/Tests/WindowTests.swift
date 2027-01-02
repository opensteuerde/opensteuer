#if os(macOS)
    import AppKit
    import Testing
    import WebKit
    @testable import opensteuer

    /// The window and the menus of the app these tests run in.
    @MainActor
    @Suite(.serialized)
    struct WindowTests {
        private static func window() async throws -> NSWindow {
            for _ in 0 ..< 100 {
                if let window = NSApp.windows.first(where: { $0.identifier?.rawValue.hasPrefix("main") == true }) { return window }
                try await Task.sleep(for: .milliseconds(100))
            }
            throw CancellationError()
        }

        private static func items(of menu: NSMenu?) -> [NSMenuItem] {
            (menu?.items ?? []).flatMap { [$0] + items(of: $0.submenu) }
        }

        private static func page(in view: NSView?) -> WKWebView? {
            view.flatMap { $0 as? WKWebView ?? $0.subviews.lazy.compactMap(page).first }
        }

        @Test func `every command of the app stands in the menu bar`() async throws {
            _ = try await Self.window()
            let titles = Self.items(of: NSApp.mainMenu).map(\.title)
            for title in [
                "Über opensteuer", "Einstellungen …", "Neue Steuererklärung", "Sicherung öffnen …", "Sicherung speichern …", "Fenster schließen", "Drucken …",
                "Text größer", "Normale Größe", "Zurück", "Übersicht", "Frag Batzi", "Hilfe im Internet",
            ] {
                #expect(titles.contains(title))
            }
        }

        @Test func `no two commands share their keys`() async throws {
            _ = try await Self.window()
            let keys = Self.items(of: NSApp.mainMenu).filter { !$0.keyEquivalent.isEmpty && !$0.isAlternate }
                .map { "\($0.keyEquivalentModifierMask.rawValue) \($0.keyEquivalent)" }
            #expect(Dictionary(grouping: keys) { $0 }.filter { $1.count > 1 }.keys.sorted() == [])
        }

        @Test func `the window cannot become too small for the page`() async throws {
            let window = try await Self.window()
            #expect(window.contentMinSize.width >= 420 || window.minSize.width >= 420)
            #expect(window.contentMinSize.height >= 560 || window.minSize.height >= 560)
        }

        @Test func `a command brings a closed window back`() async throws {
            let window = try await Self.window()
            window.close()
            #expect(!window.isVisible)
            let command = try #require(Self.items(of: NSApp.mainMenu).first { $0.title == "opensteuer" && $0.submenu == nil })
            try #require(command.menu).performActionForItem(at: #require(command.menu).index(of: command))
            for _ in 0 ..< 50 where !NSApp.windows.contains(where: { $0.isVisible && $0.contentView != nil && $0.identifier?.rawValue.hasPrefix("main") == true }) {
                try await Task.sleep(for: .milliseconds(100))
            }
            let again = try await Self.window()
            #expect(again.isVisible)
            #expect(Self.page(in: again.contentView) != nil, "the page is not in the window")
        }

        /// The sandbox keeps the dialog away without a word if the app has no right to print.
        @Test(.timeLimit(.minutes(1))) func `printing asks for the printer and comes to an end`() async throws {
            let window = try await Self.window()
            let screen = Screen()
            screen.window = window
            screen.webView = Self.page(in: window.contentView)
            let printing = Task { try await screen.print() }
            for _ in 0 ..< 200 where window.attachedSheet == nil { try await Task.sleep(for: .milliseconds(100)) }
            try window.endSheet(#require(window.attachedSheet), returnCode: .cancel)
            try await printing.value
        }
    }
#endif
