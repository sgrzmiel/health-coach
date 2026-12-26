import Charts
import SwiftUI

private enum TodayMoveUnit: Hashable { case steps, km }

/// Steps and distance by week, month or year.
struct TodayMovementScreen: View {
    @State private var period = MovementPeriod.week
    @State private var offset = 0
    @State private var unit = TodayMoveUnit.steps

    private struct Key: Hashable { let period: MovementPeriod; let offset: Int }

    var body: some View {
        Screen(tr("Kroki i dystans", "Steps and distance")) {
            Picker(tr("Okres", "Period"), selection: Binding(get: { period }, set: { period = $0; offset = 0 })) {
                Text(tr("Tydzień", "Week")).tag(MovementPeriod.week)
                Text(tr("Miesiąc", "Month")).tag(MovementPeriod.month)
                Text(tr("Rok", "Year")).tag(MovementPeriod.year)
            }
            .pickerStyle(.segmented)
            .labelsHidden()

            AsyncContent(id: Key(period: period, offset: offset),
                         load: { [period, offset] in try await $0.movement(period: period, offset: offset) }) { data, _ in
                navigation(data)
                if data.total.days == 0 {
                    Card { EmptyStateView(icon: "figure.walk", text: tr("Brak danych w tym okresie", "No data in this period")) }
                } else {
                    summary(data)
                    TodayMoveChart(data: data, unit: $unit)
                    activities(data)
                }
            }
        }
    }

    private func navigation(_ d: Movement) -> some View {
        HStack {
            Button { offset += 1 } label: { Image(systemName: "chevron.left").frame(width: 32, height: 28) }
                .disabled(!d.has_older)
                .accessibilityLabel(tr("Poprzedni okres", "Previous period"))
            Spacer()
            Text(name(d)).font(.headline)
            Spacer()
            Button { offset -= 1 } label: { Image(systemName: "chevron.right").frame(width: 32, height: 28) }
                .disabled(offset == 0)
                .accessibilityLabel(tr("Następny okres", "Next period"))
        }
        .buttonStyle(.bordered)
    }

    private func name(_ d: Movement) -> String {
        switch d.period {
        case .year: return String(d.start.prefix(4))
        case .month:
            guard let date = Day.date(d.start) else { return d.start }
            return date.formatted(.dateTime.month(.wide).year().locale(AppLanguage.current.locale))
        default: return "\(Fmt.shortDate(d.start)) – \(Fmt.shortDate(d.end))"
        }
    }

    private func summary(_ d: Movement) -> some View {
        let total = d.total
        var diff: Double?
        if let now = total.avg_steps, let before = d.previous.avg_steps, before != 0 {
            diff = ((now / before - 1) * 100).rounded()
        }
        return Card {
            HStack {
                TodayBigNumber(value: Fmt.int(total.steps), caption: tr("kroków", "steps"))
                TodayBigNumber(value: (total.km ?? 0) >= 1000 ? Fmt.int(total.km) : Fmt.dec(total.km), unit: "km",
                               caption: tr("z całego dnia", "all day"))
            }
            Text(tr("Średnio \(Fmt.int(total.avg_steps)) kroków dziennie", "\(Fmt.int(total.avg_steps)) steps a day on average")
                 + (diff.map { " · " + tr("\(TodayText.signedInt($0))% do poprzedniego okresu", "\(TodayText.signedInt($0))% vs the previous period") } ?? ""))
                .font(.subheadline).foregroundStyle(.secondary)
            if let best = total.best {
                Text(tr("Najlepszy dzień: \(Fmt.shortDate(best.date)), \(Fmt.int(best.steps)) kroków",
                        "Best day: \(Fmt.shortDate(best.date)), \(Fmt.int(best.steps)) steps"))
                    .font(.caption).foregroundStyle(.secondary)
            }
        }
    }

    @ViewBuilder private func activities(_ d: Movement) -> some View {
        if !d.activities.isEmpty {
            Card(tr("Zapisane aktywności", "Recorded activities")) {
                ForEach(d.activities) { a in
                    LabeledContent {
                        Text("\(Fmt.dec(a.km)) km").monospacedDigit()
                    } label: {
                        Text(a.label)
                        Text("\(a.count)× · \(Fmt.int(a.minutes)) min").font(.caption).foregroundStyle(.secondary)
                    }
                }
                if let since = d.activities_since, since > d.start {
                    Text(tr("Aktywności mam od \(Fmt.shortDate(since)).", "Activities go back to \(Fmt.shortDate(since))."))
                        .font(.caption).foregroundStyle(.secondary)
                }
            }
        }
    }
}

private struct TodayMoveChart: View {
    let data: Movement
    @Binding var unit: TodayMoveUnit
    @State private var selected: Date?

    private var component: Calendar.Component { data.period == .year ? .month : .day }

    private func value(_ bar: Movement.Bar) -> Double? { unit == .km ? bar.km : bar.steps }
    private func text(_ v: Double?) -> String {
        guard v != nil else { return tr("brak", "none") }
        return unit == .km ? "\(Fmt.dec(v)) km" : "\(Fmt.int(v)) \(tr("kroków", "steps"))"
    }
    private func label(_ date: String) -> String {
        guard data.period == .year, let d = Day.date(date) else { return Fmt.shortDate(date) }
        return d.formatted(.dateTime.month(.wide).locale(AppLanguage.current.locale))
    }

    var body: some View {
        let shown = data.bars.first { bar in
            guard let selected, let d = Day.date(bar.date) else { return false }
            return Calendar.current.isDate(d, equalTo: selected, toGranularity: component)
        }
        Card {
            Picker(tr("Jednostka", "Unit"), selection: $unit) {
                Text(tr("Kroki", "Steps")).tag(TodayMoveUnit.steps)
                Text("km").tag(TodayMoveUnit.km)
            }
            .pickerStyle(.segmented)
            .labelsHidden()

            Chart(data.bars) { bar in
                if let d = Day.date(bar.date), let v = value(bar) {
                    BarMark(x: .value("date", d, unit: component), y: .value("value", v))
                        .foregroundStyle(TodayPalette.move)
                        .accessibilityLabel(label(bar.date))
                        .accessibilityValue(text(v))
                }
            }
            .chartXSelection(value: $selected)
            .frame(height: 200)

            if let shown {
                Text("\(label(shown.date)): \(text(value(shown)))").font(.caption).foregroundStyle(.secondary)
            }
            if data.period == .year {
                Text(tr("Słupek to suma z miesiąca.", "Each bar is a monthly total.")).font(.caption).foregroundStyle(.secondary)
            }
        }
    }
}
