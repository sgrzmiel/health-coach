import Foundation

public enum DataSourceName: String, TolerantEnum { case garmin, withings, fitatu, unknown }

public struct Readiness: Codable, Hashable, Sendable {
    public var score: Double?
    public var verdict: Verdict
    public var title: String
    public var reasons: [String]
    public var data_date: String?
}

public struct Freshness: Codable, Hashable, Sendable, Identifiable {
    public var source: DataSourceName
    public var last_date: String?
    public var days_old: Int?
    public var connected: Bool
    public var id: String { source.rawValue }
}

public struct Today: Codable, Hashable, Sendable {
    public struct Weight: Codable, Hashable, Sendable {
        public var latest_kg: Double?
        public var latest_date: String?
        public var trend_kg: Double?
        public var change_7d_kg: Double?
        public var change_30d_kg: Double?
    }
    public struct Goal: Codable, Hashable, Sendable {
        public var weight_kg: Double?
        public var date: String?
        public var remaining_kg: Double?
        public var eta_date: String?
        public var pace_kg_per_week: Double?
    }
    public struct Energy: Codable, Hashable, Sendable {
        public var eaten_kcal: Double?
        /// "app" or "fitatu"
        public var source: String?
        public var protein_g: Double?
        public var carbs_g: Double?
        public var fat_g: Double?
        public var predicted_burn_kcal: Double?
        public var burn_low: Double?
        public var burn_high: Double?
        public var burn_so_far_kcal: Double?
        public var burn_override_kcal: Double?
        public var burn_as_of: String?
        public var burn_resting_kcal: Double?
        public var budget_kcal: Double?
        public var remaining_kcal: Double?
        public var protein_target_g: Double?
        public var protein_remaining_g: Double?
    }
    public struct Daily: Codable, Hashable, Sendable {
        public var date: String?
        public var steps: Double?
        public var sleep_hours: Double?
        public var sleep_score: Double?
        public var hrv: Double?
        public var resting_hr: Double?
        public var stress: Double?
        public var body_battery: Double?
    }
    public struct Insight: Codable, Hashable, Sendable {
        public var title: String
        public var body: String
        public var tone: Tone
    }

    public var date: String
    public var mode: Mode
    public var weight: Weight
    public var goal: Goal
    public var energy: Energy
    public var readiness: Readiness
    public var daily: Daily
    public var insight: Insight
    public var freshness: [Freshness]
}

public struct Refreshed: Codable, Hashable, Sendable { public var refreshed: Bool }

public struct WeightPoint: Codable, Hashable, Sendable, Identifiable {
    public var date: String
    public var kg: Double?
    public var trend_kg: Double?
    public var fat_pct: Double?
    public var muscle_kg: Double?
    public var id: String { date }
}
public struct WeightData: Codable, Hashable, Sendable {
    public struct Stats: Codable, Hashable, Sendable {
        public var min_kg: Double?
        public var max_kg: Double?
        public var change_kg: Double?
        public var rate_kg_per_week: Double?
        public var bmi: Double?
        public var tdee_kcal: Double?
        public var avg_intake_kcal: Double?
    }
    public var points: [WeightPoint]
    public var stats: Stats
}

public struct EnergyDay: Codable, Hashable, Sendable, Identifiable {
    public var date: String
    public var eaten: Double?
    public var burn: Double?
    public var deficit: Double?
    public var protein_g: Double?
    public var complete: Bool
    public var id: String { date }
}
public struct EnergyData: Codable, Hashable, Sendable {
    public var days: [EnergyDay]
    public var avg_deficit: Double?
    public var avg_protein_g: Double?
}

public struct DatedValue: Codable, Hashable, Sendable, Identifiable {
    public var date: String
    public var value: Double?
    public var id: String { date }
}

public struct HealthMetric: Codable, Hashable, Sendable, Identifiable {
    /// sleep_hours, sleep_score, hrv, resting_hr, stress, steps, vo2max
    public var key: String
    public var label: String
    public var unit: String
    public var latest: Double?
    public var latest_date: String?
    public var avg_7d: Double?
    public var baseline_28d: Double?
    public var status: Tone
    public var note: String
    public var points: [DatedValue]
    public var id: String { key }
}
public struct HealthData: Codable, Hashable, Sendable { public var metrics: [HealthMetric] }

