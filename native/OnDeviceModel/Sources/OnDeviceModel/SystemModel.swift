#if canImport(FoundationModels)
    import Foundation
    import FoundationModels

    /// Only `SystemLanguageModel`, which runs on the device. The framework also has a model on Apple's servers
    /// (`PrivateCloudComputeLanguageModel`); it must never be used here, because the answers of a person would leave the device.
    @available(iOS 26.0, macOS 26.0, *)
    struct SystemModel: Sendable {
        /// Room for the marks the framework puts around instructions and prompt.
        private static let margin = 100
        private static let defaultLength = 600

        private let model = SystemLanguageModel.default

        var status: Event {
            switch model.availability {
            case .available:
                guard model.supportsLocale(Locale(identifier: "de_DE")) else {
                    return .status(available: false, reason: .languageMissing, context: nil)
                }
                return .status(available: true, reason: nil, context: model.contextSize)
            case .unavailable(let why):
                let reason: Reason =
                    switch why {
                    case .deviceNotEligible: .deviceNotEligible
                    case .appleIntelligenceNotEnabled: .intelligenceOff
                    case .modelNotReady: .modelNotReady
                    @unknown default: .unknown
                    }
                return .status(available: false, reason: reason, context: nil)
            }
        }

        func write(_ request: Request, say: @escaping @Sendable (Event) -> Void) async {
            if case .status(false, let reason, _) = status { return say(.error(reason ?? .unknown)) }
            do {
                let schema = try request.schema.map(Self.schema)
                let length = request.maxTokens ?? Self.defaultLength
                let sources = request.sources ?? []
                let around = (request.before ?? "") + (request.after ?? "")
                var room = model.contextSize - length - Self.margin
                room -= try await tokens(of: request.instructions ?? "") + tokens(of: around) + tokens(of: schema)
                guard room >= 0 else { return say(.error(.contextFull)) }
                var sizes: [Int] = []
                for source in sources { sizes.append(try await tokens(of: source)) }
                let count = fitting(sizes, into: room)
                say(.reading(sources: count))

                let prompt = (request.before ?? "") + sources.prefix(count).joined() + (request.after ?? "")
                let session = LanguageModelSession(model: model, instructions: request.instructions)
                var options = GenerationOptions()
                // The likeliest word each time: the same question gets the same answer, which can be tested.
                options.samplingMode = .greedy
                options.maximumResponseTokens = length
                if let schema {
                    var last = ""
                    for try await part in session.streamResponse(to: prompt, schema: schema, options: options) {
                        let json = part.rawContent.jsonString
                        if json != last { say(.object(json)) }
                        last = json
                    }
                } else {
                    var written = 0
                    for try await part in session.streamResponse(to: prompt, options: options) {
                        // Snapshots repeat the text so far, some without a new piece.
                        if part.content.count > written { say(.text(String(part.content.dropFirst(written)))) }
                        written = part.content.count
                    }
                }
                say(.end)
            } catch {
                if !Task.isCancelled { say(.error(Self.reason(of: error))) }
            }
        }

        private func tokens(of text: String) async throws -> Int {
            if text.isEmpty { return 0 }
            if #available(iOS 26.4, macOS 26.4, *) { return try await model.tokenCount(for: text) }
            return estimatedTokens(text)
        }

        private func tokens(of schema: GenerationSchema?) async throws -> Int {
            guard let schema else { return 0 }
            if #available(iOS 26.4, macOS 26.4, *) { return try await model.tokenCount(for: schema) }
            return estimatedTokens(schema.debugDescription)
        }

        // MARK: - The form of an answer

        static func schema(_ shape: Shape) throws -> GenerationSchema {
            var count = 0
            func name() -> String {
                count += 1
                return "Part\(count)"
            }
            func dynamic(_ shape: Shape) -> DynamicGenerationSchema {
                switch shape {
                case .object(let properties):
                    return DynamicGenerationSchema(
                        name: name(),
                        properties: properties.map {
                            .init(name: $0.name, description: $0.description, schema: dynamic($0.shape), isOptional: $0.optional ?? false)
                        }
                    )
                case .list(let items, let most): return DynamicGenerationSchema(arrayOf: dynamic(items), maximumElements: most)
                case .choice(let options): return DynamicGenerationSchema(name: name(), anyOf: options)
                case .integer(let from, let to):
                    return DynamicGenerationSchema(type: Int.self, guides: [from.map { .minimum($0) }, to.map { .maximum($0) }].compactMap(\.self))
                case .number(let from, let to):
                    return DynamicGenerationSchema(type: Double.self, guides: [from.map { .minimum($0) }, to.map { .maximum($0) }].compactMap(\.self))
                case .text: return DynamicGenerationSchema(type: String.self)
                case .yesNo: return DynamicGenerationSchema(type: Bool.self)
                case .oneOf(let shapes): return DynamicGenerationSchema(name: name(), anyOf: shapes.map(dynamic))
                }
            }
            return try GenerationSchema(root: dynamic(shape), dependencies: [])
        }

        // MARK: - Errors

        /// The text of an error can repeat the prompt, so only its kind goes on.
        static func reason(of error: any Error) -> Reason {
            if #available(iOS 27.0, macOS 27.0, *) {
                if let error = error as? LanguageModelError {
                    switch error {
                    case .contextSizeExceeded: return .contextFull
                    case .guardrailViolation, .refusal: return .refused
                    case .rateLimited: return .limit
                    case .unsupportedLanguageOrLocale: return .languageMissing
                    default: return .failed
                    }
                }
                if error is SystemLanguageModel.Error { return .modelNotReady }
            }
            return reasonBefore27(of: error)
        }

        @available(iOS, deprecated: 27.0)
        @available(macOS, deprecated: 27.0)
        private static func reasonBefore27(of error: any Error) -> Reason {
            guard let error = error as? LanguageModelSession.GenerationError else { return .failed }
            switch error {
            case .exceededContextWindowSize: return .contextFull
            case .guardrailViolation, .refusal: return .refused
            case .rateLimited: return .limit
            case .assetsUnavailable: return .modelNotReady
            case .unsupportedLanguageOrLocale: return .languageMissing
            default: return .failed
            }
        }
    }
#endif
