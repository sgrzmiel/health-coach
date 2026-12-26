import Charts
import SwiftUI

private struct HealthBodyData {
    var weight: WeightData
    var energy: EnergyData
    var goals: Goals?
}

private func healthMetricValue(_ m: HealthMetric, _ v: Double?) -> String {
    m.key == "sleep_hours" || m.key == "vo2max" ? Fmt.dec(v) : Fmt.int(v)
}

/// Weekly means of complete days, so 90+ days stay readable on a phone.
private func healthByWeek(_ days: [EnergyDay]) -> [EnergyDay] {
    var out: [EnergyDay] = []
    var end = days.count
    while end > 0 {
        let week = days[max(0, end - 7)..<end]
        let full = week.filter(\.complete)
        func mean(_ key: (EnergyDay) -> Double?) -> Double? {
            let v = full.compactMap(key)
            return v.isEmpty ? nil : (v.reduce(0, +) / Double(v.count)).rounded()
        }
        if let first = week.first {
            out.append(EnergyDay(date: first.date, eaten: mean(\.eaten), burn: mean(\.burn),
                                 deficit: mean(\.deficit), protein_g: mean(\.protein_g), complete: true))
        }
        end -= 7
    }
    return out.reversed()
}

struct HealthTrends: View {
    private enum Part: Hashable { case body, watch }
    @State private var part = Part.body
    @State private var days = 90

    var body: some View {
        Picker(tr("Dział", "Section"), selection: $part) {
            Text(tr("Waga i energia", "Weight and energy")).tag(Part.body)
            Text(tr("Z zegarka", "From the watch")).tag(Part.watch)
        }
        .pickerStyle(.segmented)
        .labelsHidden()
        Picker(tr("Okres", "Period"), selection: $days) {
            ForEach([30, 90, 180], id: \.self) { n in Text(tr("\(n) dni", "\(n) days")).tag(n) }
        }
        .pickerStyle(.segmented)
        .labelsHidden()

        switch part {
        case .body:
            AsyncContent(id: days, load: { api in
                async let weight = api.weight(days: days)
                async let energy = api.energy(days: min(days, 90))
                async let goals = try? api.goals()
                return try await HealthBodyData(weight: weight, energy: energy, goals: goals)
            }) { data, _ in
                HealthWeightCard(data: data.weight, goal: data.goals?.goal_weight_kg, days: days)
                HealthEnergyCards(energy: data.energy, proteinTarget: data.goals?.protein_target_g, weekly: days > 30)
            }
        case .watch:
            AsyncContent(id: days, load: { try await $0.health(days: days) }) { data, _ in
                if data.metrics.isEmpty {
                    Card {
                        Text(tr("Brak danych zdrowotnych. Zsynchronizuj zegarek.", "No health data. Sync your watch."))
                            .foregroundStyle(.secondary)
                    }
                } else {
                    LazyVGrid(columns: [GridItem(.adaptive(minimum: 150), spacing: Theme.spacing, alignment: .top)],
                              spacing: Theme.spacing) {
                        ForEach(data.metrics) { HealthMetricTile(metric: $0) }
                    }
                }
                Text(tr("To obraz z zegarka i wagi, nie diagnoza lekarska.", "A picture from your watch and scale, not a medical diagnosis."))
                    .font(.caption).foregroundStyle(.secondary).multilineTextAlignment(.center)
            }
        }
    }
}

private struct HealthWeightCard: View {
    let data: WeightData
    let goal: Double?
    let days: Int
    @State private var table = false

