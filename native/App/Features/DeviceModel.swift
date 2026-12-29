import Foundation
import OnDeviceModel

/// "Frag Batzi" with the language model of the system (docs/app/e6b-on-device-model.md).
extension OnDeviceModel: Feature {}

extension OnDeviceModel {
    /// What the page has to know beforehand: ready, off, loading or none. It asks the model itself why.
    func state() async throws -> String {
        var line = Data()
        for try await piece in try await handle(Data(#"{"task":"status"}"#.utf8)) { line.append(piece) }
        return try Self.state(of: line)
    }

    static func state(of line: Data) throws -> String {
        struct Status: Decodable {
            let available: Bool
            let reason: String?
        }
        let status = try JSONDecoder().decode(Status.self, from: line)
        if status.available { return "ready" }
        return switch status.reason.flatMap(Reason.init) {
        case .intelligenceOff: "off"
        case .modelNotReady: "loading"
        default: "none"
        }
    }
}
