import Foundation
import Testing

@testable import OnDeviceModel

#if canImport(FoundationModels)
    import FoundationModels
#endif

private func lines(_ request: String) async throws -> [[String: Any]] {
    var found: [[String: Any]] = []
    for try await line in try await OnDeviceModel().handle(Data(request.utf8)) {
        #expect(line.last == UInt8(ascii: "\n"))
        found.append(try #require(JSONSerialization.jsonObject(with: line) as? [String: Any]))
    }
    return found
}

@Test func theStatusAlwaysSaysWhy() async throws {
    let status = try #require(try await lines(#"{"task":"status"}"#).first)
    #expect(status["type"] as? String == "status")
    if status["available"] as? Bool == true {
        #expect(try #require(status["context"] as? Int) >= 4096)
    } else {
        #expect(status["reason"] is String)
    }
}

@Test(arguments: ["", "[]", #"{"task":"send"}"#, #"{"task":"write","schema":{"type":"file"}}"#])
func anUnknownRequestIsRefused(request: String) async throws {
    let answer = try await lines(request)
    #expect(answer.count == 1)
    #expect(answer.first?["reason"] as? String == "bad_request")
}

@Test func sourcesAreTakenInOrderUntilOneDoesNotFit() {
    #expect(fitting([10, 10, 10], into: 100) == 3)
    #expect(fitting([10, 50, 5], into: 40) == 1)
    #expect(fitting([50], into: 40) == 0)
    #expect(fitting([], into: 0) == 0)
}

@Test func aShapeSurvivesTheWay() throws {
    let shape = Shape.object([
        .init(name: "a", description: "Kilometer", optional: true, shape: .number(from: 0, to: nil)),
        .init(name: "b", description: nil, optional: nil, shape: .list(.choice(["x", "y"]), atMost: 2)),
        .init(name: "c", description: nil, optional: nil, shape: .integer(from: 1, to: 366)),
        .init(name: "d", description: nil, optional: nil, shape: .yesNo),
        .init(name: "e", description: nil, optional: nil, shape: .text),
        .init(name: "f", description: nil, optional: nil, shape: .oneOf([.object([.init(name: "g", shape: .choice(["z"]))]), .yesNo])),
    ])
    let sent = try JSONEncoder().encode(shape)
    #expect(try JSONDecoder().decode(Shape.self, from: sent) == shape)
    #if canImport(FoundationModels)
        if #available(macOS 26.0, iOS 26.0, *) { _ = try SystemModel.schema(shape) }
    #endif
}

#if canImport(FoundationModels)
    @available(macOS 26.0, iOS 26.0, *)
    @Test func aModelOnAServerIsNeverNamed() throws {
        let folder = URL(filePath: #filePath).deletingLastPathComponent().appending(path: "../../Sources")
        let files = try #require(FileManager.default.enumerator(at: folder, includingPropertiesForKeys: nil))
        for case let file as URL in files where file.pathExtension == "swift" {
            let code = try String(contentsOf: file, encoding: .utf8).split(separator: "\n").filter { !$0.contains("///") }
            #expect(!code.contains { $0.contains("PrivateCloudCompute") })
        }
    }
#endif
