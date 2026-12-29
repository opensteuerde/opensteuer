#if os(iOS)
    import UIKit

    // UIKit and not a SwiftUI `App`, because the bar with the clock has to change between dark and light text with the page, and
    // SwiftUI does not let a view decide that without changing the colours of the page as well.
    @main
    final class AppDelegate: UIResponder, UIApplicationDelegate {}

    final class SceneDelegate: UIResponder, UIWindowSceneDelegate {
        var window: UIWindow?

        func scene(_ scene: UIScene, willConnectTo _: UISceneSession, options _: UIScene.ConnectionOptions) {
            guard let scene = scene as? UIWindowScene else { return }
            let window = UIWindow(windowScene: scene)
            window.rootViewController = ShellController()
            window.makeKeyAndVisible()
            self.window = window
        }
    }

    final class ShellController: UIViewController {
        private var shell: Shell?
        private var themeColor: NSKeyValueObservation?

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
            takeTextSize()
            shell.start()
        }

        /// The size of text somebody chose for the whole device.
        private func takeTextSize() {
            let wanted = UIFontMetrics(forTextStyle: .body).scaledValue(for: 100, compatibleWith: traitCollection) / 100
            shell?.webView.pageZoom = min(1.6, max(0.9, wanted))
        }

        override var preferredStatusBarStyle: UIStatusBarStyle {
            guard let color = shell?.webView.themeColor else { return .default }
            var (red, green, blue): (CGFloat, CGFloat, CGFloat) = (0, 0, 0)
            guard color.getRed(&red, green: &green, blue: &blue, alpha: nil) else { return .default }
            return 0.299 * red + 0.587 * green + 0.114 * blue < 0.55 ? .lightContent : .darkContent
        }
    }
#endif
