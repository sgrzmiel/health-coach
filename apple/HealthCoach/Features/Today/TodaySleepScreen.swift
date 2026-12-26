import Charts
import SwiftUI

// Order matters: bottom to top in the stacked bars.
private struct TodayStage: Identifiable {
    let id: String
    let name: String
    let color: Color
    let seconds: KeyPath<Night, Double?>

    static var all: [TodayStage] {
        [TodayStage(id: "deep", name: tr("Głęboki", "Deep"), color: .indigo, seconds: \.deep_s),
         TodayStage(id: "light", name: tr("Lekki", "Light"), color: .blue.opacity(0.65), seconds: \.light_s),
         TodayStage(id: "rem", name: "REM", color: .teal, seconds: \.rem_s),
         TodayStage(id: "awake", name: tr("Czuwanie", "Awake"), color: .orange.opacity(0.7), seconds: \.awake_s)]
    }
    static func total(_ n: Night) -> Double { all.reduce(0) { $0 + (n[keyPath: $1.seconds] ?? 0) } }
}

/// Sleep in detail: tonight's plan, last night, trends and regularity.
struct TodaySleepScreen: View {
    @State private var days = 14

    var body: some View {
        Screen(tr("Sen", "Sleep")) {
            Picker(tr("Okres", "Period"), selection: $days) {
                Text(tr("14 nocy", "14 nights")).tag(14)
                Text(tr("30 nocy", "30 nights")).tag(30)
                Text(tr("90 nocy", "90 nights")).tag(90)
            }
            .pickerStyle(.segmented)
            .labelsHidden()

            // Extras: the screen works without them.
            AsyncContent(load: { try await $0.performance() }) { p, _ in
                TodaySleepCoachCard(sleep: p.sleep)
            }
            AsyncContent(id: days, load: { [days] in try await $0.performanceHistory(days: days) }) { history, _ in
                if history.days.contains(where: { $0.sleep_pct != nil }) {
                    TodaySleepNeedCard(days: history.days)
                }
            }
            AsyncContent(id: days, load: { [days] in try await $0.sleep(days: days) }) { data, _ in
                if let last = data.last {
                    detail(data, last: last)
                } else {
                    Card {
                        EmptyStateView(icon: "moon", text: tr("Brak danych o śnie. Zsynchronizuj zegarek na ekranie Dziś.",
                                                              "No sleep data. Sync your watch on the Today screen."))
                    }
                }
            }
        }
    }

    @ViewBuilder private func detail(_ d: SleepData, last: Night) -> some View {
        TodayLastNightCard(night: last)

        Card(tr("Dług snu · 7 dni", "Sleep debt · 7 days")) {
            if let debt = d.debt_h_7d {
                TodayBigNumber(value: debt <= 0.05 ? "0" : Fmt.dec(debt), unit: "h", caption: tr("poniżej potrzeby", "below need"))
                Text(tr("Potrzeba: \(Fmt.dec(d.need_h)) h na noc. ", "Need: \(Fmt.dec(d.need_h)) h a night. ")
                     + (debt <= 0.05 ? tr("Jesteś na bieżąco.", "You're caught up.")
                        : tr("Spokojniejsze dwa, trzy wieczory pomogą bardziej niż jedna długa noc.",
                             "Two or three calmer evenings will help more than one long night.")))
                    .font(.subheadline).foregroundStyle(.secondary)
            } else {
                EmptyStateView(icon: "moon", text: tr("Za mało nocy, żeby policzyć.", "Not enough nights to calculate."))
            }
        }

        ForEach(d.insights, id: \.title) { x in
            TodayInsightCard(title: x.title, text: x.body, tone: x.tone)
        }

        TodayNightsCard(nights: d.nights.sorted { $0.date < $1.date }, need: d.need_h)
        compare(d)
        regularity(d.regularity)
    }

