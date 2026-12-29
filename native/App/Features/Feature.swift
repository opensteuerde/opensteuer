import Foundation

/// Something the page may ask the app for. One file per feature; `Bridge` passes on the bytes of the request and hands the
/// pieces of the answer to the page one by one, so an answer may be long and may be cancelled. When the page stops listening,
/// the stream ends (`onTermination`).
protocol Feature: Sendable {
    static var name: String { get }
    /// Bytes a request may have at most.
    static var largestRequest: Int { get }
    func handle(_ request: Data) async throws -> AsyncThrowingStream<Data, Error>
}

extension Feature {
    static var largestRequest: Int { 1_000_000 }
}

/// Why a feature does nothing, as a stable code for the page.
struct Refusal: Error, Equatable {
    let code: String

    init(_ code: String) {
        self.code = code
    }
}

extension AsyncThrowingStream where Element == Data, Failure == Error {
    /// An answer in one piece.
    static func one(_ piece: Data) -> Self {
        Self {
            $0.yield(piece)
            $0.finish()
        }
    }
}

/// A request of one line of JSON and the bytes it is about (`withHeader` in web/src/browser/native.ts).
struct HeadedRequest<Header: Decodable> {
    let header: Header
    let content: Data

    init(_ request: Data) throws {
        guard let end = request.firstIndex(of: 0x0A),
              let header = try? JSONDecoder().decode(Header.self, from: request[..<end])
        else { throw Refusal("invalid") }
        self.header = header
        content = Data(request[request.index(after: end)...])
    }
}
