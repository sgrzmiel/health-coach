import Charts
import SwiftUI

/// Sheet chrome: navigation bar with a close button, sized for macOS.
private struct GoalsSheet<Content: View>: View {
    @Environment(\.dismiss) private var dismiss
    let title: String
    var close: String = tr("Anuluj", "Cancel")
    @ViewBuilder let content: Content

    var body: some View {
        NavigationStack {
            Form { content }
                .formStyle(.grouped)
                .navigationTitle(title)
                #if os(iOS)
                .navigationBarTitleDisplayMode(.inline)
                #endif
                .toolbar {
                    ToolbarItem(placement: .cancellationAction) { Button(close) { dismiss() } }
                }
        }
        #if os(macOS)
        .frame(minWidth: 460, minHeight: 520)
        #endif
    }
}

struct GoalsDetailSheet: View {
    @EnvironmentObject private var session: AppSession
    @Environment(\.dismiss) private var dismiss
    @StateObject private var action = ActionRunner()
    let goal: Target
    @State private var manual = ""
    @State private var editing = false
    @State private var confirmDelete = false

    var body: some View {
        GoalsSheet(title: tr("Cel", "Goal"), close: tr("Zamknij", "Close")) {
            Section {
                Text(goal.title).font(.title3.weight(.bold))
                HStack(spacing: 16) {
                    GoalsRing(progress: goal.progress, color: goal.goalsTint, size: 92, line: 10)
                    VStack(alignment: .leading, spacing: 6) {
                        GoalsValues(goal: goal)
                        GoalsPaceLabel(pace: goal.pace)
                        if goal.status != .active { Badge(text: goal.status.goalsName) }
                    }
                }
                LabeledContent(tr("Start \(Fmt.shortDate(goal.start_date))", "Start \(Fmt.shortDate(goal.start_date))"),
                               value: GoalsFmt.value(goal.start_value, goal.unit))
                LabeledContent(tr("Potrzebne tempo", "Required pace"),
                               value: goal.required_per_week.map { GoalsFmt.value($0, goal.unit) + " " + tr("/tydz.", "/week") } ?? Fmt.dash)
                LabeledContent(tr("Termin", "Deadline"),
                               value: goal.deadline.map { Fmt.shortDate($0) } ?? tr("bez", "none"))
            }
            Section(tr("Historia", "History")) {
                GoalsHistoryChart(goal: goal)
                if let note = goal.data_note, !note.isEmpty { Text(note).font(.footnote).foregroundStyle(.secondary) }
                if !goal.note.isEmpty { Text(goal.note).foregroundStyle(.secondary) }
            }
            if goal.metric == "manual" {
                Section(tr("Nowa wartość", "New value")) {
                    HStack {
                        TextField(tr("Nowa wartość", "New value"), text: $manual, prompt: Text(GoalsFmt.unit(goal.unit)))
                            .labelsHidden()
                            .decimalInput()
                        Button(tr("Zapisz", "Save")) {
                            guard let value = Fmt.parse(manual) else { return }
                            edit(TargetInput(current_value: value)) { manual = "" }
                        }
                        .disabled(Fmt.parse(manual) == nil || action.busy)
                    }
                }
            }
            Section {
                Button { editing = true } label: { Label(tr("Edytuj", "Edit"), systemImage: "pencil") }
                if goal.status == .active {
                    statusButton(.paused, tr("Wstrzymaj", "Pause"), "pause")
                } else {
                    statusButton(.active, tr("Wznów", "Resume"), "play")
                }
                if goal.status != .done {
                    statusButton(.done, tr("Zrobione", "Done"), "checkmark")
                } else {
                    statusButton(.archived, tr("Archiwizuj", "Archive"), "archivebox")
                }
                if goal.status != .archived && goal.status != .done {
                    statusButton(.archived, tr("Przenieś do archiwum", "Move to archive"), "archivebox")
                }
            }
            .disabled(action.busy)
            if !goal.primary {
                Section {
                    Button(tr("Usuń cel", "Delete goal"), role: .destructive) { confirmDelete = true }
                        .disabled(action.busy)
                }
            }
        }
        .sheet(isPresented: $editing) { GoalsForm(goal: goal) }
        .confirmationDialog(tr("Usunąć ten cel?", "Delete this goal?"), isPresented: $confirmDelete, titleVisibility: .visible) {
            Button(tr("Usuń cel", "Delete goal"), role: .destructive) {
                action.run { try await session.api.deleteTarget(id: goal.id) } then: {
                    dismiss()
                    session.reloadData()
                }
            }
        }
        .actionAlert(action)
    }