    private func compare(_ d: SleepData) -> some View {
        func percent(_ v: Double?) -> String { v == nil ? Fmt.dash : "\(Fmt.int(v))%" }
        return Card(tr("Tydzień na tle 28 dni", "Week vs 28 days")) {
            Grid(alignment: .trailing, horizontalSpacing: 16, verticalSpacing: 8) {
                GridRow {
                    Text(tr("Miara", "Measure")).gridColumnAlignment(.leading)
                    Text(tr("7 dni", "7 days"))
                    Text(tr("28 dni", "28 days"))
                }
                .font(.caption).foregroundStyle(.secondary)
                row(tr("Czas snu", "Time asleep"), TodayText.hours(d.avg_7d?.hours), TodayText.hours(d.baseline_28d?.hours))
                row(tr("Wynik", "Score"), Fmt.int(d.avg_7d?.score), Fmt.int(d.baseline_28d?.score))
                row(tr("Głęboki", "Deep"), percent(d.avg_7d?.deep_pct), percent(d.baseline_28d?.deep_pct))
                row("REM", percent(d.avg_7d?.rem_pct), percent(d.baseline_28d?.rem_pct))
            }
            .frame(maxWidth: .infinity)
            if let week = d.avg_7d?.hours, let base = d.baseline_28d?.hours {
                let diff = TodayText.signedInt(((week - base) * 60).rounded())
                Text(tr("Różnica w czasie snu: \(diff) min na noc.", "Difference in sleep time: \(diff) min a night."))
                    .font(.caption).foregroundStyle(.secondary)
            }
        }
    }

    private func row(_ label: String, _ week: String, _ base: String) -> some View {
        GridRow {
            Text(label).frame(maxWidth: .infinity, alignment: .leading)
            Text(week).fontWeight(.semibold).monospacedDigit()
            Text(base).foregroundStyle(.secondary).monospacedDigit()
        }
        .font(.subheadline)
    }

    private func regularity(_ r: SleepData.Regularity?) -> some View {
        Card(tr("Regularność", "Consistency")) {
            if let r {
                MetricGrid {
                    Metric(label: tr("Zwykle zasypiasz", "Usual bedtime"), value: r.avg_bed ?? Fmt.dash,
                           detail: "± \(Fmt.int(r.bed_std_min)) min")
                    Metric(label: tr("Zwykle wstajesz", "Usual wake-up"), value: r.avg_wake ?? Fmt.dash,
                           detail: "± \(Fmt.int(r.wake_std_min)) min")
                }
            } else {
                EmptyStateView(icon: "timer", text: tr("Za mało nocy z godzinami zasypiania.", "Not enough nights with bedtimes."))
            }
        }
    }
}

/// How much sleep is needed tonight, why, and when to be in bed.
private struct TodaySleepCoachCard: View {
    let sleep: Performance.SleepCoach

    var body: some View {
        if sleep.need_h != nil || sleep.recommended_bedtime != nil {
            Card(tr("Plan na dzisiejszą noc", "Tonight's plan")) {
                HStack {
                    TodayBigNumber(value: sleep.recommended_bedtime ?? Fmt.dash, caption: tr("W łóżku o", "In bed at"))
                    Image(systemName: "arrow.right").foregroundStyle(.secondary)
                    TodayBigNumber(value: sleep.wake_time ?? Fmt.dash, caption: tr("Pobudka", "Wake-up"))
                }
                ForEach(sleep.need_parts, id: \.label) { part in
                    LabeledContent(part.label, value: TodayText.hours(part.hours)).font(.subheadline)
                }
                Divider()
                LabeledContent(tr("Potrzeba snu", "Sleep need"), value: TodayText.hours(sleep.need_h)).font(.headline)
                if let pct = sleep.performance_pct {
                    let slept = TodayText.hours(sleep.slept_h)
                    Text(tr("Ostatnia noc: \(slept), czyli \(Fmt.int(pct))% potrzeby.", "Last night: \(slept), \(Fmt.int(pct))% of your need."))
                        .font(.caption).foregroundStyle(.secondary)
                }
            }
        }
    }
}

private struct TodaySleepNeedCard: View {
    let days: [PerfDay]
    @State private var selected: Date?

