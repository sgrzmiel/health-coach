import SwiftUI

// MARK: Labels

extension PlanKind {
    var trainingLabel: String {
        switch self {
        case .strength: return tr("Siła", "Strength")
        case .cardio: return tr("Kondycja", "Cardio")
        case .walk: return tr("Spacer", "Walk")
        case .rest: return tr("Wolne", "Rest")
        case .unknown: return Fmt.dash
        }
    }
    var trainingIcon: String {
        switch self {
        case .strength: return "dumbbell"
        case .cardio: return "figure.outdoor.cycle"
        case .walk: return "figure.walk"
        case .rest: return "moon"
        case .unknown: return "questionmark"
        }
    }
    var trainingColor: Color {
        switch self {
        case .strength: return .purple
        case .cardio: return .blue
        case .walk: return .green
        case .rest, .unknown: return .secondary
        }
    }
    static var trainingChoices: [PlanKind] { [.strength, .cardio, .walk, .rest] }
}

extension PlanStatus {
    var trainingLabel: String {
        switch self {
        case .done: return tr("Zrobione", "Done")
        case .today: return tr("Dziś", "Today")
        case .planned: return tr("Plan", "Planned")
        case .missed: return tr("Opuszczone", "Missed")
        case .unknown: return Fmt.dash
        }
    }
}

enum TrainingLabels {
    /// Movement patterns of the exercise library (app/v2/catalog.py), in display order.
    static let patternKeys = ["squat", "lunge", "hinge", "calf", "horizontal_push", "vertical_push", "horizontal_pull",
                              "vertical_pull", "shoulders", "biceps", "triceps", "core", "carry", "power", "other"]
    static func pattern(_ key: String) -> String {
        switch key {
        case "squat": return tr("Przysiad", "Squat")
        case "lunge": return tr("Wykrok", "Lunge")
        case "hinge": return tr("Zawias biodrowy", "Hip hinge")
        case "calf": return tr("Łydki", "Calves")
        case "horizontal_push": return tr("Pchanie poziome", "Horizontal push")
        case "vertical_push": return tr("Pchanie pionowe", "Vertical push")
        case "horizontal_pull": return tr("Przyciąganie poziome", "Horizontal pull")
        case "vertical_pull": return tr("Przyciąganie pionowe", "Vertical pull")
        case "shoulders": return tr("Barki", "Shoulders")
        case "biceps": return "Biceps"
        case "triceps": return "Triceps"
        case "core": return "Core"
        case "carry": return tr("Noszenie", "Carry")
        case "power": return tr("Moc", "Power")
        case "other": return tr("Inne", "Other")
        default: return key
        }
    }

    static let equipmentKeys = ["rack", "bench", "barbell", "ez_bar", "dumbbell", "plates", "kettlebell", "cable", "landmine",
                                "rings", "straps", "bands", "mat", "ball", "pullup_bar", "bike", "other"]
    static func equipment(_ key: String) -> String {
        switch key {
        case "rack": return "Rack"
        case "bench": return tr("Ławka", "Bench")
        case "barbell": return tr("Sztanga", "Barbell")
        case "ez_bar": return tr("Gryf łamany", "EZ bar")
        case "dumbbell": return tr("Hantle", "Dumbbells")
        case "plates": return tr("Talerze", "Plates")
        case "kettlebell": return "Kettlebell"
        case "cable": return tr("Wyciąg", "Cable")
        case "landmine": return "Landmine"
        case "rings": return tr("Kółka", "Rings")
        case "straps": return tr("Paski", "Straps")
        case "bands": return tr("Gumy", "Bands")
        case "mat": return tr("Mata", "Mat")
        case "ball": return "Slam ball"
        case "pullup_bar": return tr("Drążek", "Pull-up bar")
        case "bike": return tr("Trenażer / rower", "Trainer / bike")
        case "other": return tr("Inne", "Other")
        default: return key
        }
    }

    /// Cardio types accepted by PUT /plan/settings.
    static let cardioKeys = ["indoor_bike", "bike", "run"]
    static func cardio(_ key: String) -> String {
        switch key {
        case "indoor_bike": return tr("Trenażer", "Indoor trainer")
        case "bike": return tr("Rower", "Bike")
        case "run": return tr("Bieg", "Run")
        default: return key
        }
    }

    static func sport(_ key: String) -> String {
        switch key {
        case "walking": return tr("Marsz", "Walk")
        case "running": return tr("Bieg", "Run")
        case "cycling": return tr("Rower", "Ride")
        case "indoor_cycling": return tr("Trenażer", "Indoor ride")
        case "strength_training": return tr("Siła", "Strength")
        case "hiking": return tr("Wędrówka", "Hike")
        default: return key
        }
    }

    /// Weekday name for a 0 = Monday index.
    static func weekday(_ index: Int, short: Bool = false) -> String {
        let f = DateFormatter()
        f.locale = AppLanguage.current.locale
        let names = (short ? f.shortStandaloneWeekdaySymbols : f.standaloneWeekdaySymbols) ?? []
        return names.count == 7 ? names[(index + 1) % 7] : "\(index + 1)"
    }

