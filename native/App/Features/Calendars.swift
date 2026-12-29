import EventKit
import Foundation

/// The calendars of the device (docs/app/e4c-calendar-import.md, "In the app"). `list` asks the person for access, so the page
/// calls it only after a tap. `events` answers with an iCalendar file of the chosen calendars, so the page reads both ways alike.
actor Calendars: Feature {
    static let name = "calendar"

    private enum Request: Decodable {
        case list
        case events(year: Int, calendars: [String])

        private enum Key: CodingKey { case `do`, year, calendars }

        init(from decoder: any Decoder) throws {
            let fields = try decoder.container(keyedBy: Key.self)
            switch try fields.decode(String.self, forKey: .do) {
            case "list": self = .list
            case "events": self = try .events(year: fields.decode(Int.self, forKey: .year), calendars: fields.decode([String].self, forKey: .calendars))
            default: throw Refusal("invalid")
            }
        }
    }

    struct Listed: Codable, Equatable {
        let id: String
        let name: String
        /// The account it belongs to.
        let account: String
    }

    private lazy var store = EKEventStore()

    func handle(_ request: Data) async throws -> AsyncThrowingStream<Data, Error> {
        guard let request = try? JSONDecoder().decode(Request.self, from: request) else { throw Refusal("invalid") }
        switch request {
        case .list:
            return .one(try JSONEncoder().encode(try await list()))
        case let .events(year, chosen):
            guard (2000 ... 2100).contains(year) else { throw Refusal("invalid") }
            return .one(try events(year, chosen))
        }
    }

    private func list() async throws -> [Listed] {
        guard (try? await store.requestFullAccessToEvents()) == true else { throw Refusal("denied") }
        // Birthdays come from the contacts and say nothing about work.
        return store.calendars(for: .event).filter { $0.type != .birthday }
            .map { Listed(id: $0.calendarIdentifier, name: $0.title, account: $0.source?.title ?? "") }
            .sorted { ($0.account, $0.name) < ($1.account, $1.name) }
    }

    private func events(_ year: Int, _ chosen: [String]) throws -> Data {
        guard EKEventStore.authorizationStatus(for: .event) == .fullAccess else { throw Refusal("denied") }
        let calendars = store.calendars(for: .event).filter { chosen.contains($0.calendarIdentifier) }
        guard !calendars.isEmpty else { throw Refusal("invalid") }
        // Some days more on both sides show whether a trip goes on over the turn of the year.
        let days = Calendar(identifier: .gregorian)
        guard let start = days.date(from: DateComponents(year: year - 1, month: 12, day: 29)), let end = days.date(from: DateComponents(year: year + 1, month: 1, day: 4)) else { throw Refusal("invalid") }
        let found = store.events(matching: store.predicateForEvents(withStart: start, end: end, calendars: calendars))
        return CalendarText.file(found.map(CalendarText.Entry.init))
    }
}

/// Events as an iCalendar file (RFC 5545) with only what the rules for days look at: no notes, no names and no addresses of others.
enum CalendarText {
    struct Entry {
        enum Status { case sure, tentative, cancelled }
        enum Answer: String { case accepted = "ACCEPTED", declined = "DECLINED", tentative = "TENTATIVE", open = "NEEDS-ACTION" }

        var title: String
        var place = ""
        var start: Date
        var end: Date
        var allDay = false
        /// Meant in local time wherever the person is.
        var floating = false
        var status = Status.sure
        /// The answers of everybody who was invited; `own` is the one of the person.
        var others: [Answer] = []
        var own: Answer?
    }

    /// Stands for the person, so that the rules know whose answer counts. Nobody can have this address.
    private static let owner = "ich@opensteuer.invalid"

    static func file(_ entries: [Entry], zone: TimeZone = .current) -> Data {
        var days = Calendar(identifier: .gregorian)
        days.timeZone = zone
        let head = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//opensteuer//calendar of the device//DE", "X-WR-CALNAME:\(owner)"]
        let events = entries.sorted { ($0.start, $0.end, $0.title) < ($1.start, $1.end, $1.title) }.enumerated().flatMap { lines($1, number: $0, days) }
        return Data((head + events + ["END:VCALENDAR", ""]).joined(separator: "\r\n").utf8)
    }

    private static func lines(_ entry: Entry, number: Int, _ days: Calendar) -> [String] {
        var lines = ["BEGIN:VEVENT", "UID:\(number)@opensteuer.invalid"]
        if entry.allDay {
            // The system ends a whole day a second before midnight, the format names the day after.
            let last = days.startOfDay(for: max(entry.start, entry.end.addingTimeInterval(-1)))
            lines += ["DTSTART;VALUE=DATE:\(stamp(entry.start, days, "yyyyMMdd"))", "DTEND;VALUE=DATE:\(stamp(days.date(byAdding: .day, value: 1, to: last) ?? last, days, "yyyyMMdd"))"]
        } else if entry.floating {
            lines += ["DTSTART:\(stamp(entry.start, days, "yyyyMMdd'T'HHmmss"))", "DTEND:\(stamp(entry.end, days, "yyyyMMdd'T'HHmmss"))"]
        } else {
            var universal = days
            universal.timeZone = .gmt
            lines += ["DTSTART:\(stamp(entry.start, universal, "yyyyMMdd'T'HHmmss'Z'"))", "DTEND:\(stamp(entry.end, universal, "yyyyMMdd'T'HHmmss'Z'"))"]
        }
        lines.append("SUMMARY:\(plain(entry.title))")
        if !entry.place.isEmpty { lines.append("LOCATION:\(plain(entry.place))") }
        switch entry.status {
        case .sure: break
        case .tentative: lines.append("STATUS:TENTATIVE")
        case .cancelled: lines.append("STATUS:CANCELLED")
        }
        if let own = entry.own { lines.append("ATTENDEE;PARTSTAT=\(own.rawValue):mailto:\(owner)") }
        lines += entry.others.enumerated().map { "ATTENDEE;PARTSTAT=\($1.rawValue):mailto:\($0)@opensteuer.invalid" }
        return lines + ["END:VEVENT"]
    }

    private static func stamp(_ date: Date, _ days: Calendar, _ format: String) -> String {
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.calendar = days
        formatter.timeZone = days.timeZone
        formatter.dateFormat = format
        return formatter.string(from: date)
    }

    /// One line; signs with a meaning in the format are marked as text.
    private static func plain(_ text: String) -> String {
        text.prefix(500).split(whereSeparator: \.isNewline).joined(separator: " ")
            .replacing("\\", with: "\\\\").replacing(",", with: "\\,").replacing(";", with: "\\;")
    }
}

extension CalendarText.Entry {
    init(_ event: EKEvent) {
        let people = event.attendees ?? []
        self.init(title: event.title ?? "", place: event.location ?? "", start: event.startDate, end: event.endDate, allDay: event.isAllDay, floating: event.timeZone == nil)
        status = switch event.status {
        case .canceled: .cancelled
        case .tentative: .tentative
        default: .sure
        }
        own = people.first(where: \.isCurrentUser).map { Answer($0.participantStatus) }
        others = people.filter { !$0.isCurrentUser }.map { Answer($0.participantStatus) }
    }
}

extension CalendarText.Entry.Answer {
    init(_ status: EKParticipantStatus) {
        self = switch status {
        case .accepted, .completed, .inProcess, .delegated: .accepted
        case .declined: .declined
        case .tentative: .tentative
        default: .open
        }
    }
}
