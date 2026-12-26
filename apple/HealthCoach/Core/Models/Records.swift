import Foundation

// Health records: blood pressure, lab results, imaging documents.

public struct BpReading: Codable, Hashable, Sendable, Identifiable {
    public var id: Int
    public var date: String
    public var time: String?
    public var sys: Int
    public var dia: Int
    public var pulse: Int?
    /// manual, withings, import
    public var source: String
    public var note: String?
}
public struct BpAverage: Codable, Hashable, Sendable {
    public var sys: Double
    public var dia: Double
    public var pulse: Double?
}
public struct BpData: Codable, Hashable, Sendable {
    public struct Category: Codable, Hashable, Sendable {
        public var key: String
        public var label: String
        public var tone: Tone
    }
    public var readings: [BpReading]
    public var avg_7d: BpAverage?
    public var avg_30d: BpAverage?
    public var category: Category?
    public var advice: String?
}
public struct BpInput: Codable, Hashable, Sendable {
    public var date: String
    public var time: String?
    public var sys: Int
    public var dia: Int
    public var pulse: Int?
    public var note: String?
    public init(date: String, time: String? = nil, sys: Int, dia: Int, pulse: Int? = nil, note: String? = nil) {
        self.date = date; self.time = time; self.sys = sys; self.dia = dia; self.pulse = pulse; self.note = note
    }
}

public enum LabFlag: String, TolerantEnum { case low, high, normal, unknown }
public struct LabEntry: Codable, Hashable, Sendable {
    public var id: Int?
    public var date: String
    public var value: Double?
    public var value_text: String
    public var unit: String?
    public var flag: LabFlag?
    public var ref_low: Double?
    public var ref_high: Double?
    public var ref_text: String?
    /// Only in `LabDetail.history`.
    public var report: String?
    public var lab: String?
}
public struct LabItem: Codable, Hashable, Sendable, Identifiable {
    public var code: String
    public var name: String
    public var unit: String?
    public var latest: LabEntry
    public var previous: LabEntry?
    public var points: [DatedValue]
    public var id: String { code }
}
public struct Labs: Codable, Hashable, Sendable {
    public struct Group: Codable, Hashable, Sendable, Identifiable {
        public var group: String
        public var items: [LabItem]
        public var id: String { group }
    }
    public struct Report: Codable, Hashable, Sendable {
        public var date: String
        public var title: String
        public var lab: String
        public var count: Int
    }
    public var groups: [Group]
    public var reports: [Report]
    public var out_of_range: Int
}
public struct LabDetail: Codable, Hashable, Sendable {
    public var code: String
    public var name: String
    public var unit: String?
    public var group: String
    public var history: [LabEntry]
    public var points: [DatedValue]
}
public struct LabDocument: Codable, Hashable, Sendable, Identifiable {
    public var id: Int
    public var date: String
    public var name: String
    public var lab: String
    public var description: String
    public var conclusion: String
    public var has_file: Bool
}
