import Foundation

struct TrainingDraftSet: Codable, Identifiable, Equatable {
    var id = UUID()
    var kg = ""
    var reps = ""
    var done = false
}

struct TrainingDraftExercise: Codable, Identifiable, Equatable {
    var id = UUID()
    var key: String?
    var name: String
    var target: String
    var cue: String?
    var last: String?
    var sets: [TrainingDraftSet]
    var restS: Int?
}

/// The workout being logged. Kept on disk so it survives leaving the screen and restarting the app.
struct TrainingDraft: Codable, Equatable {
    static let defaultRest = 90

    var title: String
    var date: String
    var startedAt: Date
    var exercises: [TrainingDraftExercise]
    var rpe: Int?
    var notes = ""
    var duration = ""
    var restEnd: Date?
    var restTotal: Int?
    var focusLabel: String?

    init(_ workout: NextWorkout?) {
        title = workout?.title ?? tr("Trening", "Workout")
        date = Day.today
        startedAt = Date()
        if let w = workout, let focus = w.focus, focus != .full {
            focusLabel = w.focus_options?.first { $0.key == focus }?.label
        }
        exercises = (workout?.exercises ?? []).map { e in
            // the lower end of a range such as "8-12"
            let reps = String(e.reps.prefix(while: \.isNumber))
            return TrainingDraftExercise(
                key: e.key, name: e.name, target: "\(e.sets) × \(e.reps)", cue: e.cue,
                last: e.last.map { "\(TrainingLabels.set(weight: $0.weight_kg, reps: $0.reps)) (\(Fmt.shortDate($0.date)))" },
                sets: (0..<max(0, e.sets)).map { _ in TrainingDraftSet(kg: Fmt.input(e.weight_kg), reps: reps) },
                restS: e.rest_s)
        }
    }

    var fullTitle: String { title + (focusLabel.map { " · \($0)" } ?? "") }
    var doneSets: Int { exercises.flatMap(\.sets).filter(\.done).count }
    var totalSets: Int { exercises.reduce(0) { $0 + $1.sets.count } }
    var nextExercise: String? { exercises.first { $0.sets.contains { !$0.done } }?.name }

    /// Changes one set. A corrected weight carries down to the later unfinished sets,
    /// and ticking a set off starts the rest countdown.
    mutating func update(exercise: UUID, set: UUID, kg: String? = nil, reps: String? = nil, done: Bool? = nil) {
        guard let i = exercises.firstIndex(where: { $0.id == exercise }),
              let j = exercises[i].sets.firstIndex(where: { $0.id == set }) else { return }
        if let reps { exercises[i].sets[j].reps = reps }
        if let kg, kg != exercises[i].sets[j].kg {
            exercises[i].sets[j].kg = kg
            for k in exercises[i].sets.indices where k > j && !exercises[i].sets[k].done {
                exercises[i].sets[k].kg = kg
            }
        }
        if let done {
            exercises[i].sets[j].done = done
            let rest = exercises[i].restS ?? Self.defaultRest
            if done && rest > 0 {
                restEnd = Date().addingTimeInterval(TimeInterval(rest))
                restTotal = rest
            }
        }
    }

    /// Only ticked sets are saved.
    var loggedSets: [WorkoutSet] {
        exercises.flatMap { e in
            e.sets.filter(\.done).enumerated().map { index, s in
                WorkoutSet(exercise: e.name, set_idx: index,
                           reps: Fmt.parse(s.reps).map { Int($0.rounded()) }, weight_kg: Fmt.parse(s.kg))
            }
        }
    }

    var request: WorkoutDraft {
        let minutes = Fmt.parse(duration) ?? (Date().timeIntervalSince(startedAt) / 60).rounded()
        // a forgotten draft would otherwise report a days-long workout
        let plausible = minutes > 0 && minutes <= 240 ? Int(minutes.rounded()) : nil
        return WorkoutDraft(date: date, duration_min: plausible, rpe: rpe, notes: notes, sets: loggedSets)
    }
}

@MainActor
final class TrainingDraftStore: ObservableObject {
    static let shared = TrainingDraftStore()

    /// Demo and real workouts are kept apart.
    private var storageKey = "trainingDraft"

    @Published var draft: TrainingDraft? {
        didSet {
            if let draft, let data = try? JSONEncoder().encode(draft) {
                UserDefaults.standard.set(data, forKey: storageKey)
            } else {
                UserDefaults.standard.removeObject(forKey: storageKey)
            }
        }
    }

    private init() { draft = Self.read("trainingDraft") }

    func activate(demo: Bool) {
        let key = demo ? "trainingDraft.demo" : "trainingDraft"
        guard key != storageKey else { return }
        storageKey = key
        draft = Self.read(key)
    }

    func hasDraft(demo: Bool) -> Bool {
        activate(demo: demo)
        return draft != nil
    }

    private static func read(_ key: String) -> TrainingDraft? {
        UserDefaults.standard.data(forKey: key).flatMap { try? JSONDecoder().decode(TrainingDraft.self, from: $0) }
    }
}

/// The variant picked for today; it expires at midnight.
enum TrainingFocusStore {
    /// Views observe this key with `@AppStorage`, so Today and Training always show the same variant.
    static let key = "trainingFocus"
    static func read() -> Focus { focus(from: UserDefaults.standard.string(forKey: key) ?? "") }
    static func focus(from stored: String) -> Focus {
        let parts = stored.split(separator: " ").map(String.init)
        guard parts.count == 2, parts[0] == Day.today else { return .full }
        return Focus(rawValue: parts[1]) ?? .full
    }
    static func save(_ focus: Focus) {
        UserDefaults.standard.set("\(Day.today) \(focus.rawValue)", forKey: key)
    }
}
