import SwiftUI

private func trainingMonday(shift: Int) -> String {
    let weekday = Calendar(identifier: .gregorian).component(.weekday, from: Date()) // 1 = Sunday
    return Day.adding(shift * 7 - (weekday + 5) % 7, to: Day.today)
}

private struct TrainingWeekKey: Hashable {
    let start: String
    let version: Int
    let attempt: Int
}

struct TrainingWeekSection: View {
    @EnvironmentObject private var session: AppSession
    let onStart: (NextWorkout?) -> Void

    @State private var shift = 0
    @State private var plan: Plan?
    @State private var error: String?
    @State private var attempt = 0
    @State private var openDay: PlanDay?
    @State private var showSettings = false
    /// Workout to start once the day sheet has closed.
    @State private var pending: PendingStart?

    private struct PendingStart { let workout: NextWorkout? }

    private var start: String { trainingMonday(shift: shift) }
    /// The loaded plan if it is for the shown week.
    private var current: Plan? { plan?.week_start == start ? plan : nil }

    var body: some View {
        let strengthDay = shift == 0 ? current?.days.first { $0.date == Day.today && $0.kind == .strength } : nil
        let workoutFirst = strengthDay != nil && strengthDay?.status != .done
        let showToday = shift == 0 && (plan != nil || error != nil)

        VStack(spacing: Theme.spacing) {
            if showToday && workoutFirst {
                TrainingTodayCard(dayId: strengthDay?.day_id, onStart: onStart)
            }
            weekCard
            if showToday && !workoutFirst {
                TrainingTodayCard(dayId: strengthDay?.day_id, onStart: onStart)
            }
            if let current, !current.rationale.isEmpty {
                Card {
                    DisclosureGroup(tr("Dlaczego taki plan", "Why this plan")) {
                        VStack(alignment: .leading, spacing: 8) {
                            ForEach(current.rationale, id: \.self) { line in
                                Text(line).foregroundStyle(.secondary).frame(maxWidth: .infinity, alignment: .leading)
                            }
                        }
                        .padding(.top, 8)
                    }
                }
            }
            Button { showSettings = true } label: {
                Label(tr("Ustawienia planu", "Plan settings"), systemImage: "slider.horizontal.3").frame(maxWidth: .infinity)
            }
            .buttonStyle(.bordered)
            .controlSize(.large)
        }
        .task(id: TrainingWeekKey(start: start, version: session.dataVersion, attempt: attempt)) { await load() }
        .sheet(item: $openDay, onDismiss: {
            if let p = pending {
                pending = nil
                onStart(p.workout)
            }
        }) { day in
            TrainingDaySheet(day: day) { pending = PendingStart(workout: $0) }
        }
        .sheet(isPresented: $showSettings) { TrainingPlanSettingsSheet() }
    }

    private func load() async {
        let wanted = start
        do {
            let loaded = try await session.api.plan(start: wanted)
            guard !Task.isCancelled else { return }
            plan = loaded
            error = nil
        } catch is CancellationError {
        } catch {
            if !Task.isCancelled { self.error = error.localizedDescription }
        }
    }

    private var weekCard: some View {
        Card {
            HStack {
                arrow("chevron.left", tr("Poprzedni tydzień", "Previous week")) { shift -= 1 }
                Spacer()
                VStack(spacing: 2) {
                    Text(weekName).font(.headline)
                    Text("\(Fmt.shortDate(start)) – \(Fmt.shortDate(Day.adding(6, to: start)))")
                        .font(.caption).foregroundStyle(.secondary)
                }
                Spacer()
                arrow("chevron.right", tr("Następny tydzień", "Next week")) { shift += 1 }
            }
            if let shown = current {
                summary(shown.summary)
                VStack(spacing: 0) {
                    ForEach(shown.days) { day in
                        Button { openDay = day } label: { TrainingDayRow(day: day) }
                            .buttonStyle(.plain)
                        if day.id != shown.days.last?.id { Divider() }
                    }
                }
            } else if let error {
                EmptyStateView(icon: "wifi.exclamationmark", text: error,
                               actionTitle: tr("Spróbuj ponownie", "Try again")) { attempt += 1 }
            } else {
                LoadingView()
            }
        }
    }

