import SwiftUI

struct GoalsView: View {
    @State private var status: TargetStatus = .active
    @State private var selected: GoalsSelection?
    @State private var creating = false
    @State private var settingWeight = false

    var body: some View {
        Screen(AppSection.goals.title) {
            Picker(tr("Status", "Status"), selection: $status) {
                ForEach([TargetStatus.active, .paused, .done, .archived], id: \.self) { Text($0.goalsName).tag($0) }
            }
            .pickerStyle(.segmented)
            .labelsHidden()

            AsyncContent(load: { try await $0.targets() }) { items, _ in
                let shown = items.filter { $0.status == status }.sorted { $0.primary && !$1.primary }
                let hasPrimary = items.contains { $0.primary }
                VStack(spacing: Theme.spacing) {
                    if status == .active && !hasPrimary {
                        Card(tr("Waga docelowa", "Goal weight")) {
                            EmptyStateView(icon: "chart.line.downtrend.xyaxis",
                                           text: tr("Nie masz jeszcze celu wagowego.", "You have no weight goal yet."),
                                           actionTitle: tr("Ustaw", "Set"), action: { settingWeight = true })
                        }
                    }
                    ForEach(shown) { goal in
                        Button { selected = GoalsSelection(id: goal.id) } label: { GoalsCard(goal: goal) }
                            .buttonStyle(.plain)
                    }
                    if shown.isEmpty && (status != .active || hasPrimary) {
                        Card {
                            EmptyStateView(icon: AppSection.goals.icon,
                                           text: status == .active ? tr("Brak aktywnych celów.", "No active goals.")
                                           : tr("Nic w sekcji „\(status.goalsName)”.", "Nothing under “\(status.goalsName)”."))
                        }
                    }
                }
                .sheet(item: $selected) { selection in
                    if let goal = items.first(where: { $0.id == selection.id }) {
                        GoalsDetailSheet(goal: goal)
                    }
                }
            }
        }
        .toolbar {
            Button { creating = true } label: { Label(tr("Nowy cel", "New goal"), systemImage: "plus") }
        }
        .sheet(isPresented: $creating) { GoalsForm(goal: nil) }
        .sheet(isPresented: $settingWeight) { GoalsWeightSheet() }
    }
}

private struct GoalsSelection: Identifiable { let id: Int }

private struct GoalsCard: View {
    let goal: Target

    var body: some View {
        Card {
            HStack(spacing: 16) {
                GoalsRing(progress: goal.progress, color: goal.kind.goalsColor,
                          size: goal.primary ? 100 : 72, line: goal.primary ? 11 : 8)
                VStack(alignment: .leading, spacing: 4) {
                    if goal.primary {
                        Text(tr("Cel główny", "Main goal")).font(.caption.weight(.semibold)).foregroundStyle(goal.kind.goalsColor)
                    }
                    Text(goal.title).font(.headline)
                    GoalsValues(goal: goal)
                    HStack(spacing: 8) {
                        GoalsPaceLabel(pace: goal.pace)
                        if let deadline = goal.deadline {
                            Text(tr("do \(Fmt.shortDate(deadline))", "by \(Fmt.shortDate(deadline))"))
                                .font(.caption).foregroundStyle(.secondary)
                        }
                    }
                }
                Spacer(minLength: 0)
            }
        }
        .contentShape(Rectangle())
    }
}

struct GoalsValues: View {
    let goal: Target
    var body: some View {
        let target = GoalsFmt.value(goal.target_value, goal.unit)
        (Text(GoalsFmt.value(goal.current_value, goal.unit)).font(.title2.weight(.semibold))
         + Text(" " + tr("z \(target)", "of \(target)") + " " + GoalsFmt.unit(goal.unit)).font(.subheadline).foregroundColor(.secondary))
            .monospacedDigit()
    }
}

struct GoalsRing: View {
    let progress: Double?
    let color: Color
    let size: CGFloat
    let line: CGFloat

    var body: some View {
        ZStack {
            if let progress {
                Circle().stroke(color.opacity(0.18), lineWidth: line)
                Circle().trim(from: 0, to: min(1, max(0, progress)))
                    .stroke(color, style: StrokeStyle(lineWidth: line, lineCap: .round))
                    .rotationEffect(.degrees(-90))
            } else {
                Circle().stroke(color.opacity(0.5), style: StrokeStyle(lineWidth: 2, dash: [2, 5]))
            }
            Text(GoalsFmt.percent(progress)).font(.system(size: size * 0.2, weight: .semibold)).monospacedDigit()
        }
        .padding(line / 2)
        .frame(width: size, height: size)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(tr("Postęp", "Progress"))
        .accessibilityValue(progress == nil ? tr("brak danych", "no data") : GoalsFmt.percent(progress))
    }
}

struct GoalsPaceLabel: View {
    let pace: Pace

    var body: some View {
        switch pace {
        case .ahead: label("arrow.up.right", tr("Przed planem", "Ahead of plan"), .green)
        case .on: label("checkmark", tr("Zgodnie z planem", "On track"), .green)
        case .behind: label("exclamationmark", tr("Poniżej tempa", "Behind pace"), .orange)
        case .unknown: label("questionmark", tr("Tempo nieznane", "Pace unknown"), .secondary)
        }
    }

    private func label(_ icon: String, _ text: String, _ color: Color) -> some View {
        Label(text, systemImage: icon).font(.caption.weight(.semibold)).foregroundStyle(color)
    }
}

enum GoalsFmt {
    static func value(_ v: Double?, _ unit: String) -> String {
        guard let v else { return Fmt.dash }
        let shown = unit == "kroki" || unit == "steps" ? v.rounded() : (v * 10).rounded() / 10
        return Fmt.num(shown) + (unit == "%" ? "%" : "")
    }
    static func unit(_ unit: String) -> String {
        if unit == "%" { return "" }
        return unit == "kroki" || unit == "steps" ? tr("kroków", "steps") : unit
    }
    static func percent(_ p: Double?) -> String {
        guard let p else { return Fmt.dash }
        return "\(Int((max(0, min(1, p)) * 100).rounded()))%"
    }
}

extension TargetStatus {
    var goalsName: String {
        switch self {
        case .active: return tr("Aktywne", "Active")
        case .paused: return tr("Wstrzymane", "Paused")
        case .done: return tr("Zrobione", "Done")
        case .archived: return tr("Archiwum", "Archive")
        case .unknown: return Fmt.dash
        }
    }
}

private extension TargetKind {
    var goalsColor: Color {
        switch self {
        case .weight: return .accentColor
        case .strength: return .indigo
        case .cardio: return .teal
        case .habit: return .orange
        case .custom, .unknown: return .purple
        }
    }
}

extension Target {
    var goalsTint: Color { kind.goalsColor }
}
