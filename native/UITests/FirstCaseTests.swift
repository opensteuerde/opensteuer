import XCTest

/// From the first screen to the result, with the photo of an invented certificate. The newest picture of the simulator has to be
/// that photo (`scripts/native-build.sh ui-test` puts it there).
@MainActor
final class FirstCaseTests: XCTestCase {
    private let app = XCUIApplication()
    /// Python starts first, on a machine that may be busy with other things.
    private let patience: TimeInterval = 120

    override func setUp() async throws {
        continueAfterFailure = false
        app.launchArguments = ["-AppleLanguages", "(de)", "-AppleLocale", "de_DE"]
    }

    private func element(_ label: String, exact: Bool = true) -> XCUIElement {
        app.webViews.descendants(matching: .any).matching(NSPredicate(format: exact ? "label == %@" : "label CONTAINS %@", label)).firstMatch
    }

    private func tap(_ label: String, exact: Bool = true, file: StaticString = #filePath, line: UInt = #line) {
        let found = element(label, exact: exact)
        XCTAssertTrue(found.waitForExistence(timeout: patience), "\(label) is missing", file: file, line: line)
        if !["Anfangen", "Weiter", "Weiter mit", "Übernehmen"].contains(label) { reveal(found) }
        found.tap()
    }

    /// The bar with the button at the bottom lies over the page: what is under it has to be scrolled up, as a person would.
    private func reveal(_ element: XCUIElement) {
        let bar: CGFloat = 130
        for _ in 0..<6 where !app.keyboards.firstMatch.exists && element.frame.maxY > app.frame.maxY - bar {
            app.webViews.firstMatch.swipeUp(velocity: .slow)
        }
    }

    /// A tile whose name begins with the answer and goes on with a hint. One that stays pressed is no button to the test.
    private func answer(_ start: String, file: StaticString = #filePath, line: UInt = #line) {
        let tile = app.webViews.descendants(matching: .any).matching(NSPredicate(format: "label BEGINSWITH %@", start)).firstMatch
        XCTAssertTrue(tile.waitForExistence(timeout: patience), "\(start) is missing", file: file, line: line)
        reveal(tile)
        tile.tap()
    }

    private func type(_ text: String, into label: String) {
        let field = app.webViews.textFields[label]
        XCTAssertTrue(field.waitForExistence(timeout: patience), "\(label) is missing")
        reveal(field)
        field.tap()
        XCTAssertTrue(app.keyboards.firstMatch.waitForExistence(timeout: patience), "no keyboard for \(label)")
        field.typeText(text)
    }

    private func picture(_ name: String) {
        let shot = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
        shot.name = name
        shot.lifetime = .keepAlways
        add(shot)
    }

    func testPhotoOfACertificateBecomesAResultThatStays() throws {
        app.launch()
        // It stands there before the web view takes a tap.
        XCTAssertTrue(app.webViews.buttons["Überspringen"].wait(for: \.isHittable, toEqual: true, timeout: patience), "the introduction is missing")
        picture("intro")
        tap("Überspringen")
        XCTAssertTrue(app.webViews.buttons["Verstanden, weiter"].wait(for: \.isHittable, toEqual: true, timeout: patience), "the page before the start is missing")
        picture("first")
        tap("Verstanden, weiter")
        answer("2025")
        tap("Ich allein", exact: false)
        type("Mara", into: "Wie heißt du?")
        picture("name")
        tap("Weiter")
        // The number keys have no dot.
        type("15031990", into: "Wann bist du geboren?")
        picture("start")
        tap("Weiter")
        XCTAssertTrue(app.keyboards.firstMatch.waitForNonExistence(timeout: patience))
        answer("0")
        tap("Nein")
        tap("Weiß ich nicht")
        tap("Anfangen")
        picture("tiles")
        tap("Angestellt", exact: false)
        tap("Weiter mit", exact: false)

        XCTAssertTrue(element("Bescheinigung hochladen").waitForExistence(timeout: patience))
        picture("certificate")
        tap("Datei wählen", exact: false)
        let library = app.buttons["Fotomediathek"]
        XCTAssertTrue(library.waitForExistence(timeout: patience))
        library.tap()
        let photo = app.images.matching(NSPredicate(format: "identifier == 'PXGGridLayout-Info'")).firstMatch
        XCTAssertTrue(photo.waitForExistence(timeout: patience))
        // The picker belongs to another process and slides in. Asking for `isHittable` meanwhile fails the test, so its place counts.
        var place = CGRect.zero
        let settled = NSPredicate { _, _ in
            let before = place
            place = photo.exists ? photo.frame : .zero
            return !place.isEmpty && place == before
        }
        wait(for: [expectation(for: settled, evaluatedWith: nil)], timeout: patience)
        photo.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
        let done = app.buttons["Fertig"]
        if done.waitForExistence(timeout: 10) { done.tap() }

        XCTAssertTrue(element("Stimmt das so?").waitForExistence(timeout: patience), "the photo was not read")
        picture("proposals")
        XCTAssertTrue(element("(Nr. 3)", exact: false).exists)
        tap("Übernehmen")
        XCTAssertTrue(element("Stimmt das so?").waitForNonExistence(timeout: patience))
        picture("accepted")
        // A line of the photo was not legible, so the empty one is not taken for zero before somebody says so.
        tap("Weiter")
        let empty = element("0 € eintragen", exact: false)
        if empty.waitForExistence(timeout: 20) {
            picture("gap")
            empty.tap()
            tap("Weiter")
        }
        XCTAssertTrue(element("Was für Rente und Krankenkasse abging").waitForExistence(timeout: patience))
        picture("amounts")
        tap("Ja")
        // The same answer stands under both questions; the lower one is meant.
        let answers = app.webViews.descendants(matching: .any).matching(NSPredicate(format: "label == 'Nein'"))
        answers.element(boundBy: answers.count - 1).tap()
        tap("Weiter")
        XCTAssertTrue(element("Was für Rente und Krankenkasse abging").waitForNonExistence(timeout: patience))
        picture("next")

        // Everything is on the disk before the screen says so: ending the app loses nothing.
        app.terminate()
        app.launch()
        XCTAssertTrue(element("Mara", exact: false).waitForExistence(timeout: patience), "the case is gone")
        // A certificate without church tax and with tax class 1 fits these answers, so there is an amount.
        let amount = NSPredicate(format: "label MATCHES %@", ".*[0-9],[0-9]{2}.€.*")
        XCTAssertTrue(app.webViews.staticTexts.matching(amount).firstMatch.waitForExistence(timeout: patience), "no result")
        picture("overview")
    }
}
