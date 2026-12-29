import UniformTypeIdentifiers
import WebKit

/// Serves the page from the app bundle under an address of its own. There is no server and nothing comes from anywhere else.
@MainActor
final class PageFiles: NSObject, WKURLSchemeHandler {
    nonisolated static let scheme = "opensteuer"
    nonisolated static let host = "app"
    nonisolated static let start = URL(string: "\(scheme)://\(host)/")!

    private let folder: URL
    private var running: [ObjectIdentifier: Task<Void, Never>] = [:]

    init(folder: URL) {
        self.folder = folder
    }

    nonisolated static func isOurs(_ url: URL?) -> Bool {
        url?.scheme == scheme && url?.host() == host
    }

    /// The file for an address, nil if there is none. The addresses of the app itself are no files: they get the page.
    nonisolated static func file(for url: URL, in folder: URL) -> URL? {
        guard isOurs(url) else { return nil }
        let parts = url.pathComponents.filter { $0 != "/" }
        guard !parts.contains(where: { $0 == ".." || $0.contains("/") || $0.contains("\0") }) else { return nil }
        let file = parts.reduce(folder) { $0.appending(path: $1) }
        var isFolder: ObjCBool = false
        if !parts.isEmpty, FileManager.default.fileExists(atPath: file.path(percentEncoded: false), isDirectory: &isFolder), !isFolder.boolValue { return file }
        return file.pathExtension.isEmpty || parts.isEmpty ? folder.appending(path: "index.html") : nil
    }

    nonisolated static func type(of file: URL) -> String {
        switch file.pathExtension {
        // Modules start only with the right type, and the system does not know all of these endings.
        case "js", "mjs": "text/javascript"
        case "wasm": "application/wasm"
        case "html": "text/html; charset=utf-8"
        case "woff2": "font/woff2"
        default: UTType(filenameExtension: file.pathExtension)?.preferredMIMEType ?? "application/octet-stream"
        }
    }

    func webView(_: WKWebView, start task: any WKURLSchemeTask) {
        let id = ObjectIdentifier(task)
        guard let url = task.request.url, task.request.httpMethod == "GET" else { return task.didFailWithError(URLError(.unsupportedURL)) }
        let folder = folder
        running[id] = Task {
            let found = await Task.detached { Self.file(for: url, in: folder).flatMap { file in (try? Data(contentsOf: file, options: .mappedIfSafe)).map { ($0, Self.type(of: file)) } } }.value
            // A task that was stopped must not hear anything any more.
            guard !Task.isCancelled else { return }
            running[id] = nil
            let (content, type) = found ?? (Data(), "text/plain")
            let headers = ["Content-Type": type, "Content-Length": "\(content.count)", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"]
            task.didReceive(HTTPURLResponse(url: url, statusCode: found == nil ? 404 : 200, httpVersion: "HTTP/1.1", headerFields: headers)!)
            task.didReceive(content)
            task.didFinish()
        }
    }

    func webView(_: WKWebView, stop task: any WKURLSchemeTask) {
        running.removeValue(forKey: ObjectIdentifier(task))?.cancel()
    }
}
