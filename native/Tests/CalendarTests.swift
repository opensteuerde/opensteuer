import EventKit
import Foundation
@testable import opensteuer
import Testing

/// All events here are invented. The calendars of a Mac are never opened: only a simulator creates and reads events.
struct CalendarTests {
    private let berlin = TimeZone(identifier: "Europe/Berlin")!

    private func at(_ year: Int, _ month: Int, _ day: Int, _ hour: Int = 0, _ minute: Int = 0, zone: String = "Europe/Berlin") -> Date {
        var days = Calendar(identifier: .gregorian)
        days.timeZone = TimeZone(identifier: zone)!
        return days.date(from: DateComponents(year: year, month: month, day: day, hour: hour, minute: minute))!
    }

    private func lines(_ entry: CalendarText.Entry) -> [String] {
        String(decoding: CalendarText.file([entry], zone: berlin), as: UTF8.self).components(separatedBy: "\r\n")
    }

    @Test func `whole days end on the day after, also when the clock changes`() {
        // On 30 March 2025 the day has 23 hours.
        let short = lines(.init(title: "Dienstreise", start: at(2025, 3, 29), end: at(2025, 3, 30, 23, 59).addingTimeInterval(59), allDay: true))
        #expect(short.contains("DTSTART;VALUE=DATE:20250329") && short.contains("DTEND;VALUE=DATE:20250331"))
        let one = lines(.init(title: "Büro", start: at(2025, 10, 26), end: at(2025, 10, 27), allDay: true))
        #expect(one.contains("DTSTART;VALUE=DATE:20251026") && one.contains("DTEND;VALUE=DATE:20251027"))
    }

    @Test func `times keep their moment in every time zone`() {
        let away = lines(.init(title: "Messe", start: at(2025, 7, 1, 9, zone: "America/New_York"), end: at(2025, 7, 1, 17, zone: "America/New_York")))
        #expect(away.contains("DTSTART:20250701T130000Z") && away.contains("DTEND:20250701T210000Z"))
        let local = lines(.init(title: "Kunde", start: at(2025, 7, 1, 9), end: at(2025, 7, 1, 17), floating: true))
        #expect(local.contains("DTSTART:20250701T090000") && local.contains("DTEND:20250701T170000"))
    }

    @Test func `answers arrive without a name, and text stays text`() {
        let entry = lines(.init(title: "Kunde; Muster, AG\r\nEND:VEVENT", place: "Weg 1\\2, Ort", start: at(2025, 7, 1, 9), end: at(2025, 7, 1, 17), status: .cancelled, others: [.accepted, .declined], own: .tentative))
        #expect(entry.contains(#"SUMMARY:Kunde\; Muster\, AG END:VEVENT"#))
        #expect(entry.contains(#"LOCATION:Weg 1\\2\, Ort"#))
        #expect(entry.contains("STATUS:CANCELLED"))
        #expect(entry.contains("X-WR-CALNAME:ich@opensteuer.invalid") && entry.contains("ATTENDEE;PARTSTAT=TENTATIVE:mailto:ich@opensteuer.invalid"))
        #expect(entry.contains("ATTENDEE;PARTSTAT=DECLINED:mailto:1@opensteuer.invalid"))
        #expect(entry.filter { $0 == "END:VEVENT" }.count == 1)
    }

    @Test func `a strange request opens no calendar`() async {
        for request in ["", "{}", #"{"do":"delete"}"#, #"{"do":"events","year":2025}"#, #"{"do":"events","year":1,"calendars":[]}"#] {
            await #expect(throws: Refusal("invalid")) { try await Calendars().handle(Data(request.utf8)) }
        }
    }

