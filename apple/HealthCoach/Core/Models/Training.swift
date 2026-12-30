import Foundation

public struct Activity: Codable, Hashable, Sendable, Identifiable {
    public struct Zone: Codable, Hashable, Sendable {
        public var zone: Int
        public var seconds: Double
    }
    public var id: Int
    public var date: String
    public var start_time: String?
    public var sport: String
    public var name: String?
    public var duration_min: Double?
    public var distance_km: Double?
    public var calories: Double?
    public var avg_hr: Double?
    public var max_hr: Double?
    public var elevation_m: Double?
    public var load: Double?
    public var zones: [Zone]?
    public var hr_drift_pct: Double?
}

public struct TrainingWeek: Codable, Hashable, Sendable {
    public struct DaySummary: Codable, Hashable, Sendable, Identifiable {
        public var date: String
        public var activities: Int
        public var minutes: Double?
        public var walk_minutes: Double?
        public var load: Double?
        public var strength: Bool
        public var id: String { date }
    }
    public struct Target: Codable, Hashable, Sendable {
        public var strength: Int
        public var cardio: Int
    }
    public var week_start: String
    public var days: [DaySummary]
    public var minutes_total: Double?
    public var walk_minutes: Double?
    public var cardio_sessions: Int?
    public var z2_minutes: Double?
    public var strength_sessions: Int?
    public var target: Target
}

public enum Focus: String, TolerantEnum { case full, no_legs, upper, legs, core, short, light, unknown }

public struct LastSet: Codable, Hashable, Sendable {
    public var date: String
    public var weight_kg: Double?
    public var reps: FlexValue?
}
public struct WorkoutExercise: Codable, Hashable, Sendable, Identifiable {
    public var key: String
    public var name: String
    public var sets: Int
    public var reps: String
    public var weight_kg: Double?
    public var rest_s: Int?
    public var last: LastSet?
    public var cue: String?
    public var id: String { key }
}
public struct DayRef: Codable, Hashable, Sendable, Identifiable {
    public var id: String
    public var name: String
}
public struct FocusOption: Codable, Hashable, Sendable, Identifiable {
    public var key: Focus
    public var label: String
    public var id: String { key.rawValue }
}
public struct NextWorkout: Codable, Hashable, Sendable {
    public var title: String
    public var note: String
    public var exercises: [WorkoutExercise]
    public var day_id: String?
    public var days: [DayRef]?
    public var focus: Focus?
    public var focus_options: [FocusOption]?
    public var focus_note: String?
}

public struct WorkoutSet: Codable, Hashable, Sendable {
    public var exercise: String
    public var set_idx: Int
    public var reps: Int?
    public var weight_kg: Double?
    public init(exercise: String, set_idx: Int, reps: Int?, weight_kg: Double?) {
        self.exercise = exercise; self.set_idx = set_idx; self.reps = reps; self.weight_kg = weight_kg
    }
}
public struct Workout: Codable, Hashable, Sendable, Identifiable {
    public var id: Int
    public var date: String
    public var duration_min: Int?
    public var rpe: Int?
    public var notes: String?
    public var sets: [WorkoutSet]
    public var volume_kg: Double?
}
public struct WorkoutDraft: Codable, Hashable, Sendable {
    public var date: String
    public var duration_min: Int?
    public var rpe: Int?
    public var notes: String
    public var sets: [WorkoutSet]
    public init(date: String, duration_min: Int? = nil, rpe: Int? = nil, notes: String = "", sets: [WorkoutSet]) {
        self.date = date; self.duration_min = duration_min; self.rpe = rpe; self.notes = notes; self.sets = sets
    }
}

// MARK: Gym: equipment, program, exercise library

public struct EquipmentItem: Codable, Hashable, Sendable, Identifiable {
    public var id: Int
    public var name: String
    public var kind: String
    public var detail: String
}
public struct EquipmentDraft: Codable, Hashable, Sendable {
    public var name: String?
    public var kind: String?
    public var detail: String?
    public init(name: String? = nil, kind: String? = nil, detail: String? = nil) {
        self.name = name; self.kind = kind; self.detail = detail
    }
}