    private func edit(_ input: TargetInput, then: @escaping () -> Void) {
        action.run { try await session.api.editTarget(id: goal.id, input) } then: {
            then()
            session.reloadData()
        }
    }

    private func statusButton(_ status: TargetStatus, _ title: String, _ icon: String) -> some View {
        Button { edit(TargetInput(status: status)) { dismiss() } } label: { Label(title, systemImage: icon) }
    }
}

private struct GoalsHistoryChart: View {
    let goal: Target

    private struct Point: Identifiable {
        let date: Date
        let value: Double
        var id: Date { date }
    }

    var body: some View {
        let points = goal.history.compactMap { item -> Point? in
            guard let v = item.value, let d = Day.date(item.date) else { return nil }
            return Point(date: d, value: v)
        }
        if points.isEmpty {
            EmptyStateView(icon: "chart.xyaxis.line",
                           text: tr("Historia pojawi się po pierwszych pomiarach.", "History appears after the first measurements."))
        } else {
            let values = points.map(\.value) + [goal.target_value]
            let low = values.min() ?? 0, high = values.max() ?? 1
            let pad = max((high - low) * 0.08, 0.5)
            Chart {
                ForEach(points) { p in
                    AreaMark(x: .value("date", p.date), yStart: .value("low", low - pad), yEnd: .value("value", p.value))
                        .foregroundStyle(goal.goalsTint.opacity(0.12))
                    LineMark(x: .value("date", p.date), y: .value("value", p.value))
                        .foregroundStyle(goal.goalsTint)
                    if points.count < 15 {
                        PointMark(x: .value("date", p.date), y: .value("value", p.value))
                            .foregroundStyle(goal.goalsTint)
                    }
                }
                RuleMark(y: .value("target", goal.target_value))
                    .lineStyle(StrokeStyle(lineWidth: 1, dash: [5, 4]))
                    .foregroundStyle(.secondary)
                    .annotation(position: .top, alignment: .leading) {
                        let target = GoalsFmt.value(goal.target_value, goal.unit)
                        Text(tr("cel \(target)", "goal \(target)")).font(.caption2).foregroundStyle(.secondary)
                    }
            }
            .chartYScale(domain: (low - pad)...(high + pad))
            .frame(height: 170)
            .accessibilityLabel(tr("Historia: \(goal.title)", "History: \(goal.title)"))
        }
    }
}

/// Goal weight shortcut shown while there is no primary goal.
struct GoalsWeightSheet: View {
    @EnvironmentObject private var session: AppSession
    @Environment(\.dismiss) private var dismiss
    @StateObject private var action = ActionRunner()
    @State private var kg = ""
    @State private var hasDate = false
    @State private var date = Date()
    @State private var invalid = false

