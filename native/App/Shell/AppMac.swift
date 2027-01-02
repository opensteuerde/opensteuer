#if os(macOS)
    import SwiftUI
    import WebKit

    @main
    struct MacApp: App {
        @NSApplicationDelegateAdaptor private var delegate: MacDelegate
        @Environment(\.openWindow) private var openWindow

        private var shell: MacShell { delegate.shell }

        var body: some Scene {
            Window("opensteuer", id: "main") {
                ShellView(shell: shell)
                    .frame(minWidth: 420, minHeight: 560)
                    .ignoresSafeArea()
            }
            // The title stays away, its three buttons stand on the page.
            .windowStyle(.hiddenTitleBar)
            .defaultSize(width: 1240, height: 860)
            .commands {
                CommandGroup(replacing: .appInfo) {
                    Button("Über opensteuer") { MacShell.showAbout() }
                }
                CommandGroup(replacing: .appSettings) {
                    Button("Einstellungen …") { ask(Place.device.order) }.keyboardShortcut(",")
                }
                CommandGroup(replacing: .newItem) {
                    Button("Neue Steuererklärung") { ask(Place.start.order) }.keyboardShortcut("n")
                    Button("Sicherung öffnen …") {
                        openWindow(id: "main")
                        shell.chooseBackup()
                    }.keyboardShortcut("o")
                }
                CommandGroup(replacing: .saveItem) {
                    Button("Sicherung speichern …") { ask(Place.device.order) }.keyboardShortcut("s")
                    Divider()
                    Button("Fenster schließen") { NSApp.keyWindow?.performClose(nil) }.keyboardShortcut("w")
                }
                CommandGroup(replacing: .printItem) {
                    Button("Drucken …") { shell.printPage() }.keyboardShortcut("p")
                }
                CommandGroup(before: .toolbar) {
                    Button("Text größer") { shell.zoom(by: 1) }.keyboardShortcut("+")
                    Button("Text kleiner") { shell.zoom(by: -1) }.keyboardShortcut("-")
                    Button("Normale Größe") { shell.zoom(by: nil) }.keyboardShortcut("0")
                    Divider()
                }
                CommandMenu("Gehe zu") {
                    Button("Zurück") { shell.webView?.goBack() }.keyboardShortcut("[")
                    Button("Vorwärts") { shell.webView?.goForward() }.keyboardShortcut("]")
                    Divider()
                    Button("Übersicht") { ask(Place.overview.order) }.keyboardShortcut("1")
                    Button("Personen") { ask(Place.people.order) }.keyboardShortcut("2")
                    Button("Dieses Gerät") { ask(Place.device.order) }.keyboardShortcut("3")
                    Button("Begriffe") { ask(Place.terms.order) }.keyboardShortcut("4")
                }
                CommandGroup(before: .windowArrangement) {
                    Button("opensteuer") { openWindow(id: "main") }
                    Divider()
                }
                CommandGroup(replacing: .help) {
                    Button("Frag Batzi") { ask(.help) }.keyboardShortcut("?")
                    Divider()
                    Link("Hilfe im Internet", destination: Website.help)
                    Link("Datenschutz", destination: Website.privacy)
                }
            }
        }

        /// The window may be closed while the menu is still there.
        private func ask(_ order: Order) {
            openWindow(id: "main")
            shell.orders?.give(order)
        }
    }

    @MainActor
    final class MacDelegate: NSObject, NSApplicationDelegate {
        let shell = MacShell()

        func applicationWillFinishLaunching(_: Notification) {
            // One window without tabs, so the menus for them go.
            NSWindow.allowsAutomaticWindowTabbing = false
        }

        func application(_: NSApplication, open urls: [URL]) {
            shell.shell?.open(urls)
        }

        func applicationShouldTerminateAfterLastWindowClosed(_: NSApplication) -> Bool {
            false
        }
    }

    @MainActor
    final class MacShell {
        let shell: Shell?
        private var themeColor: NSKeyValueObservation?
        private static let size = "textSize"

        var webView: WKWebView? { shell?.webView }
        var orders: Orders? { shell?.orders }

        init() {
            guard let vault = try? Vault.ofApp(), let page = Bundle.main.url(forResource: "Page", withExtension: nil) else {
                shell = nil
                return
            }
            let shell = Shell(vault: vault, page: page)
            shell.webView.underPageBackgroundColor = NSColor(resource: .ground)
            let size = UserDefaults.standard.double(forKey: Self.size)
            if let known = Sizes.all.first(where: { $0 == size }) { shell.webView.pageZoom = known }
            self.shell = shell
            WaitingIntents.shared.orders = shell.orders
            shell.start()
        }

        func zoom(by steps: Int?) {
            guard let webView else { return }
            webView.pageZoom = Sizes.from(webView.pageZoom, by: steps)
            UserDefaults.standard.set(webView.pageZoom, forKey: Self.size)
        }

        func printPage() {
            Task { try? await shell?.screen.print() }
        }

        func chooseBackup() {
            let panel = NSOpenPanel()
            panel.allowedContentTypes = [.opensteuerBackup]
            panel.message = "Wähl deine Sicherung aus."
            panel.prompt = "Öffnen"
            let done = { [weak self] (answer: NSApplication.ModalResponse) in
                if answer == .OK { self?.shell?.open(panel.urls) }
            }
            if let window = shell?.screen.window, window.isVisible { panel.beginSheetModal(for: window, completionHandler: done) } else { panel.begin(completionHandler: done) }
        }

        static func showAbout() {
            let middle = NSMutableParagraphStyle()
            middle.alignment = .center
            middle.paragraphSpacing = 6
            let look: [NSAttributedString.Key: Any] = [.font: NSFont.systemFont(ofSize: NSFont.smallSystemFontSize), .foregroundColor: NSColor.secondaryLabelColor, .paragraphStyle: middle]
            let text = NSMutableAttributedString(string: "Steuererklärung auf deinem Gerät.\n", attributes: look)
            text.append(NSAttributedString(string: "opensteuer.de", attributes: look.merging([.link: Website.home]) { $1 }))
            NSApp.activate()
            NSApp.orderFrontStandardAboutPanel(options: [.credits: text])
        }

        /// The page reaches up to the edge, below the three buttons, so a step keeps its colour over the whole height. It leaves
        /// room for them itself (`--safe-top` in web/src/browser/app-shell.css).
        func join(_ window: NSWindow) {
            guard let shell, shell.screen.window !== window else { return }
            shell.screen.window = window
            window.backgroundColor = NSColor(resource: .ground)
            window.setFrameAutosaveName("main")
            themeColor = shell.webView.observe(\.themeColor, options: .initial) { web, _ in
                MainActor.assumeIsolated { window.backgroundColor = web.themeColor ?? NSColor(resource: .ground) }
            }
        }
    }

    private struct ShellView: NSViewRepresentable {
        let shell: MacShell

        func makeNSView(context _: Context) -> NSView {
            Holder(shell)
        }

        func updateNSView(_: NSView, context _: Context) {}
    }

    /// The page in its window.
    private final class Holder: NSView {
        private let shell: MacShell

        init(_ shell: MacShell) {
            self.shell = shell
            super.init(frame: .zero)
            guard let web = shell.webView else { return }
            web.translatesAutoresizingMaskIntoConstraints = false
            addSubview(web)
            NSLayoutConstraint.activate([
                web.topAnchor.constraint(equalTo: topAnchor),
                web.leadingAnchor.constraint(equalTo: leadingAnchor),
                web.trailingAnchor.constraint(equalTo: trailingAnchor),
                web.bottomAnchor.constraint(equalTo: bottomAnchor),
            ])
        }

        @available(*, unavailable)
        required init?(coder _: NSCoder) {
            fatalError("not in a storyboard")
        }

        override func viewDidMoveToWindow() {
            super.viewDidMoveToWindow()
            if let window { shell.join(window) }
        }
    }
#endif
