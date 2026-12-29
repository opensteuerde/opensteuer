#if os(iOS)
    import Foundation
    @testable import opensteuer
    import Testing

    struct HapticsTests {
        @Test(arguments: ["tap", "select", "done", "wrong"])
        func `every feel of the page has an answer`(_ name: String) async throws {
            var pieces = 0
            for try await _ in try await Haptics().handle(Data(name.utf8)) { pieces += 1 }
            #expect(pieces == 1)
        }

        @Test func `an unknown feel is refused`() async {
            await #expect(throws: Refusal("invalid")) { _ = try await Haptics().handle(Data("shake".utf8)) }
        }
    }
#endif
