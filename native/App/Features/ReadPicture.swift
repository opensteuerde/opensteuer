import Foundation

/// Reads the words of a photo or a scanned PDF on the device. Nothing of it is kept.
struct ReadPicture: Feature {
    static let name = "ocr"
    static let largestRequest = Pictures.mostBytes + 1000

    private struct Header: Decodable {
        /// What the page takes the file for; the content decides.
        let type: String
    }

    func handle(_ request: Data) async throws -> AsyncThrowingStream<Data, Error> {
        let request = try HeadedRequest<Header>(request)
        return .one(try await TextReader().read(try Pictures.of(request.content)))
    }
}