    private var weekName: String {
        switch shift {
        case 0: return tr("Ten tydzień", "This week")
        case 1: return tr("Następny tydzień", "Next week")
        case -1: return tr("Poprzedni tydzień", "Last week")
        default: return tr("Tydzień", "Week")
        }
    }

    private func arrow(_ icon: String, _ label: String, _ action: @escaping () -> Void) -> some View {
        Button(action: action) { Image(systemName: icon).frame(minWidth: 28, minHeight: 28) }
            .buttonStyle(.bordered)
            .accessibilityLabel(label)
    }

    private func summary(_ s: Plan.Summary) -> some View {
        HStack(spacing: 16) {
            Gauge(value: s.planned > 0 ? min(1, Double(s.done) / Double(s.planned)) : 0) {
                Text(tr("Zrobione treningi", "Sessions done"))
            } currentValueLabel: {
                Text("\(s.done)/\(s.planned)")
            }
            .gaugeStyle(.accessoryCircularCapacity)
            .tint(.purple)
            MetricGrid {
                Metric(label: tr("Siła", "Strength"), value: "\(s.strength)×")
                Metric(label: tr("Kondycja", "Cardio"), value: "\(s.cardio)×")
                Metric(label: tr("Strefa 2", "Zone 2"), value: "\(s.z2_min)", unit: "min")
            }
        }
    }
}

private struct TrainingDayRow: View {
    let day: PlanDay

    var body: some View {
        HStack(spacing: 12) {
            VStack(spacing: 0) {
                Text(Fmt.weekday(day.date)).font(.caption2).foregroundStyle(.secondary)
                Text(String(Int(day.date.suffix(2)) ?? 0)).font(.headline).monospacedDigit()
            }
            .frame(width: 38)
            Image(systemName: day.kind.trainingIcon)
                .foregroundStyle(day.kind.trainingColor)
                .frame(width: 34, height: 34)
                .background(day.kind.trainingColor.opacity(0.14), in: Circle())
            VStack(alignment: .leading, spacing: 2) {
                Text(day.title)
                    .font(.body.weight(day.date == Day.today ? .semibold : .regular))
                    .foregroundStyle(day.kind == .rest ? .secondary : .primary)
                HStack(spacing: 6) {
                    if let status {
                        Label(status, systemImage: day.status == .done ? "checkmark" : day.status == .missed ? "arrow.uturn.forward" : "pencil")
                            .font(.caption.weight(.semibold))
                            .foregroundStyle(day.status == .done ? Color.green : day.status == .missed ? Color.orange : Color.secondary)
                    }
                    Text(meta).font(.caption).foregroundStyle(.secondary).lineLimit(1)
                }
            }
            Spacer(minLength: 4)
            if day.status == .today {
                Badge(text: day.status.trainingLabel, color: .accentColor)
            } else {
                Image(systemName: "chevron.right").font(.caption).foregroundStyle(.tertiary)
            }
        }
        .padding(.vertical, 8)
        .contentShape(Rectangle())
        .accessibilityElement(children: .combine)
    }

    private var status: String? {
        if day.status == .done || day.status == .missed { return day.status.trainingLabel }
        return day.overridden && day.status == .planned ? tr("Zmienione", "Changed") : nil
    }

    private var meta: String {
        var parts: [String] = []
        if let m = day.duration_min, m > 0 { parts.append("\(m) min") }
        if let z = day.zone, day.kind == .cardio { parts.append("Z\(z)") }
        let text = day.actual ?? day.detail
        if !text.isEmpty { parts.append(text) }
        return parts.joined(separator: " · ")
    }
}

// MARK: One day

private struct TrainingDaySheet: View {
    @EnvironmentObject private var session: AppSession
    @Environment(\.dismiss) private var dismiss
    @ObservedObject private var store = TrainingDraftStore.shared
    @StateObject private var action = ActionRunner()

    let day: PlanDay
    let onStart: (NextWorkout?) -> Void

    @State private var editing = false
    @State private var kind: PlanKind
    @State private var title: String
    @State private var detail: String
    @State private var duration: String
    @State private var zone: Int
    @State private var dayId: String
    @State private var programDays: [ProgramDay] = []

