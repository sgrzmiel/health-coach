import SwiftUI

/// Drill-down for recovery and strain: today's score, what it is made of, and its history.
struct FormScoreScreen: View {
    enum Kind: Hashable { case recovery, strain }

    @State private var kind: Kind
    @State private var days = 30

    init(kind: Kind) {
        _kind = State(initialValue: kind)
    }

    private var title: String { kind == .recovery ? tr("Regeneracja", "Recovery") : tr("Obciążenie", "Strain") }

    var body: some View {
        Screen(title) {
            Picker(tr("Wynik", "Score"), selection: $kind) {
                Text(tr("Regeneracja", "Recovery")).tag(Kind.recovery)
                Text(tr("Obciążenie", "Strain")).tag(Kind.strain)
            }
            .pickerStyle(.segmented)
            .labelsHidden()

            AsyncContent(load: { try await $0.performance() }) { perf, _ in
                if kind == .recovery {
                    FormRecoveryCards(recovery: perf.recovery)
                } else {
                    FormStrainCards(strain: perf.strain)
                }
            }

            Card(tr("Historia", "History")) {
                Picker(tr("Okres w dniach", "Period in days"), selection: $days) {
                    Text("14").tag(14)
                    Text("30").tag(30)
                    Text(tr("90 dni", "90 days")).tag(90)
                }
                .pickerStyle(.segmented)
                .labelsHidden()
                AsyncContent(id: days, load: { try await $0.performanceHistory(days: days) }) { history, _ in
                    FormHistoryChart(kind: kind, days: history.days, height: 180)
                }
                if kind == .recovery { FormBandLegend() }
            }

            if kind == .recovery { FormInsightsCard() }
        }
    }
}

struct FormHistoryChart: View {
    let kind: FormScoreScreen.Kind
    let days: [PerfDay]
    let height: CGFloat

    var body: some View {
        if kind == .recovery {
            HealthTimeChart(
                label: tr("Regeneracja po dniach", "Recovery by day"), dates: days.map(\.date),
                series: [HealthSeries(name: tr("Regeneracja", "Recovery"), color: .gray, kind: .bar, values: days.map(\.recovery),
                                      colors: days.map { formBandColor(formBand($0.recovery)) }, format: { Fmt.int($0) })],
                zero: true, height: height)
        } else {
            HealthTimeChart(
                label: tr("Obciążenie po dniach", "Strain by day"), dates: days.map(\.date),
                series: [HealthSeries(name: tr("Obciążenie", "Strain"), color: .blue, kind: .bar, values: days.map(\.strain),
                                      format: { Fmt.dec($0) })],
                zero: true, height: height)
        }
    }
}

private struct FormBandLegend: View {
    var body: some View {
        HStack(spacing: 12) {
            item(.green, "67+")
            item(.yellow, "34–66")
            item(.red, tr("do 33", "up to 33"))
        }
        .font(.caption)
        .foregroundStyle(.secondary)
    }

    private func item(_ band: Band, _ range: String) -> some View {
        HStack(spacing: 4) {
            Circle().fill(band.color).frame(width: 8, height: 8)
            Text("\(formBandWord(band)) (\(range))")
        }
    }
}

private struct FormRecoveryCards: View {
    let recovery: Performance.Recovery

    var body: some View {
        Card {
            VStack(spacing: 10) {
                FormDial(label: tr("Regeneracja", "Recovery"), value: recovery.score, max: 100,
                         color: formBandColor(recovery.band), size: 190, stroke: 12) {
                    Text(Fmt.int(recovery.score)).font(.system(size: 52, weight: .bold, design: .rounded))
                    if let band = recovery.band {
                        Label(formBandWord(band), systemImage: formBandIcon(band)).font(.subheadline.weight(.semibold))
                    }
                }
                Text(recovery.summary).multilineTextAlignment(.center)
            }
            .frame(maxWidth: .infinity)
        }
        Card(tr("Z czego się składa", "What it is made of")) {
            if recovery.parts.isEmpty {
                EmptyStateView(icon: "info.circle", text: tr("Brak składowych do pokazania.", "No parts to show."))
            }
            ForEach(recovery.parts) { part($0) }
            Text(tr("Waga to udział składowej w wyniku. Porównanie z Twoją własną normą.",
                    "Weight is the part's share of the score. Compared with your own norm."))
                .font(.caption).foregroundStyle(.secondary)
        }
    }

    private func part(_ x: Performance.RecoveryPart) -> some View {
        let weight = x.weight.map { Int(($0 <= 1 ? $0 * 100 : $0).rounded()) }
        var scored = x.score.map { "\(Fmt.int($0))/100" } ?? tr("bez oceny", "not scored")
        if let weight { scored += " · " + tr("waga \(weight)%", "weight \(weight)%") }
        return VStack(alignment: .leading, spacing: 4) {
            HStack(alignment: .firstTextBaseline) {
                Text(x.label).fontWeight(.semibold)
                Spacer()
                Text(Fmt.num(x.value)).fontWeight(.semibold).monospacedDigit()
                Text(x.unit).font(.caption).foregroundStyle(.secondary)
            }
            GeometryReader { geo in
                Capsule().fill(Theme.fill)
                    .overlay(alignment: .leading) {
                        Capsule().fill(formBandColor(formBand(x.score)))
                            .frame(width: geo.size.width * max(0, min(100, x.score ?? 0)) / 100)
                    }
            }
            .frame(height: 6)
            HStack {
                Text(tr("norma \(Fmt.num(x.baseline)) \(x.unit)", "norm \(Fmt.num(x.baseline)) \(x.unit)"))
                Spacer()
                Text(scored)
            }
            .font(.caption)
            .foregroundStyle(.secondary)
        }
        .accessibilityElement(children: .combine)
    }
}

private struct FormStrainCards: View {
    let strain: Performance.Strain

    var body: some View {
        let target = formTarget(strain)
        Card {
            VStack(spacing: 10) {
                FormDial(label: tr("Obciążenie", "Strain"), value: strain.score, max: formStrainMax,
                         color: .blue, size: 190, stroke: 12, target: target) {
                    Text(Fmt.dec(strain.score)).font(.system(size: 52, weight: .bold, design: .rounded))
                    Text(tr("z 21", "of 21")).font(.subheadline).foregroundStyle(.secondary)
                }
                if let target {
                    Badge(text: tr("Cel na dziś: \(Fmt.num(target.low))–\(Fmt.num(target.high)) (łuk zewnętrzny)",
                                   "Today's target: \(Fmt.num(target.low))–\(Fmt.num(target.high)) (outer arc)"))
                }
                Text(strain.summary).multilineTextAlignment(.center)
            }
            .frame(maxWidth: .infinity)
        }
        Card(tr("Z czego się składa", "What it is made of")) {
            if strain.parts.isEmpty {
                EmptyStateView(icon: "info.circle", text: tr("Dziś nic jeszcze nie podniosło obciążenia.", "Nothing has raised strain today."))
            }
            ForEach(strain.parts.indices, id: \.self) { i in
                HStack(alignment: .firstTextBaseline) {
                    Text(strain.parts[i].label)
                    Spacer(minLength: 8)
                    Text(strain.parts[i].value?.text ?? Fmt.dash).fontWeight(.semibold).multilineTextAlignment(.trailing)
                }
            }
        }
    }
}
