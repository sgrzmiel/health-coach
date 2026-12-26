import Foundation

public enum TargetKind: String, TolerantEnum { case weight, strength, cardio, habit, custom, unknown }
public enum TargetStatus: String, TolerantEnum { case active, paused, done, archived, unknown }
public enum Pace: String, TolerantEnum { case ahead, on, behind, unknown }

/// A goal on the Goals screen. `id == 0` is the primary weight goal and cannot be deleted.
public struct Target: Codable, Hashable, Sendable, Identifiable {
    public var id: Int
    public var kind: TargetKind
    public var title: String
    public var metric: String
    public var unit: String
    public var start_value: Double?
    public var target_value: Double
    public var current_value: Double?
    /// 0...1
    public var progress: Double?
    public var start_date: String
    public var deadline: String?
    public var status: TargetStatus
    public var pace: Pace
    public var required_per_week: Double?
    public var note: String
    public var data_note: String?
    public var primary: Bool
    public var history: [DatedValue]
}
public struct TargetMetric: Codable, Hashable, Sendable, Identifiable {
    public var key: String
    public var label: String
    public var unit: String
    /// "up" or "down"
    public var direction: String
    public var current: Double?
    public var id: String { key }
}
/// POST and PATCH /targets: nil fields are not sent.
public struct TargetInput: Codable, Hashable, Sendable {
    public var kind: TargetKind?
    public var title: String?
    public var metric: String?
    public var unit: String?
    public var start_value: Double?
    public var target_value: Double?
    public var current_value: Double?
    public var deadline: String?
    public var status: TargetStatus?
    public var note: String?
    /// Sends `"deadline": null` to remove an existing deadline.
    public var clearDeadline = false

    public init(kind: TargetKind? = nil, title: String? = nil, metric: String? = nil, unit: String? = nil, start_value: Double? = nil,
                target_value: Double? = nil, current_value: Double? = nil, deadline: String? = nil, status: TargetStatus? = nil,
                note: String? = nil, clearDeadline: Bool = false) {
        self.kind = kind; self.title = title; self.metric = metric; self.unit = unit; self.start_value = start_value
        self.target_value = target_value; self.current_value = current_value; self.deadline = deadline
        self.status = status; self.note = note; self.clearDeadline = clearDeadline
    }

    enum CodingKeys: String, CodingKey { case kind, title, metric, unit, start_value, target_value, current_value, deadline, status, note }

    public func encode(to encoder: Encoder) throws {
        var c = encoder.container(keyedBy: CodingKeys.self)
        try c.encodeIfPresent(kind, forKey: .kind)
        try c.encodeIfPresent(title, forKey: .title)
        try c.encodeIfPresent(metric, forKey: .metric)
        try c.encodeIfPresent(unit, forKey: .unit)
        try c.encodeIfPresent(start_value, forKey: .start_value)
        try c.encodeIfPresent(target_value, forKey: .target_value)
        try c.encodeIfPresent(current_value, forKey: .current_value)
        if clearDeadline { try c.encodeNil(forKey: .deadline) } else { try c.encodeIfPresent(deadline, forKey: .deadline) }
        try c.encodeIfPresent(status, forKey: .status)
        try c.encodeIfPresent(note, forKey: .note)
    }
}