    init(day: PlanDay, onStart: @escaping (NextWorkout?) -> Void) {
        self.day = day
        self.onStart = onStart
        _kind = State(initialValue: day.kind)
        _title = State(initialValue: day.title)
        _detail = State(initialValue: day.detail)
        _duration = State(initialValue: day.duration_min.map(String.init) ?? "")
        _zone = State(initialValue: day.zone ?? 0)
        _dayId = State(initialValue: day.day_id ?? "")
    }

    var body: some View {
        TrainingSheet(title: Fmt.longDate(day.date).capitalizedFirst) {
            Form {
                Section {
                    HStack(spacing: 12) {
                        Image(systemName: day.kind.trainingIcon).font(.title).foregroundStyle(day.kind.trainingColor)
                        VStack(alignment: .leading, spacing: 2) {
                            Text(day.status.trainingLabel + (day.overridden ? tr(" · zmienione ręcznie", " · changed by hand") : ""))
                                .font(.caption).foregroundStyle(.secondary)
                            Text(day.title).font(.title3.weight(.semibold))
                            Text(facts).font(.subheadline).foregroundStyle(.secondary)
                        }
                    }
                    if !day.detail.isEmpty { Text(day.detail) }
                    if let actual = day.actual {
                        Text(tr("Wykonane: \(actual)", "Done: \(actual)")).foregroundStyle(.secondary)
                    }
                    if day.kind == .strength && day.status != .done {
                        Button(action: begin) {
                            Label(store.draft == nil ? tr("Zacznij ten trening", "Start this workout") : tr("Wróć do treningu w toku", "Resume workout in progress"),
                                  systemImage: "play.fill").frame(maxWidth: .infinity)
                        }
                        .buttonStyle(.borderedProminent)
                        .disabled(action.busy)
                    }
                }
                if editing {
                    editor
                } else {
                    Section {
                        Button { editing = true } label: {
                            Label(tr("Zmień plan na ten dzień", "Change the plan for this day"), systemImage: "pencil")
                        }
                    }
                }
                if day.overridden {
                    Section {
                        Button(tr("Przywróć plan automatyczny", "Restore the automatic plan")) {
                            write { try await $0.resetDay(date: day.date) }
                        }
                        .disabled(action.busy)
                    }
                }
            }
            .trainingForm()
        }
        .actionAlert(action)
        .task {
            programDays = (try? await session.api.program())?.days ?? []
        }
    }

    private var facts: String {
        var parts: [String] = []
        if let m = day.duration_min, m > 0 { parts.append("\(m) min") }
        if let z = day.zone, z > 0 { parts.append(tr("strefa \(z)", "zone \(z)")) }
        return parts.joined(separator: " · ")
    }

    @ViewBuilder private var editor: some View {
        Section(tr("Zmiana", "Change")) {
            Picker(tr("Rodzaj", "Type"), selection: Binding(get: { kind }, set: setKind)) {
                ForEach(PlanKind.trainingChoices, id: \.self) { Text($0.trainingLabel).tag($0) }
            }
            .pickerStyle(.segmented)
            if kind == .strength && !programDays.isEmpty {
                Picker(tr("Dzień programu", "Program day"), selection: $dayId) {
                    Text(tr("domyślny", "default")).tag("")
                    ForEach(programDays) { Text($0.name).tag($0.id) }
                }
            }
            TextField(tr("Tytuł", "Title"), text: $title)
            TextField(tr("Opis", "Description"), text: $detail, axis: .vertical).lineLimit(2...5)
            LabeledContent(tr("Czas (min)", "Duration (min)")) {
                TextField(tr("Czas (min)", "Duration (min)"), text: $duration, prompt: Text(Fmt.dash))
                    .labelsHidden()
                    .multilineTextAlignment(.trailing)
                    .decimalInput()
            }
            if kind != .rest && kind != .strength {
                Stepper(value: $zone, in: 0...5) {
                    Text(tr("Strefa tętna", "Heart rate zone") + ": " + (zone > 0 ? "Z\(zone)" : tr("brak", "none")))
                }
            }
            Button(tr("Zapisz zmianę", "Save change"), action: save)
                .disabled(action.busy || title.trimmingCharacters(in: .whitespaces).isEmpty)
        }
    }

