import SwiftUI

enum HealthSection: String, CaseIterable, Identifiable {
    case overview, pressure, labs, trends
    var id: String { rawValue }
    var title: String {
        switch self {
        case .overview: return tr("Przegląd", "Overview")
        case .pressure: return tr("Ciśnienie", "Pressure")
        case .labs: return tr("Badania", "Labs")
        case .trends: return tr("Trendy", "Trends")
        }
    }
}

struct HealthView: View {
    @State private var section: HealthSection

    init(initialSection: HealthSection = .overview) {
        _section = State(initialValue: initialSection)
    }

    var body: some View {
        Screen(AppSection.health.title) {
            Picker(tr("Sekcja zdrowia", "Health section"), selection: $section) {
                ForEach(HealthSection.allCases) { Text($0.title).tag($0) }
            }
            .pickerStyle(.segmented)
            .labelsHidden()

            switch section {
            case .overview: HealthOverview(section: $section)
            case .pressure: HealthBloodPressure()
            case .labs: HealthLabs()
            case .trends: HealthTrends()
            }
        }
        .toolbar {
            ToolbarItem(placement: .primaryAction) {
                NavigationLink {
                    HealthDoctorReportScreen()
                } label: {
                    Label(tr("Raport dla lekarza", "Doctor report"), systemImage: "doc.text")
                }
                .help(tr("Raport dla lekarza", "Doctor report"))
            }
        }
    }
}

private struct HealthOverview: View {
    @Binding var section: HealthSection
    @State private var adding = false

    var body: some View {
        AsyncContent(load: { try await $0.performance() }) { perf, _ in
            FormMonitorCard(items: perf.monitor)
        }

        AsyncContent(load: { try await $0.bp(days: 30) }) { data, reload in
            Card(tr("Ciśnienie", "Blood pressure"), action: { Button(tr("Historia", "History")) { section = .pressure } }) {
                HealthBpSummary(data: data)
                Button {
                    adding = true
                } label: {
                    Label(tr("Nowy pomiar", "New reading"), systemImage: "plus").frame(maxWidth: .infinity)
                }
                .buttonStyle(.bordered)
                .controlSize(.large)
            }
            .sheet(isPresented: $adding) {
                HealthBpSheet {
                    adding = false
                    reload()
                }
            }
        }

        AsyncContent(load: { try await $0.labs() }) { labs, _ in
            Card(tr("Badania", "Labs"), action: { Button(tr("Wszystkie", "All")) { section = .labs } }) {
                if labs.reports.isEmpty {
                    EmptyStateView(icon: "list.bullet.rectangle", text: tr("Nie ma jeszcze wyników badań.", "No lab results yet."))
                } else {
                    let flagged = labs.groups.flatMap(\.items).filter(\.healthIsOut)
                    HStack(alignment: .firstTextBaseline, spacing: 6) {
                        Text("\(labs.out_of_range)").font(.largeTitle.weight(.semibold))
                        Text(tr("poza zakresem laboratorium", "outside the lab's range")).foregroundStyle(.secondary)
                    }
                    Text(summary(flagged)).foregroundStyle(.secondary)
                    if !flagged.isEmpty {
                        Text(HealthLabText.advice).font(.caption).foregroundStyle(.secondary)
                    }
                }
            }
        }
    }

    private func summary(_ flagged: [LabItem]) -> String {
        guard !flagged.isEmpty else { return tr("Ostatnie wyniki w zakresach.", "Latest results are within range.") }
        let names = flagged.prefix(3).map(\.name).joined(separator: ", ")
        let more = flagged.count - 3
        return more > 0 ? names + " " + tr("i \(more) inne", "and \(more) more") : names
    }
}