public struct SyncResult: Codable, Hashable, Sendable, Identifiable {
    public var source: String
    public var ok: Bool
    public var message: String
    public var id: String { source }
}
public struct SyncResponse: Codable, Hashable, Sendable { public var results: [SyncResult] }

// MARK: Goals parameters and settings

public struct Goals: Codable, Hashable, Sendable {
    public var goal_weight_kg: Double?
    /// "" when not set
    public var goal_date: String?
    public var deficit_kcal: Double?
    public var protein_target_g: Double?
    public var height_cm: Double?
    public var birth_year: Int?
    public var mode: Mode
}
/// PUT /goals: only the set fields are sent.
public struct GoalsPatch: Codable, Hashable, Sendable {
    public var goal_weight_kg: Double?
    public var goal_date: String?
    public var deficit_kcal: Double?
    public var protein_target_g: Double?
    public var height_cm: Double?
    public var birth_year: Int?
    public var mode: Mode?
    public init(goal_weight_kg: Double? = nil, goal_date: String? = nil, deficit_kcal: Double? = nil,
                protein_target_g: Double? = nil, height_cm: Double? = nil, birth_year: Int? = nil, mode: Mode? = nil) {
        self.goal_weight_kg = goal_weight_kg; self.goal_date = goal_date; self.deficit_kcal = deficit_kcal
        self.protein_target_g = protein_target_g; self.height_cm = height_cm; self.birth_year = birth_year; self.mode = mode
    }
}

public enum Provider: String, TolerantEnum { case auto, anthropic, deepseek, ollama, unknown }
public struct Settings: Codable, Hashable, Sendable {
    public struct LLM: Codable, Hashable, Sendable {
        public struct Available: Codable, Hashable, Sendable {
            public var anthropic: Bool
            public var deepseek: Bool
            public var ollama: Bool
        }
        public var provider: Provider
        public var anthropic_model: String
        public var deepseek_model: String
        public var ollama_model: String
        public var available: Available
    }
    public var llm: LLM
}
public struct SettingsPatch: Codable, Hashable, Sendable {
    public var provider: Provider?
    public var anthropic_model: String?
    public var deepseek_model: String?
    public var ollama_model: String?
    public init(provider: Provider? = nil, anthropic_model: String? = nil, deepseek_model: String? = nil, ollama_model: String? = nil) {
        self.provider = provider; self.anthropic_model = anthropic_model
        self.deepseek_model = deepseek_model; self.ollama_model = ollama_model
    }
}
public struct PushSettings: Codable, Hashable, Sendable { public var auto: Bool }

// MARK: Movement

public enum MovementPeriod: String, TolerantEnum { case week, month, year, unknown }
public struct Movement: Codable, Hashable, Sendable {
    public struct Best: Codable, Hashable, Sendable {
        public var date: String
        public var steps: Double
    }
    public struct Summary: Codable, Hashable, Sendable {
        public var steps: Double?
        public var km: Double?
        public var avg_steps: Double?
        public var days: Int
        public var best: Best?
    }
    public struct Distance: Codable, Hashable, Sendable {
        public var steps: Double?
        public var km: Double?
    }
    public struct Bar: Codable, Hashable, Sendable, Identifiable {
        public var date: String
        public var steps: Double?
        public var km: Double?
        public var id: String { date }
    }
    public struct Activity: Codable, Hashable, Sendable, Identifiable {
        public var key: String
        public var label: String
        public var count: Int
        public var km: Double
        public var minutes: Double
        public var id: String { key }
    }
    public var period: MovementPeriod
    public var offset: Int
    public var start: String
    public var end: String
    public var today: Distance
    public var total: Summary
    public var previous: Summary
    public var bars: [Bar]
    public var activities: [Activity]
    public var has_older: Bool
    public var activities_since: String?
}
