#if os(macOS)
    import SwiftUI
    import WebKit

    @main
    struct MacApp: App {
        @State private var shell = MacShell()

        var body: some Scene {
            Window("opensteuer", id: "main") {
                ShellView(shell: shell)
                    .frame(minWidth: 420, minHeight: 560)
                    .ignoresSafeArea()
            }
            .defaultSize(width: 1240, height: 860)
            .commands {
                CommandGroup(replacing: .newItem) {}
                CommandGroup(replacing: .help) {}
                CommandGroup(before: .toolbar) {
                    Button("Zurück") { shell.webView?.goBack() }.keyboardShortcut("[")
                    Button("Vorwärts") { shell.webView?.goForward() }.keyboardShortcut("]")
                    Divider()
                    Button("Text größer") { shell.zoom(by: 1) }.keyboardShortcut("+")
                    Button("Text kleiner") { shell.zoom(by: -1) }.keyboardShortcut("-")
                    Button("Normale Größe") { shell.zoom(by: nil) }.keyboardShortcut("0")
                    Divider()
                }
            }
        }
    }

    @MainActor
    final class MacShell {
        let shell: Shell?
        private var themeColor: NSKeyValueObservation?
        private static let sizes: [CGFloat] = [0.8, 0.9, 1, 1.15, 1.3, 1.5, 1.75, 2]

        var webView: WKWebView? { shell?.webView }

        init() {
            guard let vault = try? Vault.ofApp(), let page = Bundle.main.url(forResource: "Page", withExtension: nil) else {
                shell = nil
                return
            }
            let shell = Shell(vault: vault, page: page)
            shell.webView.underPageBackgroundColor = NSColor(resource: .ground)
            self.shell = shell
            shell.start()
        }

        func zoom(by steps: Int?) {
            guard let webView else { return }
            let now = Self.sizes.firstIndex(of: webView.pageZoom) ?? 2
            webView.pageZoom = steps.map { Self.sizes[min(Self.sizes.count - 1, max(0, now + $0))] } ?? 1
        }

        /// The title bar takes the colour of the page below it.
        func join(_ window: NSWindow) {
            guard let shell, shell.screen.window !== window else { return }
            shell.screen.window = window
            window.titlebarAppearsTransparent = true
            window.titleVisibility = .hidden
            window.backgroundColor = NSColor(resource: .ground)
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

    /// Keeps the page below the title bar.
    private final class Holder: NSView {
        private let shell: MacShell

        init(_ shell: MacShell) {
            self.shell = shell
            super.init(frame: .zero)
            guard let web = shell.webView else { return }
            web.translatesAutoresizingMaskIntoConstraints = false
            addSubview(web)
            NSLayoutConstraint.activate([
                web.topAnchor.constraint(equalTo: safeAreaLayoutGuide.topAnchor),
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
