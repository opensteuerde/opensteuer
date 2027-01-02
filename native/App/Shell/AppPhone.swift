#if os(iOS)
    import UIKit
    import UniformTypeIdentifiers
    import WebKit

    // UIKit and not a SwiftUI `App`, because the bar with the clock has to change between dark and light text with the page, and
    // SwiftUI does not let a view decide that without changing the colours of the page as well.
    @main
    final class AppDelegate: UIResponder, UIApplicationDelegate {
        /// The menus of an iPad, and what it shows while somebody holds the command key.
        override func buildMenu(with builder: any UIMenuBuilder) {
            super.buildMenu(with: builder)
            guard builder.system == .main else { return }
            // One window with one page: what does not fit that goes.
            for gone in [UIMenu.Identifier.newScene, .openRecent, .document, .format, .help, .toolbar, .sidebar] { builder.remove(menu: gone) }
            builder.insertChild(UIMenu(options: .displayInline, children: [
                command("Neue Steuererklärung", #selector(ShellController.startNew), "n"),
                command("Sicherung öffnen …", #selector(ShellController.openBackup), "o"),
                command("Sicherung speichern …", #selector(ShellController.saveBackup), "s"),
            ]), atStartOfMenu: .file)
            builder.replaceChildren(ofMenu: .print) { _ in [command("Drucken …", #selector(ShellController.printPage), "p")] }
            builder.insertChild(UIMenu(options: .displayInline, children: [
                command("Zurück", #selector(ShellController.back), "["),
                command("Vorwärts", #selector(ShellController.forward), "]"),
            ]), atStartOfMenu: .view)
            builder.insertChild(UIMenu(options: .displayInline, children: [
                command("Text größer", #selector(ShellController.larger), "+"),
                command("Text kleiner", #selector(ShellController.smaller), "-"),
                command("Normale Größe", #selector(ShellController.usualSize), "0"),
            ]), atEndOfMenu: .view)
            builder.insertSibling(UIMenu(title: "Gehe zu", children: [
                command("Übersicht", #selector(ShellController.goOverview), "1"),
                command("Personen", #selector(ShellController.goPeople), "2"),
                // The comma belongs to the system here: it leads to the permissions in Settings.
                command("Dieses Gerät", #selector(ShellController.goDevice), "3"),
            ]), afterMenu: .view)
            builder.insertSibling(UIMenu(title: "Hilfe", children: [
                command("Frag Batzi", #selector(ShellController.help), "b"),
                command("Begriffe", #selector(ShellController.goTerms), "4"),
                UIAction(title: "Hilfe im Internet") { _ in UIApplication.shared.open(Website.help) },
                UIAction(title: "Datenschutz") { _ in UIApplication.shared.open(Website.privacy) },
            ]), afterMenu: .window)
        }

        private func command(_ title: String, _ action: Selector, _ key: String) -> UIKeyCommand {
            let command = UIKeyCommand(title: title, action: action, input: key, modifierFlags: .command)
            // The page must not take a shortcut away, and a German keyboard has its brackets elsewhere.
            command.wantsPriorityOverSystemBehavior = true
            command.allowsAutomaticLocalization = true
            return command
        }
    }

    final class SceneDelegate: UIResponder, UIWindowSceneDelegate {
        var window: UIWindow?
        private var shell: ShellController? { window?.rootViewController as? ShellController }

        func scene(_ scene: UIScene, willConnectTo _: UISceneSession, options: UIScene.ConnectionOptions) {
            guard let scene = scene as? UIWindowScene else { return }
            // Smaller than a narrow phone nothing fits any more.
            scene.sizeRestrictions?.minimumSize = CGSize(width: 340, height: 480)
            // Before there is a page that could need one of them.
            Copies.ofApp.clear(except: options.urlContexts.map(\.url))
            let window = UIWindow(windowScene: scene)
            window.rootViewController = ShellController()
            window.makeKeyAndVisible()
            self.window = window
            shell?.open(options.urlContexts.map(\.url))
            if let shortcut = options.shortcutItem { _ = shell?.take(shortcut) }
        }

        func scene(_: UIScene, openURLContexts files: Set<UIOpenURLContext>) {
            shell?.open(files.map(\.url))
        }

        func windowScene(_: UIWindowScene, performActionFor shortcut: UIApplicationShortcutItem) async -> Bool {
            shell?.take(shortcut) ?? false
        }
    }

    final class ShellController: UIViewController, UIDocumentPickerDelegate {
        private var shell: Shell?
        private var themeColor: NSKeyValueObservation?
        /// Steps somebody took with "Text größer" on top of the size of the system.
        private var ownSize: CGFloat = 1
        private var toldSize = ""

        override func viewDidLoad() {
            super.viewDidLoad()
            view.backgroundColor = UIColor(resource: .ground)
            guard let vault = try? Vault.ofApp(), let page = Bundle.main.url(forResource: "Page", withExtension: nil) else { return }
            let shell = Shell(vault: vault, page: page)
            shell.screen.controller = self
            let web = shell.webView
            web.isOpaque = false
            web.backgroundColor = UIColor(resource: .ground)
            web.underPageBackgroundColor = UIColor(resource: .ground)
            web.scrollView.contentInsetAdjustmentBehavior = .never
            // The keyboard goes with the finger, as in other apps.
            web.scrollView.keyboardDismissMode = .interactive
            if #available(iOS 26.0, *) {
                // The page draws its own bars; the shade of the system would only make their colours dirty.
                web.scrollView.topEdgeEffect.isHidden = true
                web.scrollView.bottomEdgeEffect.isHidden = true
            }
            web.translatesAutoresizingMaskIntoConstraints = false
            view.addSubview(web)
            // The page ends where the keyboard begins, so its buttons stay in sight.
            view.keyboardLayoutGuide.usesBottomSafeArea = false
            NSLayoutConstraint.activate([
                web.topAnchor.constraint(equalTo: view.topAnchor),
                web.leadingAnchor.constraint(equalTo: view.leadingAnchor),
                web.trailingAnchor.constraint(equalTo: view.trailingAnchor),
                web.bottomAnchor.constraint(equalTo: view.keyboardLayoutGuide.topAnchor),
            ])
            themeColor = web.observe(\.themeColor) { [weak self] _, _ in
                MainActor.assumeIsolated { self?.setNeedsStatusBarAppearanceUpdate() }
            }
            registerForTraitChanges([UITraitPreferredContentSizeCategory.self]) { (self: Self, _: UITraitCollection) in self.takeTextSize() }
            self.shell = shell
            WaitingIntents.shared.orders = shell.orders
            takeTextSize()
            shell.start()
        }

        /// An iPad puts the buttons of a window over its corner. They count like the bar with the clock, so the page begins below
        /// them. The window is asked, because its own measures do not change with what is added here.
        override func viewDidLayoutSubviews() {
            super.viewDidLayoutSubviews()
            takeTextSize()
            guard #available(iOS 26.0, *), let window = view.window else { return }
            let below = window.layoutGuide(for: .safeArea(cornerAdaptation: .vertical)).layoutFrame.minY
            let more = max(0, below - window.safeAreaInsets.top)
            if abs(additionalSafeAreaInsets.top - more) > 0.5 { additionalSafeAreaInsets.top = more }
        }

        /// The size of text somebody chose for the whole device, times the one chosen here. The page hears it before it shows
        /// anything and after every change, also of the width (web/src/browser/dress.ts). `pageZoom` would push it over the edge.
        private func takeTextSize() {
            guard let web = shell?.webView else { return }
            let wanted = UIFontMetrics(forTextStyle: .body).scaledValue(for: 100, compatibleWith: traitCollection) / 100
            let size = (min(2, max(0.8, min(1.6, max(0.9, wanted)) * ownSize)) * 100).rounded() / 100
            let told = "window.textSize = { size: \(size), width: \(view.bounds.width) }"
            guard told != toldSize else { return }
            toldSize = told
            let scripts = web.configuration.userContentController
            scripts.removeAllUserScripts()
            scripts.addUserScript(WKUserScript(source: told, injectionTime: .atDocumentStart, forMainFrameOnly: true))
            web.evaluateJavaScript("\(told); dispatchEvent(new Event('textsize')); 0")
        }

        override var preferredStatusBarStyle: UIStatusBarStyle {
            guard let color = shell?.webView.themeColor else { return .default }
            var (red, green, blue): (CGFloat, CGFloat, CGFloat) = (0, 0, 0)
            guard color.getRed(&red, green: &green, blue: &blue, alpha: nil) else { return .default }
            return 0.299 * red + 0.587 * green + 0.114 * blue < 0.55 ? .lightContent : .darkContent
        }

        // MARK: From outside the page

        func open(_ files: [URL]) {
            shell?.open(files)
        }

        /// The actions on the icon; their names are those in native/project.yml.
        func take(_ shortcut: UIApplicationShortcutItem) -> Bool {
            switch shortcut.type {
            case "missing": goOverview()
            case "help": help()
            case "backup": saveBackup()
            default: return false
            }
            return true
        }

        @objc func startNew() { shell?.orders.give(Place.start.order) }
        @objc func saveBackup() { shell?.orders.give(Place.device.order) }
        @objc func goOverview() { shell?.orders.give(Place.overview.order) }
        @objc func goPeople() { shell?.orders.give(Place.people.order) }
        @objc func goDevice() { shell?.orders.give(Place.device.order) }
        @objc func goTerms() { shell?.orders.give(Place.terms.order) }
        @objc func help() { shell?.orders.give(.help) }
        @objc func back() { shell?.webView.goBack() }
        @objc func forward() { shell?.webView.goForward() }
        @objc func printPage() { Task { try? await shell?.screen.print() } }
        @objc func larger() { resize(by: 1) }
        @objc func smaller() { resize(by: -1) }
        @objc func usualSize() { resize(by: nil) }

        private func resize(by steps: Int?) {
            ownSize = Sizes.from(ownSize, by: steps)
            takeTextSize()
        }

        @objc func openBackup() {
            let picker = UIDocumentPickerViewController(forOpeningContentTypes: [.opensteuerBackup], asCopy: true)
            picker.delegate = self
            present(picker, animated: true)
        }

        func documentPicker(_: UIDocumentPickerViewController, didPickDocumentsAt files: [URL]) {
            open(files)
        }

        override func canPerformAction(_ action: Selector, withSender sender: Any?) -> Bool {
            switch action {
            case #selector(back): shell?.webView.canGoBack ?? false
            case #selector(forward): shell?.webView.canGoForward ?? false
            default: super.canPerformAction(action, withSender: sender)
            }
        }
    }
#endif
