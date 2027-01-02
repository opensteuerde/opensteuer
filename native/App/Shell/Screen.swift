import WebKit

#if os(iOS)
    /// Where features put their sheets.
    @MainActor
    final class Screen {
        weak var controller: UIViewController?
        weak var webView: WKWebView?
        private let camera = Camera()

        private func top() throws -> UIViewController {
            guard var top = controller else { throw Refusal("no_screen") }
            while let next = top.presentedViewController { top = next }
            return top
        }

        func scan() async throws -> [CGImage]? {
            try await camera.take(over: top())
        }

        /// The share sheet; false if the person closed it without choosing anything. On an iPad it points at `button`, which is
        /// measured in the page; without one it stands in the middle.
        func save(_ file: URL, at button: CGRect?) async throws -> Bool {
            let screen = try top()
            let sheet = UIActivityViewController(activityItems: [file], applicationActivities: nil)
            if let popover = sheet.popoverPresentationController {
                let place = button.flatMap(shown)
                popover.sourceView = webView ?? screen.view
                popover.sourceRect = place ?? CGRect(x: screen.view.bounds.midX, y: screen.view.bounds.midY, width: 0, height: 0)
                if place == nil { popover.permittedArrowDirections = [] }
            }
            return try await withCheckedThrowingContinuation { done in
                sheet.completionWithItemsHandler = { _, completed, _, error in
                    if let error { done.resume(throwing: error) } else { done.resume(returning: completed) }
                }
                screen.present(sheet, animated: true)
            }
        }

        /// From the measures of the page to those of the screen; nil if it is not in sight.
        private func shown(_ place: CGRect) -> CGRect? {
            guard let webView else { return nil }
            let scale = webView.scrollView.zoomScale
            let found = CGRect(x: place.minX * scale, y: place.minY * scale, width: place.width * scale, height: place.height * scale).intersection(webView.bounds)
            return found.isEmpty ? nil : found
        }

        func print() async throws {
            guard let webView else { throw Refusal("no_screen") }
            let printer = UIPrintInteractionController.shared
            let job = UIPrintInfo(dictionary: nil)
            job.jobName = "opensteuer"
            job.outputType = .general
            printer.printInfo = job
            let pages = UIPrintPageRenderer()
            // Two centimetres around the text.
            let form = webView.viewPrintFormatter()
            form.perPageContentInsets = UIEdgeInsets(top: 56, left: 56, bottom: 56, right: 56)
            pages.addPrintFormatter(form, startingAtPageAt: 0)
            printer.printPageRenderer = pages
            await webView.hold(true)
            await withCheckedContinuation { (done: CheckedContinuation<Void, Never>) in
                let over: UIPrintInteractionController.CompletionHandler = { _, _, _ in done.resume() }
                let started = UIDevice.current.userInterfaceIdiom == .pad
                    ? printer.present(from: CGRect(x: webView.bounds.midX, y: webView.safeAreaInsets.top, width: 1, height: 1), in: webView, animated: true, completionHandler: over)
                    : printer.present(animated: true, completionHandler: over)
                if !started { done.resume() }
            }
            await webView.hold(false)
        }

        func refuse() {
            let note = UIAlertController(title: Words.refused, message: Words.refusedWhy, preferredStyle: .alert)
            note.addAction(UIAlertAction(title: "OK", style: .default))
            try? top().present(note, animated: true)
        }
    }
#else
    /// Where features put their dialogs.
    @MainActor
    final class Screen {
        weak var window: NSWindow?
        weak var webView: WKWebView?

        /// The save dialog; false if the person closed it.
        func save(_ file: URL, at _: CGRect?) async throws -> Bool {
            guard let window else { throw Refusal("no_screen") }
            let panel = NSSavePanel()
            panel.nameFieldStringValue = file.lastPathComponent
            guard await panel.beginSheetModal(for: window) == .OK, let target = panel.url else { return false }
            try Data(contentsOf: file).write(to: target, options: .atomic)
            return true
        }

        func print() async throws {
            guard let window, let webView else { throw Refusal("no_screen") }
            let paper = NSPrintInfo.shared.copy() as! NSPrintInfo
            paper.horizontalPagination = .fit
            paper.isVerticallyCentered = false
            let job = webView.printOperation(with: paper)
            job.jobTitle = "opensteuer"
            // Without a size of its own the view prints empty sheets.
            job.view?.frame = NSRect(origin: .zero, size: paper.paperSize)
            await webView.hold(true)
            await withCheckedContinuation { done in
                let end = PrintEnd(done)
                job.runModal(for: window, delegate: end, didRun: #selector(PrintEnd.printed(_:success:context:)), contextInfo: Unmanaged.passRetained(end).toOpaque())
            }
            await webView.hold(false)
        }

        func refuse() {
            let note = NSAlert()
            note.messageText = Words.refused
            note.informativeText = Words.refusedWhy
            if let window { note.beginSheetModal(for: window) } else { note.runModal() }
        }
    }

    /// Hears that the print dialog is closed and its job is done. Keeps itself until then, nobody else does.
    private final class PrintEnd: NSObject {
        private let done: CheckedContinuation<Void, Never>

        init(_ done: CheckedContinuation<Void, Never>) {
            self.done = done
        }

        @objc func printed(_: NSPrintOperation, success _: Bool, context: UnsafeMutableRawPointer) {
            Unmanaged<PrintEnd>.fromOpaque(context).release()
            done.resume()
        }
    }
#endif

private extension WKWebView {
    /// Nothing in the page moves while it is printed (`data-printing` in web/src/browser/app-shell.css).
    func hold(_ still: Bool) async {
        _ = try? await callAsyncJavaScript("document.documentElement.toggleAttribute('data-printing', still)", arguments: ["still": still], contentWorld: .page)
    }
}

private enum Words {
    static let refused = "Diese Datei lässt sich nicht öffnen"
    static let refusedWhy = "Möglich sind Sicherungen von opensteuer, PDFs und Fotos."
}