    var body: some View {
        GoalsSheet(title: tr("Waga docelowa", "Goal weight")) {
            labeled(tr("Waga docelowa (kg)", "Goal weight (kg)"), $kg, prompt: "kg", decimal: true)
            Toggle(tr("Termin (opcjonalnie)", "Deadline (optional)"), isOn: $hasDate)
            if hasDate {
                DatePicker(tr("Termin", "Deadline"), selection: $date, in: Calendar.current.startOfDay(for: Date())..., displayedComponents: .date)
            }
            if invalid {
                Text(tr("Podaj wagę od 40 do 200 kg.", "Enter a weight between 40 and 200 kg.")).foregroundStyle(.orange)
            }
            Button(tr("Zapisz", "Save")) {
                guard let value = Fmt.parse(kg), (40...200).contains(value) else {
                    invalid = true
                    return
                }
                invalid = false
                let patch = GoalsPatch(goal_weight_kg: value, goal_date: hasDate ? Day.string(date) : "")
                action.run { try await session.api.saveGoals(patch) } then: {
                    session.reloadData()
                    dismiss()
                }
            }
            .disabled(action.busy)
        }
        .actionAlert(action)
    }
}

/// New goal (metric first, then details) or edit.
struct GoalsForm: View {
    @EnvironmentObject private var session: AppSession
    @Environment(\.dismiss) private var dismiss
    @StateObject private var action = ActionRunner()
    private let goal: Target?

    @State private var metrics: [TargetMetric]?
    @State private var loadError: String?
    @State private var metric: String
    @State private var query = ""
    @State private var title: String
    @State private var target: String
    @State private var start: String
    @State private var unit: String
    @State private var hasDeadline: Bool
    @State private var deadline: Date
    @State private var note: String
    @State private var invalid = false

    init(goal: Target?) {
        self.goal = goal
        _metric = State(initialValue: goal?.metric ?? "")
        _title = State(initialValue: goal?.title ?? "")
        _target = State(initialValue: Fmt.input(goal?.target_value))
        _start = State(initialValue: Fmt.input(goal?.start_value))
        _unit = State(initialValue: goal?.unit ?? "")
        let date = goal?.deadline.flatMap { Day.date($0) }
        _hasDeadline = State(initialValue: date != nil)
        _deadline = State(initialValue: date ?? Calendar.current.date(byAdding: .month, value: 3, to: Date()) ?? Date())
        _note = State(initialValue: goal?.note ?? "")
    }

    private var info: TargetMetric? { metrics?.first { $0.key == metric } }
    private var manual: Bool { metric == "manual" }
    private var choosing: Bool { goal == nil && metric.isEmpty }

    var body: some View {
        GoalsSheet(title: choosing ? tr("Co chcesz poprawić?", "What do you want to improve?")
                   : goal == nil ? tr("Nowy cel", "New goal") : tr("Edytuj cel", "Edit goal")) {
            if choosing { chooser } else { details }
        }
        .actionAlert(action)
        .task { await load() }
    }

    private func load() async {
        loadError = nil
        do {
            metrics = try await session.api.targetMetrics()
        } catch {
            loadError = error.localizedDescription
        }
    }

