import SwiftUI

#if os(iOS)
    /// Where features put their sheets.
    @MainActor
    final class Screen {
        weak var controller: UIViewController?
        private let camera = Camera()

        private func top() throws -> UIViewController {
            guard var top = controller else { throw Refusal("no_screen") }
            while let next = top.presentedViewController { top = next }
            return top
        }

        func scan() async throws -> [CGImage]? {
            try await camera.take(over: top())
        }

        /// The share sheet; false if the person closed it without choosing anything.
        func save(_ file: URL) async throws -> Bool {
            let screen = try top()
            let sheet = UIActivityViewController(activityItems: [file], applicationActivities: nil)
            sheet.popoverPresentationController?.sourceView = screen.view
            sheet.popoverPresentationController?.sourceRect = CGRect(x: screen.view.bounds.midX, y: screen.view.bounds.midY, width: 0, height: 0)
            sheet.popoverPresentationController?.permittedArrowDirections = []
            return try await withCheckedThrowingContinuation { done in
                sheet.completionWithItemsHandler = { _, completed, _, error in
                    if let error { done.resume(throwing: error) } else { done.resume(returning: completed) }
                }
                screen.present(sheet, animated: true)
            }
        }
    }
#else
    /// Where features put their dialogs.
    @MainActor
    final class Screen {
        weak var window: NSWindow?

        /// The save dialog; false if the person closed it.
        func save(_ file: URL) async throws -> Bool {
            guard let window else { throw Refusal("no_screen") }
            let panel = NSSavePanel()
            panel.nameFieldStringValue = file.lastPathComponent
            guard await panel.beginSheetModal(for: window) == .OK, let target = panel.url else { return false }
            try Data(contentsOf: file).write(to: target, options: .atomic)
            return true
        }
    }
#endif
