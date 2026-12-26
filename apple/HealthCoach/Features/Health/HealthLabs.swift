import SwiftUI

enum HealthLabText {
    static var advice: String { tr("Poza zakresem laboratorium: omów z lekarzem.", "Outside the lab's range: discuss with your doctor.") }

    /// Lab history spans years, so the year matters.
    static func date(_ s: String) -> String {
        guard let d = Day.date(s) else { return Fmt.dash }
        let f = DateFormatter()
        f.locale = AppLanguage.current.locale
        f.setLocalizedDateFormatFromTemplate("dMMMyyyy")
        return f.string(from: d)
    }

    static func reference(_ l: LabEntry) -> String? {
        if let t = l.ref_text, !t.isEmpty { return t }
        if let lo = l.ref_low, let hi = l.ref_high { return "\(Fmt.num(lo)) – \(Fmt.num(hi))" }
        if let hi = l.ref_high { return tr("do \(Fmt.num(hi))", "up to \(Fmt.num(hi))") }
        if let lo = l.ref_low { return tr("od \(Fmt.num(lo))", "from \(Fmt.num(lo))") }
        return nil
    }
}

extension LabItem {
    var healthIsOut: Bool { latest.flag == .low || latest.flag == .high }
}

private struct HealthLabFlag: View {
    let flag: LabFlag?
    var body: some View {
        switch flag {
        case .low: Badge(text: tr("↓ poniżej zakresu", "↓ below range"), color: .orange)
        case .high: Badge(text: tr("↑ powyżej zakresu", "↑ above range"), color: .orange)
        default: EmptyView()
        }
    }
}

private struct HealthLabRow: View {
    let item: LabItem

    var body: some View {
        NavigationLink {
            HealthLabMarker(item: item)
        } label: {
            HStack(spacing: 8) {
                VStack(alignment: .leading, spacing: 3) {
                    Text(item.name).fontWeight(.semibold)
                    Text(subtitle).font(.caption).foregroundStyle(.secondary)
                    HealthLabFlag(flag: item.latest.flag)
                }
                Spacer(minLength: 8)
                VStack(alignment: .trailing) {
                    Text(item.latest.value_text).font(.headline).monospacedDigit()
                        .foregroundStyle(item.healthIsOut ? Color.orange : Color.primary)
                    Text(item.unit ?? "").font(.caption).foregroundStyle(.secondary)
                }
                Image(systemName: "chevron.right").font(.caption).foregroundStyle(.tertiary)
            }
            .multilineTextAlignment(.leading)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .padding(.vertical, 2)
    }

    private var subtitle: String {
        var text = HealthLabText.date(item.latest.date)
        if let ref = HealthLabText.reference(item.latest) { text += " · " + tr("zakres ", "range ") + ref }
        return text
    }
}

/// A card that opens and closes.
private struct HealthFold<Content: View>: View {
    let title: String
    let count: Int
    @ViewBuilder let content: Content
    @State private var open = false