    #if targetEnvironment(simulator)
        /// The invented year of `pakete/app/tests/calendar-2025.ics`, put into the calendar of the simulator by hand. What comes out has
        /// to be `calendar-2025-device.ics`, and `test_calendar_import.py` compares the days of both files.
        @Test(.enabled(if: EKEventStore.authorizationStatus(for: .event) == .fullAccess, "xcrun simctl privacy UDID grant calendar de.opensteuer.app"))
        func `the calendar of the device says the same as the file`() async throws {
            let store = EKEventStore()
            let calendar = EKCalendar(for: .event, eventStore: store)
            calendar.title = "Erfunden \(UUID().uuidString)"
            calendar.source = try #require(store.defaultCalendarForNewEvents?.source ?? store.sources.first { $0.sourceType == .local })
            try store.saveCalendar(calendar, commit: true)
            defer { try? store.removeCalendar(calendar, commit: true) }

            func add(_ title: String, _ start: Date, _ end: Date, place: String? = nil, allDay: Bool = false, rule: EKRecurrenceRule? = nil) throws {
                let event = EKEvent(eventStore: store)
                event.calendar = calendar
                (event.title, event.location, event.isAllDay) = (title, place, allDay)
                if !allDay { event.timeZone = berlin }
                (event.startDate, event.endDate) = (start, end)
                if let rule { event.addRecurrenceRule(rule) }
                try store.save(event, span: .thisEvent, commit: true)
            }
            func whole(_ title: String, _ first: DateComponents, _ last: DateComponents, rule: EKRecurrenceRule? = nil) throws {
                // Whole days belong to the time zone of the device.
                let days = Calendar(identifier: .gregorian)
                try add(title, #require(days.date(from: first)), #require(days.date(from: last)), allDay: true, rule: rule)
            }
            func day(_ year: Int, _ month: Int, _ day: Int) -> DateComponents { DateComponents(year: year, month: month, day: day) }
            func only(_ title: String, _ date: Date) throws -> EKEvent {
                let found = store.events(matching: store.predicateForEvents(withStart: date, end: date.addingTimeInterval(86000), calendars: [calendar]))
                return try #require(found.first { $0.title == title })
            }

            let local = Calendar(identifier: .gregorian)
            let fridays = EKRecurrenceRule(recurrenceWith: .weekly, interval: 1, end: EKRecurrenceEnd(end: at(2025, 12, 31, 12)))
            try whole("Homeoffice", day(2025, 1, 3), day(2025, 1, 3), rule: fridays)
            try store.remove(only("Homeoffice", #require(local.date(from: day(2025, 2, 14)))), span: .thisEvent, commit: true)
            let moved = try only("Homeoffice", #require(local.date(from: day(2025, 3, 14))))
            let thursday = try #require(local.date(from: day(2025, 3, 13)))
            (moved.startDate, moved.endDate) = (thursday, thursday)
            try store.save(moved, span: .thisEvent, commit: true)
            try whole("Urlaub", day(2025, 8, 4), day(2025, 8, 15))
            try whole("Krank", day(2025, 2, 5), day(2025, 2, 6))
            let office = "Industriestraße 5, 70565 Stuttgart"
            try add("Kundentermin Muster AG", at(2025, 3, 4, 9), at(2025, 3, 4, 18, 30), place: office, rule: EKRecurrenceRule(recurrenceWith: .weekly, interval: 1, end: EKRecurrenceEnd(occurrenceCount: 5)))
            try store.remove(only("Kundentermin Muster AG", at(2025, 3, 18)), span: .thisEvent, commit: true)
            try whole("Dienstreise Hamburg", day(2025, 5, 12), day(2025, 5, 14))
            try add("Messe Beispieltechnik", at(2025, 9, 15, 8, zone: "GMT"), at(2025, 9, 18, 14, zone: "GMT"), place: "Messedamm 22, 14055 Berlin")
            try add("Workshop", at(2025, 10, 8, 10), at(2025, 10, 8, 12), place: "Beispielhof 3, 72072 Tübingen")
            try whole("Projekt Nord", day(2025, 11, 4), day(2025, 11, 4))
            try whole("Dienstreise Wien", day(2025, 12, 30), day(2026, 1, 2))
            try add("Zahnarzt", at(2025, 7, 16, 14), at(2025, 7, 16, 15), place: "Musterweg 9, 72072 Tübingen")
            try add("Jour fixe", at(2025, 1, 13, 9, 30), at(2025, 1, 13, 10), place: "https://meet.example.org/abc", rule: EKRecurrenceRule(recurrenceWith: .weekly, interval: 1, end: nil))

            let feature = Calendars()
            var listed = Data()
            for try await piece in try await feature.handle(Data(#"{"do":"list"}"#.utf8)) { listed = piece }
            let one = try #require(try JSONDecoder().decode([Calendars.Listed].self, from: listed).first { $0.name == calendar.title })
            var file = Data()
            for try await piece in try await feature.handle(Data(#"{"do":"events","year":2025,"calendars":["\#(one.id)"]}"#.utf8)) { file = piece }
            Attachment.record(file, named: "calendar-2025-device.ics")
            let expected = try Data(contentsOf: #require(Bundle(for: Here.self).url(forResource: "calendar-2025-device", withExtension: "ics")))
            #expect(String(decoding: file, as: UTF8.self) == String(decoding: expected, as: UTF8.self))
        }

        private final class Here {}
    #endif
}
