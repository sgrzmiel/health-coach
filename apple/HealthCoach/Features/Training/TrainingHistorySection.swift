import SwiftUI

struct TrainingHistorySection: View {
    var body: some View {
        AsyncContent(load: { try await $0.trainingWeek() }) { week, _ in
            TrainingMovementCard(week: week)
        }
        WorkoutReviewsCard(days: 30)
        AsyncContent(load: { try await $0.workouts() }) { workouts, _ in
            TrainingWorkoutsCard(workouts: workouts)
        }
        AsyncContent(load: { try await $0.activities(days: 30) }) { activities, _ in
            TrainingActivitiesCard(activities: activities)
        }
    }
}

private struct TrainingMovementCard: View {
    let week: TrainingWeek

    var body: some View {
        let longest = max(30, week.days.compactMap(\.minutes).max() ?? 0)
        let cardio = week.cardio_sessions ?? max(0, week.days.reduce(0) { $0 + $1.activities } - (week.strength_sessions ?? 0))

        Card(tr("Treningi w tym tygodniu", "Training this week")) {
            HStack(alignment: .bottom, spacing: 8) {
                ForEach(week.days) { day in
                    VStack(spacing: 4) {
                        ZStack(alignment: .bottom) {
                            RoundedRectangle(cornerRadius: 5).fill(Theme.fill)
                            RoundedRectangle(cornerRadius: 5).fill(Color.blue)
                                .frame(height: 90 * CGFloat((day.minutes ?? 0) / longest))
                        }
                        .frame(height: 90)
                        Circle().fill(day.strength ? Color.purple : .clear).frame(width: 6, height: 6)
                        Text(Fmt.weekday(day.date))
                            .font(.caption2.weight(day.date == Day.today ? .bold : .regular))
                            .foregroundStyle(day.date == Day.today ? .primary : .secondary)
                    }
                    .frame(maxWidth: .infinity)
                    .accessibilityElement(children: .ignore)
                    .accessibilityLabel("\(Fmt.shortDate(day.date)): \(Fmt.duration(minutes: day.minutes))" + (day.strength ? tr(", siła", ", strength") : ""))
                }
            }
            target(tr("Siła", "Strength"), week.strength_sessions, week.target.strength, .purple)
            target("Cardio", cardio, week.target.cardio, .blue)
            Text(tr("\(Fmt.duration(minutes: week.minutes_total)) treningu, w tym \(Fmt.duration(minutes: week.z2_minutes)) w strefie 2. Kropka = dzień z siłą.",
                    "\(Fmt.duration(minutes: week.minutes_total)) of training, \(Fmt.duration(minutes: week.z2_minutes)) of it in zone 2. A dot marks a strength day."))
                .font(.caption).foregroundStyle(.secondary)
            if let walked = week.walk_minutes, walked > 0 {
                Text(tr("Spacery osobno: \(Fmt.duration(minutes: walked)).", "Walks, counted apart: \(Fmt.duration(minutes: walked))."))
                    .font(.caption).foregroundStyle(.secondary)
            }
        }
    }

    private func target(_ label: String, _ value: Int?, _ goal: Int, _ color: Color) -> some View {
        VStack(spacing: 4) {
            HStack {
                Text(label)
                Spacer()
                Text("\(Fmt.int(value)) / \(goal)").font(.subheadline.weight(.semibold)).monospacedDigit()
            }
            ProgressView(value: Double(min(value ?? 0, max(goal, 1))), total: Double(max(goal, 1))).tint(color)
        }
    }
}

private struct TrainingWorkoutsCard: View {
    @EnvironmentObject private var session: AppSession
    @StateObject private var action = ActionRunner()
    let workouts: [Workout]
    @State private var open: Int?
    @State private var deleting: Workout?

    var body: some View {
        Card(tr("Siłownia", "Gym")) {
            if workouts.isEmpty {
                EmptyStateView(icon: "dumbbell", text: tr("Pierwszy zapisany trening pojawi się tutaj.", "Your first logged workout will appear here."))
            }
            VStack(spacing: 0) {
                ForEach(workouts) { w in
                    Button {
                        withAnimation { open = open == w.id ? nil : w.id }
                    } label: {
                        row(w)
                    }
                    .buttonStyle(.plain)
                    if open == w.id { detail(w) }
                    if w.id != workouts.last?.id { Divider() }
                }
            }
        }
        .actionAlert(action)
        .confirmationDialog(tr("Usunąć ten trening?", "Delete this workout?"),
                            isPresented: Binding(get: { deleting != nil }, set: { if !$0 { deleting = nil } }),
                            titleVisibility: .visible, presenting: deleting) { w in
            Button(tr("Usuń trening", "Delete workout"), role: .destructive) {
                let api = session.api
                action.run { try await api.deleteWorkout(id: w.id) } then: { session.reloadData() }
            }
        } message: { w in
            Text(Fmt.longDate(w.date))
        }
    }

