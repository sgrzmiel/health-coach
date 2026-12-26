import SwiftUI

private struct FormReportData {
    var report: WeeklyReport
    var days: [PerfDay]
}

struct FormReportScreen: View {
    /// Weeks back from the last 7 days.
    @State private var back = 0

    private var label: String {
        if back == 0 { return tr("Ostatnie 7 dni", "Last 7 days") }
        if back == 1 { return tr("Tydzień wcześniej", "The week before") }
        return plural(back, pl: ("{n} tydzień wstecz", "{n} tygodnie wstecz", "{n} tygodni wstecz"),
                      en: ("{n} week back", "{n} weeks back"))
    }

    var body: some View {
        Screen(tr("Raport tygodnia", "Weekly report")) {
            HStack {
                Button { back += 1 } label: { Image(systemName: "chevron.left") }
                    .accessibilityLabel(tr("Wcześniejszy tydzień", "Earlier week"))
                Spacer()
                Text(label).font(.headline)
                Spacer()
                Button { back -= 1 } label: { Image(systemName: "chevron.right") }
                    .disabled(back == 0)
                    .accessibilityLabel(tr("Późniejszy tydzień", "Later week"))
            }
            .buttonStyle(.bordered)

            let end = back == 0 ? nil : Day.adding(-7 * back, to: Day.today)
            AsyncContent(id: back, load: { api in
                async let report = api.weeklyReport(end: end)
                async let history = try? api.performanceHistory(days: 56)
                return try await FormReportData(report: report, days: history?.days ?? [])
            }) { data, _ in
                content(data.report, days: data.days.filter { $0.date >= data.report.start && $0.date <= data.report.end })
            }
            .id(back) // never show the previous week's numbers under a new heading

            FormInsightsCard()
        }
    }

    @ViewBuilder private func content(_ r: WeeklyReport, days: [PerfDay]) -> some View {
        Text("\(Fmt.shortDate(r.start)) – \(Fmt.shortDate(r.end))")
            .font(.subheadline).foregroundStyle(.secondary)

        if let focus = r.focus, !focus.isEmpty {
            Card(tr("Na czym się skupić", "What to focus on")) {
                Text(focus).font(.title3.weight(.semibold)).textSelection(.enabled)
            }
        }

        let tiles = stats(r).filter { $0.value != Fmt.dash }
        if !tiles.isEmpty {
            LazyVGrid(columns: [GridItem(.adaptive(minimum: 140), spacing: Theme.spacing)], spacing: Theme.spacing) {
                ForEach(tiles, id: \.label) { s in
                    Card { Metric(label: s.label, value: s.value, detail: s.detail) }
                }
            }
        }

        Card(tr("Co się udało", "What went well")) {
            if r.wins.isEmpty {
                EmptyStateView(icon: "checkmark", text: tr("Za mało danych, żeby coś wyróżnić.", "Not enough data to highlight anything."))
            }
            ForEach(r.wins, id: \.self) { win in
                Label {
                    Text(win)
                } icon: {
                    Image(systemName: "checkmark.circle.fill").foregroundStyle(.green)
                }
            }
        }

        if !days.isEmpty {
            Card(tr("Regeneracja w tym tygodniu", "Recovery this week")) {
                FormHistoryChart(kind: .recovery, days: days, height: 130)
            }
        }
    }

    private func stats(_ r: WeeklyReport) -> [(label: String, value: String, detail: String)] {
        func with(_ v: Double?, _ text: (Double) -> String) -> String { v.map(text) ?? Fmt.dash }
        return [
            (tr("Regeneracja", "Recovery"), Fmt.int(r.recovery_avg), tr("średnio na 100", "average out of 100")),
            (tr("Obciążenie", "Strain"), Fmt.dec(r.strain_avg), tr("średnio z 21", "average out of 21")),
            (tr("Sen", "Sleep"), with(r.sleep_avg_h) { formHours($0) },
             r.sleep_pct_avg.map { tr("\(Fmt.int($0))% potrzeby", "\(Fmt.int($0))% of need") } ?? tr("na noc", "per night")),
            (tr("Waga", "Weight"), with(r.weight_change_kg) { "\(Fmt.signed($0)) kg" }, tr("zmiana trendu", "trend change")),
            (tr("Deficyt", "Deficit"), Fmt.int(r.avg_deficit_kcal), tr("kcal dziennie", "kcal per day")),
            (tr("Białko", "Protein"), with(r.avg_protein_g) { "\(Fmt.int($0)) g" }, tr("dziennie", "per day")),
            (tr("Siłownia", "Gym"), r.strength_sessions.map { "\($0)×" } ?? Fmt.dash, tr("treningi", "sessions")),
            (tr("Strefa 2", "Zone 2"), with(r.z2_minutes) { "\(Fmt.int($0)) min" }, tr("w tygodniu", "in the week")),
        ]
    }
}