    /// A title that only repeats the old kind follows the new one.
    private func setKind(_ new: PlanKind) {
        let auto = title == day.title || PlanKind.trainingChoices.contains { $0.trainingLabel == title }
            || title.trimmingCharacters(in: .whitespaces).isEmpty
        if auto { title = new == day.kind ? day.title : new.trainingLabel }
        kind = new
    }

    private func save() {
        let body = PlanOverride(
            date: day.date, kind: kind,
            title: title.trimmingCharacters(in: .whitespaces),
            detail: detail.trimmingCharacters(in: .whitespacesAndNewlines),
            duration_min: Fmt.parse(duration).map { Int($0.rounded()) },
            zone: zone > 0 ? zone : nil,
            day_id: kind == .strength && !dayId.isEmpty ? dayId : nil)
        write { try await $0.overrideDay(body) }
    }

    private func write(_ work: @escaping (APIClient) async throws -> Void) {
        let api = session.api
        action.run { try await work(api) } then: {
            session.reloadData()
            dismiss()
        }
    }

    private func begin() {
        if store.draft != nil {
            onStart(nil)
            dismiss()
            return
        }
        let api = session.api
        var loaded: NextWorkout?
        action.run { loaded = try await api.nextWorkout(dayId: day.day_id) } then: {
            onStart(loaded)
            dismiss()
        }
    }
}

private extension String {
    var capitalizedFirst: String { prefix(1).uppercased() + dropFirst() }
}

// MARK: Plan settings

private struct TrainingPlanSettingsSheet: View {
    @EnvironmentObject private var session: AppSession
    @Environment(\.dismiss) private var dismiss
    @StateObject private var action = ActionRunner()
    @State private var form: PlanSettings?
    @State private var error: String?
    @State private var attempt = 0

    var body: some View {
        TrainingSheet(title: tr("Ustawienia planu", "Plan settings")) {
            if let binding = Binding($form) {
                editor(binding)
            } else if let error {
                ErrorStateView(message: error) { attempt += 1 }.padding()
            } else {
                LoadingView()
            }
        }
        .actionAlert(action)
        .task(id: attempt) {
            do {
                form = try await session.api.planSettings()
                error = nil
            } catch {
                self.error = error.localizedDescription
            }
        }
    }

    private func editor(_ f: Binding<PlanSettings>) -> some View {
        Form {
            Section {
                Stepper(value: f.strength_per_week, in: 0...4) {
                    Text(tr("Siła w tygodniu", "Strength per week") + ": \(f.wrappedValue.strength_per_week)×")
                }
                Stepper(value: f.cardio_per_week, in: 0...5) {
                    Text(tr("Kondycja w tygodniu", "Cardio per week") + ": \(f.wrappedValue.cardio_per_week)×")
                }
                Picker(tr("Dzień długiej jazdy", "Long ride day"), selection: f.long_weekday) {
                    ForEach(0..<7, id: \.self) { Text(TrainingLabels.weekday($0)).tag($0) }
                }
            }
            Section(tr("Preferowane dni siłowni", "Preferred gym days")) {
                TrainingFlow {
                    ForEach(0..<7, id: \.self) { day in
                        TrainingChip(title: TrainingLabels.weekday(day, short: true), selected: f.wrappedValue.strength_weekdays.contains(day)) {
                            toggle(&f.wrappedValue.strength_weekdays, day)
                            f.wrappedValue.strength_weekdays.sort()
                        }
                    }
                }
            }
            Section(tr("Rodzaje kondycji", "Cardio types")) {
                TrainingFlow {
                    ForEach(TrainingLabels.cardioKeys, id: \.self) { key in
                        TrainingChip(title: TrainingLabels.cardio(key), selected: f.wrappedValue.cardio_types.contains(key)) {
                            toggle(&f.wrappedValue.cardio_types, key)
                        }
                    }
                }
            }
            Section {
                Button(tr("Zapisz", "Save")) {
                    let api = session.api
                    let value = f.wrappedValue
                    action.run { try await api.savePlanSettings(value) } then: {
                        session.reloadData()
                        dismiss()
                    }
                }
                .disabled(action.busy)
            }
        }
        .trainingForm()
    }

    private func toggle<T: Equatable>(_ list: inout [T], _ value: T) {
        if let i = list.firstIndex(of: value) { list.remove(at: i) } else { list.append(value) }
    }
}