public struct ProgramExercise: Codable, Hashable, Sendable, Identifiable {
    public var key: String
    public var name: String
    public var sets: Int
    public var reps: String
    public var weight_kg: Double?
    public var rest_s: Int?
    public var cue: String?
    public var id: String { key }
    public init(key: String, name: String, sets: Int, reps: String, weight_kg: Double? = nil, rest_s: Int? = nil, cue: String? = nil) {
        self.key = key; self.name = name; self.sets = sets; self.reps = reps
        self.weight_kg = weight_kg; self.rest_s = rest_s; self.cue = cue
    }
}
public struct ProgramDay: Codable, Hashable, Sendable, Identifiable {
    public var id: String
    public var name: String
    public var exercises: [ProgramExercise]
    public init(id: String, name: String, exercises: [ProgramExercise]) {
        self.id = id; self.name = name; self.exercises = exercises
    }
}
public struct Program: Codable, Hashable, Sendable {
    public var days: [ProgramDay]
    public init(days: [ProgramDay]) { self.days = days }
}

public struct LibraryExercise: Codable, Hashable, Sendable, Identifiable {
    public struct Best: Codable, Hashable, Sendable {
        public var date: String
        public var weight_kg: Double?
        public var reps: FlexValue?
        public var e1rm_kg: Double?
    }
    public var key: String
    public var name: String
    public var pattern: String
    public var muscles: [String]
    public var equipment: [String]
    public var cue: String?
    public var available: Bool
    public var in_program: Bool
    public var last: LastSet?
    public var best: Best?
    public var id: String { key }
}
public struct NewExercise: Codable, Hashable, Sendable {
    public var name: String
    public var pattern: String
    public var muscles: [String]
    public var equipment: [String]
    public var cue: String?
    public init(name: String, pattern: String, muscles: [String], equipment: [String], cue: String? = nil) {
        self.name = name; self.pattern = pattern; self.muscles = muscles; self.equipment = equipment; self.cue = cue
    }
}
public struct ExercisePoint: Codable, Hashable, Sendable, Identifiable {
    public var date: String
    public var top_weight_kg: Double?
    public var reps: Double?
    public var e1rm_kg: Double?
    public var volume_kg: Double?
    public var id: String { date }
}
public struct ExerciseHistory: Codable, Hashable, Sendable { public var points: [ExercisePoint] }

public struct GarminName: Codable, Hashable, Sendable {
    public var category: String
    public var name: String
    public var pl: String
    public var en: String
    public var approx: String?
}
public struct GarminIndex: Codable, Hashable, Sendable {
    /// exercise key -> Garmin name
    public var items: [String: GarminName]
    /// lowercased exercise name -> exercise key
    public var names: [String: String]
}
public struct ExerciseGuide: Codable, Hashable, Sendable {
    public var key: String
    public var name: String
    public var garmin: GarminName?
    public var muscles: [String]
    public var cue: String?
    public var setup: String?
    public var steps: [String]
    public var mistakes: [String]
    /// absolute image URLs
    public var images: [String]
}

// MARK: Weekly plan

public enum PlanKind: String, TolerantEnum { case strength, cardio, walk, rest, unknown }
public enum PlanStatus: String, TolerantEnum { case done, today, planned, missed, unknown }
public struct PlanDay: Codable, Hashable, Sendable, Identifiable {
    public var date: String
    public var kind: PlanKind
    public var title: String
    public var detail: String
    public var duration_min: Int?
    public var zone: Int?
    public var day_id: String?
    public var status: PlanStatus
    public var actual: String?
    public var overridden: Bool
    public var id: String { date }
}
public struct Plan: Codable, Hashable, Sendable {
    public struct Summary: Codable, Hashable, Sendable {
        public var strength: Int
        public var cardio: Int
        public var z2_min: Int
        public var done: Int
        public var planned: Int
    }
    public var week_start: String
    public var days: [PlanDay]
    public var rationale: [String]
    public var summary: Summary
}
public struct PlanOverride: Codable, Hashable, Sendable {
    public var date: String
    public var kind: PlanKind
    public var title: String
    public var detail: String
    public var duration_min: Int?
    public var zone: Int?
    public var day_id: String?
    public init(date: String, kind: PlanKind, title: String, detail: String = "", duration_min: Int? = nil, zone: Int? = nil, day_id: String? = nil) {
        self.date = date; self.kind = kind; self.title = title; self.detail = detail
        self.duration_min = duration_min; self.zone = zone; self.day_id = day_id
    }
}
public struct PlanSettings: Codable, Hashable, Sendable {
    public var strength_per_week: Int
    public var cardio_per_week: Int
    /// 0 = Monday
    public var strength_weekdays: [Int]
    public var long_weekday: Int
    public var cardio_types: [String]
}
