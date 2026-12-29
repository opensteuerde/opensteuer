import Foundation
import OnDeviceModel
@testable import opensteuer
import Testing

struct DeviceModelTests {
    @Test(arguments: [
        ("true,\"reason\":null", "ready"), ("false,\"reason\":\"intelligence_off\"", "off"), ("false,\"reason\":\"model_not_ready\"", "loading"),
        ("false,\"reason\":\"os_too_old\"", "none"), ("false,\"reason\":\"something_new\"", "none"),
    ]) func `the page hears in one word whether there is a model`(status: String, word: String) throws {
        #expect(try OnDeviceModel.state(of: Data("{\"type\":\"status\",\"available\":\(status),\"context\":null}\n".utf8)) == word)
    }

    @Test func `the real state of this device arrives`() async throws {
        #expect(["ready", "off", "loading", "none"].contains(try await OnDeviceModel().state()))
    }
}