    var body: some View {
        let shown = days.first { day in
            guard let selected, let d = Day.date(day.date) else { return false }
            return Calendar.current.isDate(d, inSameDayAs: selected)
        }
        Card(tr("Sen jako % potrzeby", "Sleep as % of need")) {
            Chart {
                ForEach(days) { day in
                    if let pct = day.sleep_pct, let d = Day.date(day.date) {
                        BarMark(x: .value("date", d, unit: .day), y: .value("%", pct))
                            .foregroundStyle(TodayPalette.sleep)
                            .accessibilityLabel(Fmt.shortDate(day.date))
                            .accessibilityValue("\(Fmt.int(pct))%")
                    }
                }
                RuleMark(y: .value("%", 100))
                    .foregroundStyle(Color.secondary)
                    .lineStyle(StrokeStyle(dash: [4, 3]))
                    .annotation(position: .top, alignment: .trailing) { Text("100%").font(.caption2).foregroundStyle(.secondary) }
            }
            .chartXSelection(value: $selected)
            .frame(height: 150)
            if let shown {
                Text("\(Fmt.shortDate(shown.date)): \(shown.sleep_pct.map { "\(Fmt.int($0))%" } ?? Fmt.dash)")
                    .font(.caption).foregroundStyle(.secondary)
            }
        }
    }
}

private struct TodayLastNightCard: View {
    let night: Night

    var body: some View {
        let total = TodayStage.total(night)
        Card("\(tr("Ostatnia noc", "Last night")) · \(Fmt.shortDate(night.date))") {
            HStack {
                TodayBigNumber(value: TodayText.hours(night.hours), caption: tr("Sen", "Sleep"))
                VStack(alignment: .trailing) {
                    Text(Fmt.int(night.score)).font(.system(.title, design: .rounded).weight(.bold))
                    Text(tr("wynik snu", "sleep score")).font(.caption).foregroundStyle(.secondary)
                }
                .accessibilityElement(children: .combine)
            }
            if total > 0 {
                GeometryReader { g in
                    HStack(spacing: 0) {
                        ForEach(TodayStage.all) { s in
                            s.color.frame(width: g.size.width * CGFloat((night[keyPath: s.seconds] ?? 0) / total))
                        }
                    }
                }
                .frame(height: 16)
                .clipShape(Capsule())
                .accessibilityHidden(true)
                Grid(alignment: .trailing, horizontalSpacing: 14, verticalSpacing: 6) {
                    ForEach(TodayStage.all) { s in
                        let seconds = night[keyPath: s.seconds] ?? 0
                        GridRow {
                            HStack(spacing: 8) { Circle().fill(s.color).frame(width: 9, height: 9); Text(s.name) }
                                .frame(maxWidth: .infinity, alignment: .leading)
                            Text(TodayText.hours(seconds / 3600)).monospacedDigit()
                            Text("\(Int((seconds / total * 100).rounded()))%").foregroundStyle(.secondary).monospacedDigit()
                        }
                        .font(.subheadline)
                    }
                }
            } else {
                Text(tr("Brak danych o fazach snu", "No sleep stage data")).font(.caption).foregroundStyle(.secondary)
            }
            LabeledContent(tr("Zasnąłem", "Fell asleep"), value: night.bed_time ?? Fmt.dash).font(.subheadline)
            LabeledContent(tr("Pobudka", "Wake-up"), value: night.wake_time ?? Fmt.dash).font(.subheadline)
            if night.spo2 != nil || night.respiration != nil || night.sleep_stress != nil {
                MetricGrid {
                    if let v = night.spo2 { Metric(label: "SpO₂", value: "\(Fmt.int(v))%") }
                    if let v = night.respiration { Metric(label: tr("Oddech", "Respiration"), value: Fmt.dec(v), unit: "/min") }
                    if let v = night.sleep_stress { Metric(label: tr("Stres w śnie", "Sleep stress"), value: Fmt.int(v)) }
                }
            }
        }
    }
}

/// Stacked stages per night; tap a night to read it.
private struct TodayNightsCard: View {
    let nights: [Night]
    let need: Double
    @State private var table = false
    @State private var touched: Date?
    @State private var picked: String?

    private var selected: Night? { nights.first { $0.date == picked } ?? nights.last }

