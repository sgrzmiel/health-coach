import Foundation

public struct WorkoutReview: Codable, Identifiable, Sendable {
    public var key: String
    public var date: String
    public var sport: String
    public var title: String
    public var minutes: Double
    public var text: String?
    public var created_at: String?
    public var id: String { key }
}