    var body: some View {
        let s = data.stats
        Card(tr("Waga", "Weight"), action: {
            Button(table ? tr("Wykres", "Chart") : tr("Tabela", "Table")) { table.toggle() }
        }) {
            HStack(alignment: .firstTextBaseline, spacing: 4) {
                Text(Fmt.signed(s.change_kg)).font(.largeTitle.weight(.semibold)).monospacedDigit()
                Text(tr("kg w \(days) dni", "kg in \(days) days")).foregroundStyle(.secondary)
            }
            if table {
                weightTable
            } else {
                HealthTimeChart(
                    label: tr("Waga i trend", "Weight and trend"),
                    dates: data.points.map(\.date),
                    series: [
                        HealthSeries(name: tr("Pomiar", "Reading"), color: .secondary, kind: .dot,
                                     values: data.points.map(\.kg), format: { "\(Fmt.dec($0)) kg" }),
                        HealthSeries(name: tr("Trend", "Trend"), color: .blue, kind: .line,
                                     values: data.points.map(\.trend_kg), area: true, curved: true, format: { "\(Fmt.dec($0)) kg" }),
                    ],
                    refLines: goal.map { [HealthRefLine(value: $0, label: tr("cel \(Fmt.num($0))", "goal \(Fmt.num($0))"))] } ?? [],
                    height: 220, legend: true)
            }
            MetricGrid {
                Metric(label: tr("Tempo (4 tyg.)", "Pace (4 wk)"), value: Fmt.signed(s.rate_kg_per_week, decimals: 2), unit: tr("kg/tydz.", "kg/wk"))
                Metric(label: tr("Min / maks", "Min / max"), value: "\(Fmt.dec(s.min_kg)) / \(Fmt.dec(s.max_kg))")
                Metric(label: "BMI", value: Fmt.dec(s.bmi))
                Metric(label: tr("Twój TDEE", "Your TDEE"), value: Fmt.int(s.tdee_kcal), unit: "kcal")
                Metric(label: tr("Śr. spożycie", "Avg intake"), value: Fmt.int(s.avg_intake_kcal), unit: "kcal")
            }
            Text(tr("Pojedynczy pomiar skacze (woda, sól, podróż). Patrz na linię trendu.",
                    "A single reading jumps (water, salt, travel). Watch the trend line."))
                .font(.caption).foregroundStyle(.secondary)
        }
    }

    private var weightTable: some View {
        let rows = data.points.filter { $0.kg != nil }.reversed()
        return LazyVStack(spacing: 6) {
            row([tr("Data", "Date"), tr("Waga", "Weight"), tr("Trend", "Trend"), tr("Tłuszcz %", "Fat %"), tr("Mięśnie", "Muscle")])
                .font(.caption.weight(.semibold))
                .foregroundStyle(.secondary)
            ForEach(Array(rows)) { p in
                Divider()
                row([Fmt.shortDate(p.date), Fmt.dec(p.kg), Fmt.dec(p.trend_kg), Fmt.dec(p.fat_pct), Fmt.dec(p.muscle_kg)])
                    .font(.subheadline)
            }
        }
        .monospacedDigit()
    }

    private func row(_ cells: [String]) -> some View {
        HStack(spacing: 4) {
            ForEach(cells.indices, id: \.self) { i in
                Text(cells[i])
                    .lineLimit(1)
                    .minimumScaleFactor(0.7)
                    .frame(maxWidth: .infinity, alignment: i == 0 ? .leading : .trailing)
            }
        }
    }
}

private struct HealthEnergyCards: View {
    let energy: EnergyData
    let proteinTarget: Double?
    let weekly: Bool

    var body: some View {
        let bars = weekly ? healthByWeek(energy.days) : energy.days
        Card(weekly ? tr("Energia · średnie tygodniowe", "Energy · weekly averages") : tr("Energia", "Energy")) {
            HStack(alignment: .firstTextBaseline, spacing: 4) {
                Text(energy.avg_deficit.map { Fmt.int(abs($0)) } ?? Fmt.dash).font(.largeTitle.weight(.semibold)).monospacedDigit()
                Text((energy.avg_deficit ?? 0) < 0 ? tr("kcal śr. nadwyżki dziennie", "kcal avg daily surplus")
                                                   : tr("kcal śr. deficytu dziennie", "kcal avg daily deficit"))
                    .foregroundStyle(.secondary)
            }
            HealthTimeChart(
                label: tr("Kalorie zjedzone i spalone", "Calories eaten and burned"),
                dates: bars.map(\.date),
                series: [
                    HealthSeries(name: tr("Zjedzone", "Eaten"), color: .teal, kind: .bar, values: bars.map(\.eaten),
                                 faded: bars.map { !$0.complete }, format: { "\(Fmt.int($0)) kcal" }),
                    HealthSeries(name: tr("Spalone", "Burned"), color: .blue, kind: .line, values: bars.map(\.burn),
                                 format: { "\(Fmt.int($0)) kcal" }),
                ],
                zero: true, legend: true)
            Text(weekly ? tr("Tygodnie liczone tylko z pełnych dni.", "Weeks use complete days only.")
                        : tr("Blade słupki to niepełne dni — nie wchodzą do średnich.", "Pale bars are incomplete days and are left out of averages."))
                .font(.caption).foregroundStyle(.secondary)
        }
        Card(tr("Białko", "Protein")) {
            HStack(alignment: .firstTextBaseline, spacing: 4) {
                Text(Fmt.int(energy.avg_protein_g)).font(.largeTitle.weight(.semibold)).monospacedDigit()
                Text(tr("g średnio", "g on average")).foregroundStyle(.secondary)
            }
            HealthTimeChart(
                label: tr("Białko na dzień", "Protein per day"),
                dates: bars.map(\.date),
                series: [HealthSeries(name: tr("Białko", "Protein"), color: .indigo, kind: .bar, values: bars.map(\.protein_g),
                                      faded: bars.map { !$0.complete }, format: { "\(Fmt.int($0)) g" })],
                refLines: proteinTarget.map { [HealthRefLine(value: $0, label: tr("cel \(Fmt.num($0)) g", "goal \(Fmt.num($0)) g"))] } ?? [],
                zero: true, height: 130)
        }
    }
}

