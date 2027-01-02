import Foundation

/// Prints what is on screen. A web view has no `window.print` of its own, so the page asks for it.
struct PrintPage: Feature {
    static let name = "print"
    static let largestRequest = 0

    let screen: Screen

    func handle(_: Data) async throws -> AsyncThrowingStream<Data, Error> {
        try await screen.print()
        return .one(Data([1]))
    }
}