    static func rest(_ seconds: Int) -> String { tr("przerwa \(seconds) s", "rest \(seconds) s") }

    /// "3 × 8-12 · 40 kg · rest 90 s"
    static func prescription(sets: Int, reps: String, weight: Double?, rest: Int?) -> String {
        var parts = ["\(sets) × \(reps)"]
        if let weight { parts.append("\(Fmt.num(weight)) kg") }
        if let rest, rest > 0 { parts.append(self.rest(rest)) }
        return parts.joined(separator: " · ")
    }

    /// "40 kg × 8"
    static func set(weight: Double?, reps: FlexValue?) -> String {
        (weight.map { "\(Fmt.num($0)) kg × " } ?? "") + (reps?.text ?? Fmt.dash)
    }
}

// MARK: Activity priority

extension Activity {
    var trainingIsWalk: Bool { sport.contains("walk") || sport.contains("hik") }

    /// Strength, cycling, other cardio, walks.
    var trainingRank: Int {
        if sport.contains("strength") { return 0 }
        if trainingIsWalk { return 3 }
        return ["cycling", "biking", "bike", "ride"].contains(where: sport.contains) ? 1 : 2
    }
}

/// All walks as one line: "2 walks · 1 h 10 min · 5.1 km".
func trainingWalkSummary(_ walks: [Activity]) -> String {
    var parts = [plural(walks.count, pl: ("{n} spacer", "{n} spacery", "{n} spacerów"), en: ("{n} walk", "{n} walks")),
                 Fmt.duration(minutes: walks.compactMap(\.duration_min).reduce(0, +))]
    let km = walks.compactMap(\.distance_km).reduce(0, +)
    if km > 0 { parts.append("\(Fmt.dec(km)) km") }
    return parts.joined(separator: " · ")
}

// MARK: Layout helpers

/// Wraps its children onto as many lines as needed.
struct TrainingFlow: Layout {
    var spacing: CGFloat = 8

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        arrange(width: proposal.width ?? .infinity, subviews: subviews).size
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        for (view, frame) in zip(subviews, arrange(width: bounds.width, subviews: subviews).frames) {
            view.place(at: CGPoint(x: bounds.minX + frame.minX, y: bounds.minY + frame.minY), proposal: ProposedViewSize(frame.size))
        }
    }

    private func arrange(width: CGFloat, subviews: Subviews) -> (size: CGSize, frames: [CGRect]) {
        var frames: [CGRect] = []
        var x: CGFloat = 0, y: CGFloat = 0, line: CGFloat = 0, widest: CGFloat = 0
        for view in subviews {
            var size = view.sizeThatFits(.unspecified)
            size.width = min(size.width, width)
            if x > 0, x + size.width > width {
                x = 0
                y += line + spacing
                line = 0
            }
            frames.append(CGRect(origin: CGPoint(x: x, y: y), size: size))
            x += size.width + spacing
            widest = max(widest, x - spacing)
            line = max(line, size.height)
        }
        return (CGSize(width: widest, height: y + line), frames)
    }
}

struct TrainingChip: View {
    let title: String
    let selected: Bool
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Text(title)
                .font(.subheadline.weight(selected ? .semibold : .regular))
                .padding(.horizontal, 12)
                .padding(.vertical, 7)
                .background(selected ? Color.accentColor.opacity(0.18) : Theme.fill, in: Capsule())
                .foregroundStyle(selected ? Color.accentColor : Color.primary)
                .contentShape(Capsule())
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(selected ? .isSelected : [])
    }
}

/// Modal page with its own navigation bar and a close button.
struct TrainingSheet<Content: View>: View {
    @Environment(\.dismiss) private var dismiss
    let title: String
    @ViewBuilder let content: Content

    var body: some View {
        NavigationStack {
            content
                .navigationTitle(title)
                #if os(iOS)
                .navigationBarTitleDisplayMode(.inline)
                #endif
                .toolbar {
                    ToolbarItem(placement: .cancellationAction) {
                        Button(tr("Zamknij", "Close")) { dismiss() }
                    }
                }
        }
        #if os(macOS)
        .frame(width: 500, height: 600)
        #endif
    }
}

extension View {
    /// Return to the grouped look of the app's forms on both platforms.
    func trainingForm() -> some View { formStyle(.grouped) }
}

struct TrainingSearchField: View {
    let prompt: String
    @Binding var text: String

    var body: some View {
        HStack(spacing: 8) {
            Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
            TextField(prompt, text: $text)
                .textFieldStyle(.plain)
                .autocorrectionDisabled()
            if !text.isEmpty {
                Button { text = "" } label: { Image(systemName: "xmark.circle.fill") }
                    .buttonStyle(.plain)
                    .foregroundStyle(.secondary)
                    .accessibilityLabel(tr("Wyczyść", "Clear"))
            }
        }
        .padding(10)
        .background(Theme.card, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
    }
}
