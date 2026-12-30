import Foundation

// Property names are the JSON keys (snake_case) on purpose: they match web/src/api.ts 1:1 and need
// no key strategy. Dates are "YYYY-MM-DD" strings (see `Day`). Optional means unknown.

/// A string enum that decodes values added by a newer server as `.unknown`.
public protocol TolerantEnum: RawRepresentable, Codable, Hashable, Sendable, CaseIterable where RawValue == String {
    static var unknown: Self { get }
}
extension TolerantEnum {
    public init(from decoder: Decoder) throws {
        let raw = try decoder.singleValueContainer().decode(String.self)
        self = Self(rawValue: raw) ?? Self.unknown
    }
}

public enum Mode: String, TolerantEnum { case normal, sick, travel, `break`, unknown }
public enum Verdict: String, TolerantEnum { case go, easy, rest, unknown }
public enum Tone: String, TolerantEnum { case good, neutral, warn, unknown }

/// A field that the server sends as either a number or a string.
public enum FlexValue: Codable, Hashable, Sendable {
    case number(Double)
    case text(String)

    public init(from decoder: Decoder) throws {
        let c = try decoder.singleValueContainer()
        if let n = try? c.decode(Double.self) { self = .number(n) } else { self = .text(try c.decode(String.self)) }
    }
    public func encode(to encoder: Encoder) throws {
        var c = encoder.singleValueContainer()
        switch self {
        case .number(let n): try c.encode(n)
        case .text(let s): try c.encode(s)
        }
    }
    public var text: String {
        switch self {
        case .number(let n): return Fmt.num(n)
        case .text(let s): return s
        }
    }
    public var number: Double? {
        switch self {
        case .number(let n): return n
        case .text(let s): return Fmt.parse(s)
        }
    }
}

/// `{"items": [...]}` envelope.
public struct Items<T: Codable & Sendable>: Codable, Sendable { public var items: [T] }

public struct AuthStatus: Codable, Hashable, Sendable {
    public var authenticated: Bool
    /// "open", "password" or "oauth"
    public var mode: String
    /// Whether password sign-in is still available.
    public var password: Bool?
    /// Configured OAuth providers: "google", "apple".
    public var providers: [String]?
    public var email: String?

    public var allowsPassword: Bool { password ?? (mode == "password") }
    public var authProviders: [AuthProvider] { (providers ?? []).compactMap(AuthProvider.init) }
}

public enum AuthProvider: String, CaseIterable, Sendable {
    case google, apple
    public var name: String { self == .google ? "Google" : "Apple" }
}

/// Result of sending an entry on to Garmin.
public struct GarminPush: Codable, Hashable, Sendable {
    public enum Status: String, TolerantEnum { case sent, exists, skipped, off, error, unknown }
    public var status: Status
    public var message: String
    public var skipped: [String]?
}
/// Saves of weight, blood pressure and workouts report what happened on Garmin's side.
public struct SaveResult: Codable, Hashable, Sendable { public var garmin: GarminPush? }
