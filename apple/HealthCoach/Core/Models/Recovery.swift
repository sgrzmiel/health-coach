import Foundation

// Sleep, performance (recovery / strain), journal, weekly report.

public struct Night: Codable, Hashable, Sendable, Identifiable {
    public var date: String
    public var hours: Double?
    public var score: Double?
    public var deep_s: Double?
    public var light_s: Double?
    public var rem_s: Double?
    public var awake_s: Double?
    /// "HH:MM"
    public var bed_time: String?
    public var wake_time: String?
    public var spo2: Double?
    public var respiration: Double?
    public var sleep_stress: Double?
    public var id: String { date }
}
public struct SleepInsight: Codable, Hashable, Sendable {
    public var title: String
    public var body: String
    public var tone: Tone
}
public struct SleepData: Codable, Hashable, Sendable {
    public struct Average: Codable, Hashable, Sendable {
        public var hours: Double?
        public var score: Double?
        public var deep_pct: Double?
        public var rem_pct: Double?
    }
    public struct Regularity: Codable, Hashable, Sendable {
        public var bed_std_min: Double?
        public var wake_std_min: Double?
        public var avg_bed: String?
        public var avg_wake: String?
    }
    public var last: Night?
    public var avg_7d: Average?
    public var baseline_28d: Average?
    public var debt_h_7d: Double?
    public var need_h: Double
    public var regularity: Regularity?
    public var insights: [SleepInsight]
    public var nights: [Night]
}

public enum Band: String, TolerantEnum { case green, yellow, red, unknown }
public struct Performance: Codable, Hashable, Sendable {
    public struct RecoveryPart: Codable, Hashable, Sendable, Identifiable {
        public var key: String
        public var label: String
        public var value: Double?
        public var baseline: Double?
        public var unit: String
        public var score: Double?
        public var weight: Double?
        public var id: String { key }
    }
    public struct Recovery: Codable, Hashable, Sendable {
        public var score: Double?
        public var band: Band?
        public var parts: [RecoveryPart]
        public var summary: String
    }
    public struct StrainPart: Codable, Hashable, Sendable {
        public var label: String
        public var value: FlexValue?
    }
    public struct Strain: Codable, Hashable, Sendable {
        /// 0...21
        public var score: Double?
        public var target_low: Double?
        public var target_high: Double?
        public var parts: [StrainPart]
        public var summary: String
    }
    public struct NeedPart: Codable, Hashable, Sendable {
        public var label: String
        public var hours: Double
    }
    public struct SleepCoach: Codable, Hashable, Sendable {
        public var performance_pct: Double?
        public var need_h: Double?
        public var need_parts: [NeedPart]
        public var slept_h: Double?
        public var recommended_bedtime: String?
        public var wake_time: String?
    }
    public struct Monitor: Codable, Hashable, Sendable, Identifiable {
        public enum State: String, TolerantEnum { case `in`, above, below, unknown }
        public var key: String
        public var label: String
        public var value: Double?
        public var unit: String
        public var low: Double?
        public var high: Double?
        public var state: State
        public var id: String { key }
    }
    public var date: String
    public var data_date: String?
    public var recovery: Recovery
    public var strain: Strain
    public var sleep: SleepCoach
    public var monitor: [Monitor]
}
public struct PerfDay: Codable, Hashable, Sendable, Identifiable {
    public var date: String
    public var recovery: Double?
    public var strain: Double?
    public var sleep_pct: Double?
    public var id: String { date }
}
public struct PerfHistory: Codable, Hashable, Sendable { public var days: [PerfDay] }

public struct JournalItem: Codable, Hashable, Sendable, Identifiable {
    public var key: String
    public var label: String
    /// "bool" (0/1) or "scale" (1...5)
    public var kind: String
    public var value: Double?
    public var id: String { key }
}
public struct Journal: Codable, Hashable, Sendable {
    public var date: String
    public var items: [JournalItem]
}
public struct JournalInsight: Codable, Hashable, Sendable, Identifiable {
    public var key: String
    public var label: String
    public var effect_pct: Double?
    public var n_with: Int
    public var n_without: Int
    public var text: String
    public var id: String { key }
}
public struct JournalInsights: Codable, Hashable, Sendable {
    public var items: [JournalInsight]
    public var note: String
}
public struct WeeklyReport: Codable, Hashable, Sendable {
    public var start: String
    public var end: String
    public var recovery_avg: Double?
    public var strain_avg: Double?
    public var sleep_avg_h: Double?
    public var sleep_pct_avg: Double?
    public var weight_change_kg: Double?
    public var avg_deficit_kcal: Double?
    public var avg_protein_g: Double?
    public var strength_sessions: Int?
    public var z2_minutes: Double?
    public var wins: [String]
    public var focus: String?
}
