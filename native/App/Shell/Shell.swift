import OnDeviceModel
import WebKit

/// The web view with the page in it: only files of the app, no storage of its own, links to other addresses go to the browser.
@MainActor
final class Shell: NSObject {
    let webView: WKWebView
    let screen = Screen()
    private let bridge: Bridge

    init(vault: Vault, page: URL) {
        var features: [any Feature] = [Available(), VaultFeature(vault), ReadPicture(), SaveFile(screen: screen), OnDeviceModel(), SpeechListen(), SpeechPrepare(), SpeechSpeak(), Calendars()]
        #if os(iOS)
            features.append(ScanPaper(screen: screen))
            features.append(Haptics())
        #endif
        bridge = Bridge(features)
        let configuration = WKWebViewConfiguration()
        // What has to stay lies in the vault; everything else is gone when the app is closed.
        configuration.websiteDataStore = .nonPersistent()
        configuration.setURLSchemeHandler(PageFiles(folder: page), forURLScheme: PageFiles.scheme)
        configuration.userContentController.addScriptMessageHandler(bridge, contentWorld: .page, name: Bridge.name)
        #if os(iOS)
            configuration.dataDetectorTypes = []
        #endif
        webView = WKWebView(frame: .zero, configuration: configuration)
        super.init()
        webView.navigationDelegate = self
        webView.uiDelegate = self
        webView.allowsBackForwardNavigationGestures = true
        webView.allowsLinkPreview = false
        #if DEBUG
            webView.isInspectable = true
        #endif
    }

    func start() {
        webView.load(URLRequest(url: PageFiles.start))
    }

    /// Only addresses that a person can visit; anything else a page might name stays where it is.
    static func mayOpenOutside(_ url: URL) -> Bool {
        ["https", "http", "mailto"].contains(url.scheme)
    }

    private func openOutside(_ url: URL?) {
        guard let url, Self.mayOpenOutside(url) else { return }
        #if os(iOS)
            UIApplication.shared.open(url)
        #else
            NSWorkspace.shared.open(url)
        #endif
    }
}

extension Shell: WKNavigationDelegate {
    func webView(_: WKWebView, decidePolicyFor action: WKNavigationAction) async -> WKNavigationActionPolicy {
        if PageFiles.isOurs(action.request.url), !action.shouldPerformDownload { return .allow }
        if action.navigationType == .linkActivated { openOutside(action.request.url) }
        return .cancel
    }

    func webView(_: WKWebView, didCommit _: WKNavigation!) {
        bridge.stopAll()
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        // The system took the memory back. The data are in the vault, so the page starts again where it was.
        bridge.stopAll()
        webView.reload()
    }
}

extension Shell: WKUIDelegate {
    func webView(_: WKWebView, createWebViewWith _: WKWebViewConfiguration, for action: WKNavigationAction, windowFeatures _: WKWindowFeatures) -> WKWebView? {
        // A link that wants a window of its own.
        if action.navigationType == .linkActivated { openOutside(action.request.url) }
        return nil
    }

    #if os(macOS)
        func webView(_: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters, initiatedByFrame _: WKFrameInfo) async -> [URL]? {
            guard let window = webView.window else { return nil }
            let panel = NSOpenPanel()
            panel.allowsMultipleSelection = parameters.allowsMultipleSelection
            return await panel.beginSheetModal(for: window) == .OK ? panel.urls : nil
        }
    #endif
}