    private func row(_ w: Workout) -> some View {
        let sets = plural(w.sets.count, pl: ("{n} seria", "{n} serie", "{n} serii"), en: ("{n} set", "{n} sets"))
        var parts = [sets, Fmt.duration(minutes: w.duration_min.map(Double.init))]
        if let rpe = w.rpe { parts.append("RPE \(rpe)") }
        return HStack {
            VStack(alignment: .leading, spacing: 1) {
                Text(Fmt.shortDate(w.date)).font(.body.weight(.medium))
                Text(parts.joined(separator: " · ")).font(.caption).foregroundStyle(.secondary)
            }
            Spacer(minLength: 4)
            Text("\(Fmt.int(w.volume_kg)) kg").font(.subheadline).monospacedDigit()
            Image(systemName: open == w.id ? "chevron.up" : "chevron.down").font(.caption).foregroundStyle(.tertiary)
        }
        .padding(.vertical, 8)
        .contentShape(Rectangle())
    }

    private func detail(_ w: Workout) -> some View {
        var names: [String] = []
        for s in w.sets where !names.contains(s.exercise) { names.append(s.exercise) }
        return VStack(alignment: .leading, spacing: 8) {
            ForEach(names, id: \.self) { name in
                HStack(spacing: 8) {
                    VStack(alignment: .leading, spacing: 1) {
                        Text(name).font(.subheadline.weight(.semibold))
                        Text(w.sets.filter { $0.exercise == name }.map { s in
                            (s.weight_kg.map { "\(Fmt.num($0))×" } ?? "") + (s.reps.map(String.init) ?? Fmt.dash)
                        }.joined(separator: ", "))
                            .font(.subheadline).foregroundStyle(.secondary)
                        TrainingGarminLabel(key: nil, name: name)
                    }
                    Spacer(minLength: 4)
                    TrainingGuideButton(key: nil, name: name)
                }
            }
            if let notes = w.notes, !notes.isEmpty {
                Text(notes).font(.callout).foregroundStyle(.secondary)
            }
            Button(tr("Usuń trening", "Delete workout"), role: .destructive) { deleting = w }
                .buttonStyle(.borderless)
                .disabled(action.busy)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(.bottom, 10)
    }
}

private struct TrainingActivitiesCard: View {
    let activities: [Activity]
    @State private var all = false

    var body: some View {
        let training = activities.filter { !$0.trainingIsWalk }
        let walks = activities.filter(\.trainingIsWalk)

        Card(tr("Aktywności · 30 dni", "Activities · 30 days")) {
            if activities.isEmpty {
                EmptyStateView(icon: "figure.outdoor.cycle", text: tr("Brak aktywności z zegarka w tym okresie.", "No watch activities in this period."))
            }
            ForEach(all ? training : Array(training.prefix(7))) { TrainingActivityRow(activity: $0) }
            if training.count > 7 {
                Button(all ? tr("Zwiń", "Show less") : tr("Pokaż wszystkie (\(training.count))", "Show all (\(training.count))")) {
                    withAnimation { all.toggle() }
                }
                .buttonStyle(.borderless)
            }
            if !walks.isEmpty {
                Label(trainingWalkSummary(walks), systemImage: "figure.walk")
                    .font(.caption).foregroundStyle(.secondary)
            }
        }
    }
}

private struct TrainingActivityRow: View {
    let activity: Activity

    private static func color(_ zone: Int) -> Color {
        switch zone {
        case 1: return .gray
        case 2: return .blue
        case 3: return .green
        case 4: return .yellow
        default: return .orange
        }
    }

    private var meta: String {
        var parts = [Fmt.duration(minutes: activity.duration_min)]
        if let km = activity.distance_km { parts.append("\(Fmt.dec(km)) km") }
        if let hr = activity.avg_hr { parts.append(tr("śr. \(Fmt.int(hr)) bpm", "avg \(Fmt.int(hr)) bpm")) }
        if let kcal = activity.calories { parts.append("\(Fmt.int(kcal)) kcal") }
        return parts.joined(separator: " · ")
    }

    var body: some View {
        let zones = activity.zones ?? []
        let total = zones.reduce(0) { $0 + $1.seconds }
        let title = activity.name.flatMap { $0.isEmpty ? nil : $0 } ?? TrainingLabels.sport(activity.sport)

        VStack(alignment: .leading, spacing: 4) {
            HStack(alignment: .firstTextBaseline) {
                Text(title).font(.body.weight(.medium))
                Spacer(minLength: 4)
                Text(Fmt.shortDate(activity.date)).font(.caption).foregroundStyle(.secondary)
            }
            Text(meta).font(.caption).foregroundStyle(.secondary)
            if total > 0 {
                GeometryReader { geometry in
                    HStack(spacing: 0) {
                        ForEach(zones, id: \.zone) { z in
                            Self.color(z.zone).frame(width: geometry.size.width * z.seconds / total)
                        }
                    }
                }
                .frame(height: 6)
                .clipShape(Capsule())
                .help(zoneText(zones))
                .accessibilityElement()
                .accessibilityLabel(zoneText(zones))
            }
        }
        .padding(.vertical, 4)
    }

    private func zoneText(_ zones: [Activity.Zone]) -> String {
        zones.map { tr("strefa \($0.zone)", "zone \($0.zone)") + ": \(Fmt.duration(minutes: $0.seconds / 60))" }.joined(separator: ", ")
    }
}