private func healthStatus(_ m: HealthMetric) -> (word: String, icon: String, color: Color) {
    if m.latest == nil { return (tr("Brak danych", "No data"), "minus", .secondary) }
    switch m.status {
    case .good: return (tr("Dobrze", "Good"), "arrow.up.right", Tone.good.color)
    case .warn: return (tr("Uwaga", "Attention"), "exclamationmark", Tone.warn.color)
    default: return (tr("W normie", "Normal"), "arrow.right", .secondary)
    }
}

private struct HealthMetricTile: View {
    let metric: HealthMetric

    var body: some View {
        NavigationLink {
            HealthMetricScreen(metric: metric)
        } label: {
            Card {
                HStack {
                    Text(metric.label).font(.subheadline.weight(.semibold)).lineLimit(2, reservesSpace: true)
                        .multilineTextAlignment(.leading)
                    Spacer()
                    Image(systemName: "chevron.right").font(.caption).foregroundStyle(.tertiary)
                }
                HStack(alignment: .firstTextBaseline, spacing: 3) {
                    Text(healthMetricValue(metric, metric.latest)).font(.title.weight(.semibold)).monospacedDigit()
                    Text(metric.unit).font(.caption).foregroundStyle(.secondary)
                }
                let status = healthStatus(metric)
                Label(status.word, systemImage: status.icon).font(.caption.weight(.semibold)).foregroundStyle(status.color)
                sparkline
                Text(metric.note).font(.caption).foregroundStyle(.secondary)
                if let date = metric.latest_date {
                    Text(Fmt.ago(Day.between(date, Day.today))).font(.caption2).foregroundStyle(.tertiary)
                }
            }
            .multilineTextAlignment(.leading)
        }
        .buttonStyle(.plain)
    }

    @ViewBuilder private var sparkline: some View {
        let values = metric.points.suffix(30).map(\.value)
        let known = values.enumerated().compactMap { i, v in v.map { (i: i, v: $0) } }
        if known.count < 2 {
            Text(tr("za mało danych", "not enough data")).font(.caption2).foregroundStyle(.tertiary).frame(height: 34)
        } else {
            Chart(known, id: \.i) { p in
                LineMark(x: .value("i", p.i), y: .value("v", p.v))
            }
            .chartXAxis(.hidden)
            .chartYAxis(.hidden)
            .chartYScale(domain: .automatic(includesZero: false))
            .foregroundStyle(.blue)
            .frame(height: 34)
            .accessibilityHidden(true)
        }
    }
}

private struct HealthMetricScreen: View {
    let metric: HealthMetric

    var body: some View {
        let m = metric
        Screen(m.label) {
            Card {
                MetricGrid {
                    Metric(label: tr("Ostatnio", "Latest"), value: healthMetricValue(m, m.latest), unit: m.unit)
                    Metric(label: tr("Śr. 7 dni", "7-day avg"), value: healthMetricValue(m, m.avg_7d), unit: m.unit)
                    Metric(label: tr("Norma 28 dni", "28-day norm"), value: healthMetricValue(m, m.baseline_28d), unit: m.unit)
                }
            }
            Card {
                HealthTimeChart(
                    label: m.label,
                    dates: m.points.map(\.date),
                    series: [HealthSeries(name: m.label, color: .blue, kind: .line, values: m.points.map(\.value),
                                          format: { "\(healthMetricValue(m, $0)) \(m.unit)" })],
                    refLines: m.baseline_28d.map { [HealthRefLine(value: $0, label: tr("norma", "norm"))] } ?? [],
                    height: 220)
                Text(m.note)
            }
        }
    }
}
