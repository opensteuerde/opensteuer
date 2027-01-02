import XCTest

/// What the app does as a part of the system: turning, shortcuts, sheets, the actions on the icon. It needs a case, so it runs after
/// `FirstCaseTests` or after `store/shots.sh`.
@MainActor
final class SystemTests: XCTestCase {
    private let app = XCUIApplication()
    private let patience: TimeInterval = 60
    private var isPad: Bool { UIDevice.current.userInterfaceIdiom == .pad }

    override func setUp() async throws {
        continueAfterFailure = false
        app.launchArguments = ["-AppleLanguages", "(de)", "-AppleLocale", "de_DE"]
        XCUIDevice.shared.orientation = .portrait
        app.launch()
        XCTAssertTrue(words("Mara").waitForExistence(timeout: patience), "there is no case")
    }

    private func words(_ text: String) -> XCUIElement {
        app.webViews.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS %@", text)).firstMatch
    }

    private func expect(_ text: String, file: StaticString = #filePath, line: UInt = #line) {
        XCTAssertTrue(words(text).waitForExistence(timeout: patience), "\(text) is missing", file: file, line: line)
    }

    private func picture(_ name: String) {
        let shot = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
        shot.name = name
        shot.lifetime = .keepAlways
        add(shot)
    }

    func testEveryOrientationShowsThePageFromEdgeToEdge() {
        let ways: [(String, UIDeviceOrientation)] = [("left", .landscapeLeft), ("right", .landscapeRight), ("down", .portraitUpsideDown), ("up", .portrait)]
        for (name, way) in ways where isPad || way != .portraitUpsideDown {
            XCUIDevice.shared.orientation = way
            let page = app.webViews.firstMatch
            let filled = NSPredicate { [app] _, _ in page.frame == app.frame && (page.frame.width > page.frame.height) == way.isLandscape }
            wait(for: [expectation(for: filled, evaluatedWith: nil)], timeout: 20)
            picture("turned-\(name)")
        }
    }

    /// The corner of the window is pulled in, as a person would on an iPad. An iPhone has no windows, the page stays whole there.
    func testASmallWindowIsStillAWholePage() {
        if isPad {
            let screen = XCUIApplication(bundleIdentifier: "com.apple.springboard")
            let corner = screen.coordinate(withNormalizedOffset: .zero)
                .withOffset(CGVector(dx: app.frame.maxX - 7, dy: app.frame.maxY - 7))
            corner.press(forDuration: 0.3, thenDragTo: screen.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.6)))
            Thread.sleep(forTimeInterval: 2)
            XCTAssertLessThan(app.frame.width, screen.frame.width * 0.8, "the window kept its size")
        }
        picture("window")
        XCTAssertEqual(app.webViews.firstMatch.frame.width, app.frame.width, accuracy: 1)
    }

    func testShortcutsLeadToTheirPages() {
        app.typeKey("3", modifierFlags: .command)
        expect("Deine Daten auf diesem Gerät")
        app.typeKey("2", modifierFlags: .command)
        expect("Personen")
        app.typeKey("b", modifierFlags: .command)
        expect("Was möchtest du wissen?")
        picture("help")
        // The help gives way to the page somebody asks for.
        app.typeKey("1", modifierFlags: .command)
        expect("Personen und Jahre")
        XCTAssertTrue(words("Was möchtest du wissen?").waitForNonExistence(timeout: patience))
        app.typeKey("p", modifierFlags: .command)
        XCTAssertTrue(app.buttons["Drucken"].firstMatch.waitForExistence(timeout: patience), "nothing to print with")
        picture("print")
    }

    func testTheShareSheetStandsAtItsButton() {
        app.typeKey("3", modifierFlags: .command)
        let save = app.webViews.buttons["Sichern"].firstMatch
        XCTAssertTrue(save.waitForExistence(timeout: patience))
        let place = save.frame
        save.tap()
        let sheet = app.otherElements["ActivityListView"].firstMatch
        XCTAssertTrue(sheet.waitForExistence(timeout: patience), "no share sheet")
        Thread.sleep(forTimeInterval: 1)
        picture("share")
        if isPad { XCTAssertLessThan(abs(sheet.frame.midX - place.midX), sheet.frame.width, "the sheet stands elsewhere") }
    }

    /// The way a backup comes from Files or a mail: the system hands it to the app, which asks before it replaces anything.
    func testABackupThatIsOpenedAsksFirst() {
        app.typeKey("3", modifierFlags: .command)
        let save = app.webViews.buttons["Sichern"].firstMatch
        XCTAssertTrue(save.waitForExistence(timeout: patience))
        save.tap()
        let target = app.cells["opensteuer"].firstMatch
        XCTAssertTrue(target.waitForExistence(timeout: patience), "the app does not take its own backup")
        target.tap()
        expect("Alles hier ersetzen?")
        picture("opened")
    }

    func testAnActionOnTheIconOpensItsPage() {
        app.terminate()
        let home = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        XCUIDevice.shared.press(.home)
        let icon = home.icons["opensteuer"].firstMatch
        XCTAssertTrue(icon.waitForExistence(timeout: patience))
        for _ in 0..<4 where !icon.isHittable { home.swipeLeft() }
        icon.press(forDuration: 1.5)
        let action = home.buttons.matching(NSPredicate(format: "label CONTAINS 'Sicherung speichern'")).firstMatch
        XCTAssertTrue(action.waitForExistence(timeout: 20))
        picture("icon")
        action.tap()
        expect("Deine Daten auf diesem Gerät")
    }
}
