import Foundation

/// What Python asks (assist/device.py). One JSON object.
public struct Request: Codable, Sendable, Equatable {
    public enum Task: String, Codable, Sendable {
        case status, write
    }

    public var task: Task
    /// The rules; only text of the program, never of a person.
    public var instructions: String?
    /// The prompt: `before`, then as many `sources` as fit, the best first, then `after`.
    public var before: String?
    public var sources: [String]?
    public var after: String?
    public var schema: Shape?
    public var maxTokens: Int?

    enum CodingKeys: String, CodingKey {
        case task, instructions, before, sources, after, schema
        case maxTokens = "max_tokens"
    }
}

/// The form of an answer: the part of JSON Schema that is needed here, with the properties in a fixed order.
public indirect enum Shape: Codable, Sendable, Equatable {
    public struct Property: Codable, Sendable, Equatable {
        public var name: String
        public var description: String?
        public var optional: Bool?
        public var shape: Shape
    }

    case object([Property])
    case list(Shape, atMost: Int?)
    case choice([String])
    case integer(from: Int?, to: Int?)
    case number(from: Double?, to: Double?)
    case text
    case yesNo
    case oneOf([Shape])

    private enum Kind: String, Codable {
        case object, list, choice, integer, number, text
        case oneOf = "one_of"
        case yesNo = "yes_no"
    }

    private enum CodingKeys: String, CodingKey {
        case type, properties, items, most, options, minimum, maximum, shapes
    }

    public init(from decoder: any Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        switch try values.decode(Kind.self, forKey: .type) {
        case .object: self = .object(try values.decode([Property].self, forKey: .properties))
        case .list:
            self = .list(try values.decode(Shape.self, forKey: .items), atMost: try values.decodeIfPresent(Int.self, forKey: .most))
        case .choice: self = .choice(try values.decode([String].self, forKey: .options))
        case .integer:
            self = .integer(from: try values.decodeIfPresent(Int.self, forKey: .minimum), to: try values.decodeIfPresent(Int.self, forKey: .maximum))
        case .number:
            self = .number(from: try values.decodeIfPresent(Double.self, forKey: .minimum), to: try values.decodeIfPresent(Double.self, forKey: .maximum))
        case .text: self = .text
        case .yesNo: self = .yesNo
        case .oneOf: self = .oneOf(try values.decode([Shape].self, forKey: .shapes))
        }
    }

    public func encode(to encoder: any Encoder) throws {
        var values = encoder.container(keyedBy: CodingKeys.self)
        switch self {
        case .object(let properties):
            try values.encode(Kind.object, forKey: .type)
            try values.encode(properties, forKey: .properties)
        case .list(let items, let most):
            try values.encode(Kind.list, forKey: .type)
            try values.encode(items, forKey: .items)
            try values.encodeIfPresent(most, forKey: .most)
        case .choice(let options):
            try values.encode(Kind.choice, forKey: .type)
            try values.encode(options, forKey: .options)
        case .integer(let from, let to):
            try values.encode(Kind.integer, forKey: .type)
            try values.encodeIfPresent(from, forKey: .minimum)
            try values.encodeIfPresent(to, forKey: .maximum)
        case .number(let from, let to):
            try values.encode(Kind.number, forKey: .type)
            try values.encodeIfPresent(from, forKey: .minimum)
            try values.encodeIfPresent(to, forKey: .maximum)
        case .text: try values.encode(Kind.text, forKey: .type)
        case .yesNo: try values.encode(Kind.yesNo, forKey: .type)
        case .oneOf(let shapes):
            try values.encode(Kind.oneOf, forKey: .type)
            try values.encode(shapes, forKey: .shapes)
        }
    }
}

/// Why there is no model or no answer. Python knows the German words for each.
public enum Reason: String, Codable, Sendable {
    case osTooOld = "os_too_old"
    case deviceNotEligible = "device_not_eligible"
    case intelligenceOff = "intelligence_off"
    case modelNotReady = "model_not_ready"
    case languageMissing = "language_missing"
    case unknown

    case badRequest = "bad_request"
    case contextFull = "context_full"
    case refused
    case limit
    case failed
}

/// One line of the answer.
public enum Event: Sendable, Equatable {
    case status(available: Bool, reason: Reason?, context: Int?)
    /// How many of the sources the model reads; always the first before any text.
    case reading(sources: Int)
    /// The next piece of a free text.
    case text(String)
    /// The object as far as it is written, as JSON.
    case object(String)
    case end
    case error(Reason)

    /// JSON and a line break, so that a reader needs no other mark between two events.
    public var line: Data {
        let fields: [String: Any]
        switch self {
        case .status(let available, let reason, let context):
            fields = ["type": "status", "available": available, "reason": reason?.rawValue ?? NSNull(), "context": context ?? NSNull()]
        case .reading(let sources): fields = ["type": "reading", "sources": sources]
        case .text(let text): fields = ["type": "text", "text": text]
        case .object(let json): fields = ["type": "object", "object": json]
        case .end: fields = ["type": "end"]
        case .error(let reason): fields = ["type": "error", "reason": reason.rawValue]
        }
        // Only strings, numbers and null, which always encode.
        let data = (try? JSONSerialization.data(withJSONObject: fields, options: [.sortedKeys, .withoutEscapingSlashes])) ?? Data()
        return data + Data("\n".utf8)
    }
}