    var body: some View {
        Card(tr("Fazy snu po nocach", "Sleep stages by night")) {
            Button(table ? tr("Wykres", "Chart") : tr("Tabela", "Table")) { table.toggle() }
                .buttonStyle(.borderless)
        } content: {
            if nights.isEmpty {
                EmptyStateView(icon: "moon", text: tr("Brak nocy w tym okresie.", "No nights in this period."))
            } else if table {
                tableView
            } else {
                legend
                chart
                if let night = selected { readout(night) }
            }
        }
    }

    private var chart: some View {
        Chart {
            ForEach(nights) { night in
                if let date = Day.date(night.date) {
                    let dim = night.date == selected?.date ? 1.0 : 0.6
                    if TodayStage.total(night) > 0 {
                        ForEach(TodayStage.all) { s in
                            BarMark(x: .value("date", date, unit: .day), y: .value("h", (night[keyPath: s.seconds] ?? 0) / 3600))
                                .foregroundStyle(s.color)
                                .opacity(dim)
                                .accessibilityLabel("\(Fmt.shortDate(night.date)), \(s.name)")
                                .accessibilityValue(TodayText.hours((night[keyPath: s.seconds] ?? 0) / 3600))
                        }
                    } else if let hours = night.hours {
                        BarMark(x: .value("date", date, unit: .day), y: .value("h", hours))
                            .foregroundStyle(Color.gray)
                            .opacity(dim)
                    }
                }
            }
            RuleMark(y: .value("h", need))
                .foregroundStyle(Color.secondary)
                .lineStyle(StrokeStyle(dash: [4, 3]))
        }
        .chartXSelection(value: $touched)
        .chartYAxisLabel("h")
        .frame(height: 200)
        .onChange(of: touched) { _, date in
            if let date { picked = Day.string(date) }
        }
    }

    private var legend: some View {
        LazyVGrid(columns: [GridItem(.adaptive(minimum: 90), alignment: .leading)], alignment: .leading, spacing: 4) {
            ForEach(TodayStage.all) { s in
                HStack(spacing: 5) { Circle().fill(s.color).frame(width: 8, height: 8); Text(s.name) }
            }
            HStack(spacing: 5) { Text("- -"); Text(tr("potrzeba \(Fmt.dec(need)) h", "need \(Fmt.dec(need)) h")) }
        }
        .font(.caption).foregroundStyle(.secondary)
    }

    private func readout(_ n: Night) -> some View {
        var head = "\(Fmt.shortDate(n.date)) · \(TodayText.hours(n.hours))"
        if let score = n.score { head += " · " + tr("wynik \(Fmt.int(score))", "score \(Fmt.int(score))") }
        head += " · \(n.bed_time ?? Fmt.dash) → \(n.wake_time ?? Fmt.dash)"
        let stages = TodayStage.total(n) > 0
            ? TodayStage.all.map { "\($0.name.lowercased()) \(TodayText.hours((n[keyPath: $0.seconds] ?? 0) / 3600))" }.joined(separator: " · ")
            : tr("bez podziału na fazy", "no stage breakdown")
        return VStack(alignment: .leading, spacing: 2) {
            Text(head).font(.subheadline.weight(.medium))
            Text(stages).font(.caption).foregroundStyle(.secondary)
        }
    }

    private var tableView: some View {
        Grid(alignment: .trailing, horizontalSpacing: 14, verticalSpacing: 6) {
            GridRow {
                Text(tr("Noc", "Night")).gridColumnAlignment(.leading)
                Text(tr("Sen", "Sleep"))
                Text(tr("Głęb.", "Deep"))
                Text("REM")
                Text(tr("Wynik", "Score"))
            }
            .font(.caption).foregroundStyle(.secondary)
            ForEach(nights.reversed()) { n in
                GridRow {
                    Text(Fmt.shortDate(n.date)).frame(maxWidth: .infinity, alignment: .leading)
                    Text(Fmt.dec(n.hours))
                    Text(Fmt.dec(n.deep_s.map { $0 / 3600 }))
                    Text(Fmt.dec(n.rem_s.map { $0 / 3600 }))
                    Text(Fmt.int(n.score))
                }
                .font(.subheadline).monospacedDigit()
            }
        }
    }
}
