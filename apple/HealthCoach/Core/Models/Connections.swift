import Foundation

/// One integration key of the signed-in profile. Secrets never come back: only `set` and a masked `preview`.
public struct KeyItem: Codable, Hashable, Identifiable, Sendable {
    public var key: String
    /// "ai", "garmin", "fitatu", "withings" or "login"
    public var group: String
    public var secret: Bool
    public var set: Bool
    public var value: String?
    public var preview: String?
    public var id: String { key }
}

public struct KeysData: Codable, Hashable, Sendable {
    /// The owner also configures the sign-in providers.
    public var owner: Bool
    public var items: [KeyItem]
}

public struct GarminStatus: Codable, Hashable, Sendable {
    /// "idle", "in_progress", "mfa_pending", "success" or "error"
    public var status: String?
    public var logged_in: Bool?
    public var needs_mfa: Bool?
    public var error: String?
    public var connected: Bool { status == "success" || logged_in == true }
}

public struct ConnectionStatus: Codable, Hashable, Sendable {
    public var connected: Bool
}