    @ViewBuilder private var chooser: some View {
        if let metrics {
            let list = metrics.filter { query.isEmpty || $0.label.localizedCaseInsensitiveContains(query) }
            TextField(tr("Szukaj wskaźnika", "Search metric"), text: $query,
                      prompt: Text(tr("Szukaj, np. przysiad, kroki", "Search, e.g. squat, steps")))
                .labelsHidden()
                .autocorrectionDisabled()
            Section {
                ForEach(list) { m in
                    Button { metric = m.key } label: {
                        HStack {
                            VStack(alignment: .leading, spacing: 2) {
                                Text(m.label)
                                Text(m.current.map { current in
                                    let shown = GoalsFmt.value(current, m.unit)
                                    return tr("teraz \(shown)", "now \(shown)") + " " + GoalsFmt.unit(m.unit)
                                } ?? tr("brak aktualnej wartości", "no current value"))
                                    .font(.caption).foregroundStyle(.secondary)
                            }
                            Spacer()
                            Image(systemName: "chevron.right").font(.caption).foregroundStyle(.tertiary)
                        }
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                }
                if list.isEmpty { Text(tr("Nic nie pasuje.", "Nothing matches.")).foregroundStyle(.secondary) }
            }
        } else if let loadError {
            EmptyStateView(icon: "wifi.exclamationmark", text: loadError,
                           actionTitle: tr("Spróbuj ponownie", "Try again"), action: { Task { await load() } })
        } else {
            LoadingView()
        }
    }

    @ViewBuilder private var details: some View {
        let shownUnit = manual ? unit : GoalsFmt.unit(info?.unit ?? goal?.unit ?? "")
        Section {
            if goal == nil {
                Button { metric = "" } label: { Label(info?.label ?? Fmt.dash, systemImage: "chevron.left") }
            }
            if let info, !manual {
                let now = GoalsFmt.value(info.current, info.unit) + " " + GoalsFmt.unit(info.unit)
                Text(tr("Teraz: \(now)", "Now: \(now)") + ". "
                     + (info.direction == "up" ? tr("Lepiej znaczy więcej.", "Higher is better.") : tr("Lepiej znaczy mniej.", "Lower is better.")))
                    .foregroundStyle(.secondary)
            }
            labeled(tr("Wartość docelowa", "Target value") + (shownUnit.isEmpty ? "" : " (\(shownUnit))"), $target,
                    prompt: Fmt.dash, decimal: true)
            labeled(tr("Nazwa", "Name"), $title, prompt: info?.label ?? tr("opcjonalnie", "optional"))
            if manual || goal != nil {
                labeled(tr("Wartość startowa", "Start value"), $start, prompt: tr("automatycznie", "automatic"), decimal: true)
            }
            if manual {
                labeled(tr("Jednostka", "Unit"), $unit, prompt: tr("np. cm", "e.g. cm"))
            }
        }
        Section {
            Toggle(tr("Termin (opcjonalnie)", "Deadline (optional)"), isOn: $hasDeadline)
            if hasDeadline {
                DatePicker(tr("Termin", "Deadline"), selection: $deadline, displayedComponents: .date)
            }
            TextField(tr("Notatka", "Note"), text: $note, axis: .vertical).lineLimit(2...5)
        }
        Section {
            if invalid { Text(tr("Podaj wartość docelową.", "Enter a target value.")).foregroundStyle(.orange) }
            Button(goal == nil ? tr("Dodaj cel", "Add goal") : tr("Zapisz", "Save"), action: save)
                .disabled(action.busy || target.trimmingCharacters(in: .whitespaces).isEmpty)
        }
    }

    private func save() {
        guard let value = Fmt.parse(target), value >= 0 else {
            invalid = true
            return
        }
        invalid = false
        var input = TargetInput(target_value: value, note: note.trimmingCharacters(in: .whitespacesAndNewlines))
        if hasDeadline { input.deadline = Day.string(deadline) } else { input.clearDeadline = true }
        let name = title.trimmingCharacters(in: .whitespacesAndNewlines)
        if !name.isEmpty { input.title = name }
        let startValue = Fmt.parse(start)
        if let startValue, startValue != goal?.start_value { input.start_value = startValue }
        if manual { input.unit = unit.trimmingCharacters(in: .whitespacesAndNewlines) }
        if goal == nil {
            input.metric = metric
            if manual, let startValue { input.current_value = startValue }
        }
        action.run {
            if let goal { try await session.api.editTarget(id: goal.id, input) }
            else { try await session.api.addTarget(input) }
        } then: {
            session.reloadData()
            dismiss()
        }
    }
}

/// A form row whose label stays visible after the field is filled in.
@MainActor private func labeled(_ label: String, _ text: Binding<String>, prompt: String, decimal: Bool = false) -> some View {
    // Not LabeledContent: on iPhone it cuts the label ("Wartość docelowa (kg)") to make room for the field.
    HStack {
        Text(label).layoutPriority(1)
        let field = TextField(label, text: text, prompt: Text(prompt))
            .labelsHidden()
            .multilineTextAlignment(.trailing)
        if decimal { field.decimalInput() } else { field }
    }
}