    var body: some View {
        Card {
            DisclosureGroup(isExpanded: $open) {
                VStack(alignment: .leading, spacing: 8) { content }.padding(.top, 8)
            } label: {
                HStack {
                    Text(title).font(.headline)
                    Spacer()
                    Text("\(count)").foregroundStyle(.secondary)
                }
                .contentShape(Rectangle())
                .onTapGesture { withAnimation { open.toggle() } }
            }
        }
    }
}

struct HealthLabs: View {
    var body: some View {
        AsyncContent(load: { try await $0.labs() }) { labs, _ in
            let all = labs.groups.flatMap(\.items)
            let flagged = all.filter(\.healthIsOut)
            if all.isEmpty {
                Card {
                    EmptyStateView(icon: "list.bullet.rectangle",
                                   text: tr("Nie ma jeszcze wyników badań. Po imporcie z przychodni pojawią się tutaj.",
                                            "No lab results yet. They appear here after an import from your clinic."))
                }
                HealthDocuments()
            } else {
                Card(tr("Poza zakresem", "Out of range"), action: {
                    Badge(text: "\(labs.out_of_range)", color: labs.out_of_range > 0 ? .orange : .green)
                }) {
                    if flagged.isEmpty {
                        EmptyStateView(icon: "checkmark", text: tr("Wszystkie ostatnie wyniki mieszczą się w zakresach laboratorium.",
                                                                    "All latest results are within the lab's ranges."))
                    } else {
                        ForEach(flagged) { HealthLabRow(item: $0) }
                        Text(HealthLabText.advice + " " + tr("To nie jest diagnoza.", "This is not a diagnosis."))
                            .font(.caption).foregroundStyle(.secondary)
                    }
                }

                ForEach(labs.groups) { group in
                    HealthFold(title: group.group, count: group.items.count) {
                        ForEach(group.items.filter(\.healthIsOut) + group.items.filter { !$0.healthIsOut }) {
                            HealthLabRow(item: $0)
                        }
                    }
                }

                HealthDocuments()

                if !labs.reports.isEmpty {
                    HealthFold(title: tr("Badania", "Reports"), count: labs.reports.count) {
                        let reports = labs.reports.sorted { $0.date > $1.date }
                        ForEach(reports.indices, id: \.self) { i in
                            let r = reports[i]
                            HStack {
                                VStack(alignment: .leading, spacing: 2) {
                                    Text(r.title.isEmpty ? tr("Badanie", "Test") : r.title).fontWeight(.semibold).lineLimit(2)
                                    Text([HealthLabText.date(r.date), r.lab].filter { !$0.isEmpty }.joined(separator: " · "))
                                        .font(.caption).foregroundStyle(.secondary)
                                }
                                Spacer()
                                Text(plural(r.count, pl: ("{n} wyn.", "{n} wyn.", "{n} wyn."), en: ("{n} result", "{n} results")))
                                    .font(.subheadline).foregroundStyle(.secondary)
                            }
                        }
                    }
                }
            }
        }
    }
}

private struct HealthLabMarker: View {
    let item: LabItem

    var body: some View {
        let l = item.latest
        let points = item.points.filter { $0.value != nil }.sorted { $0.date < $1.date }
        Screen(item.name) {
            Card {
                HStack(alignment: .firstTextBaseline, spacing: 6) {
                    Text(l.value_text).font(.largeTitle.weight(.semibold))
                    Text(item.unit ?? "").foregroundStyle(.secondary)
                    Spacer()
                    HealthLabFlag(flag: l.flag)
                }
                MetricGrid {
                    Metric(label: tr("Data", "Date"), value: HealthLabText.date(l.date))
                    Metric(label: tr("Zakres lab.", "Lab range"), value: HealthLabText.reference(l) ?? Fmt.dash)
                    Metric(label: tr("Poprzednio", "Previous"), value: item.previous?.value_text ?? Fmt.dash)
                }
            }
            Card(tr("Historia", "History")) {
                if points.isEmpty {
                    EmptyStateView(icon: "info.circle", text: tr("Wynik opisowy, bez wykresu.", "Descriptive result, no chart."))
                } else {
                    HealthTimeChart(
                        label: tr("Historia: \(item.name)", "History: \(item.name)"),
                        dates: points.map(\.date),
                        series: [HealthSeries(name: item.name, color: .indigo, kind: .line, values: points.map(\.value),
                                              marks: true, format: { "\(Fmt.num($0)) \(item.unit ?? "")" })],
                        band: l.ref_low != nil || l.ref_high != nil ? (l.ref_low, l.ref_high) : nil,
                        height: 200)
                }
                if points.count > 1 {
                    Text(tr("Od \(HealthLabText.date(points[0].date)) do \(HealthLabText.date(points[points.count - 1].date)). Pasmo to zakres z ostatniego badania.",
                            "From \(HealthLabText.date(points[0].date)) to \(HealthLabText.date(points[points.count - 1].date)). The band is the range from the latest test."))
                        .font(.caption).foregroundStyle(.secondary)
                }
                if item.healthIsOut {
                    Text(HealthLabText.advice).font(.subheadline).foregroundStyle(.orange)
                }
            }
        }
    }
}
