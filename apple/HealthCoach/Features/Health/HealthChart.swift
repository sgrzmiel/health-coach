import Charts
import SwiftUI

/// One series of `HealthTimeChart`. `values` run parallel to the chart's dates; nil is a gap, never zero.
struct HealthSeries {
    enum Kind { case line, dot, bar }
    var name: String
    var color: Color
    var kind: Kind
    var values: [Double?]
    var area = false
    var marks = false
    var curved = false
    /// Per-point colours (bars).
    var colors: [Color]? = nil
    /// Pale points, e.g. incomplete days.
    var faded: [Bool]? = nil
    var format: (Double) -> String = { Fmt.num($0) }
}

struct HealthRefLine {
    var value: Double
    var label: String
}

/// Dated chart with legend, reference lines, a reference band and a readout for the touched day.
struct HealthTimeChart: View {
    let label: String
    let dates: [String]
    let series: [HealthSeries]
    var refLines: [HealthRefLine] = []
    var band: (low: Double?, high: Double?)? = nil
    var zero = false
    var height: CGFloat = 180
    var legend = false

    @State private var selected: Date?

    private struct Point: Identifiable {
        let id: Int
        let date: Date
        let value: Double
        let color: Color
        let opacity: Double
    }

    private var days: [Date] { dates.map { Day.date($0) ?? .distantPast } }

    private func points(_ s: HealthSeries, _ days: [Date]) -> [Point] {
        s.values.enumerated().compactMap { i, v in
            guard let v, i < days.count else { return nil }
            return Point(id: i, date: days[i], value: v,
                         color: s.colors.flatMap { i < $0.count ? $0[i] : nil } ?? s.color,
                         opacity: (s.faded.map { i < $0.count && $0[i] } ?? false) ? 0.35 : 1)
        }
    }

    private var yDomain: ClosedRange<Double> {
        var all = series.flatMap { $0.values.compactMap { $0 } } + refLines.map(\.value)
        if let l = band?.low { all.append(l) }
        if let h = band?.high { all.append(h) }
        let fromZero = zero || series.contains { $0.kind == .bar }
        if fromZero { all.append(0) }
        guard let lo = all.min(), let hi = all.max() else { return 0...1 }
        let pad = hi > lo ? (hi - lo) * 0.08 : max(abs(hi) * 0.05, 1)
        return (fromZero && lo >= 0 ? 0 : lo - pad)...(hi + pad)
    }

    var body: some View {
        if !series.contains(where: { $0.values.contains { $0 != nil } }) {
            EmptyStateView(icon: "chart.xyaxis.line", text: tr("Brak danych", "No data"))
        } else {
            VStack(alignment: .leading, spacing: 6) {
                header
                chart
            }
        }
    }

    private var selectedIndex: Int? {
        guard let selected else { return nil }
        return days.enumerated()
            .filter { i, _ in series.contains { i < $0.values.count && $0.values[i] != nil } }
            .min { abs($0.element.timeIntervalSince(selected)) < abs($1.element.timeIntervalSince(selected)) }?.offset
    }

    @ViewBuilder private var header: some View {
        if let i = selectedIndex {
            HStack(spacing: 10) {
                Text(Fmt.shortDate(dates[i])).fontWeight(.semibold)
                ForEach(series.indices, id: \.self) { n in
                    if i < series[n].values.count, let v = series[n].values[i] {
                        Text("\(series[n].name): \(series[n].format(v))")
                    }
                }
            }
            .font(.caption)
            .monospacedDigit()
            .lineLimit(1)
            .minimumScaleFactor(0.7)
        } else if legend {
            HStack(spacing: 12) {
                ForEach(series.indices, id: \.self) { n in
                    HStack(spacing: 4) {
                        Circle().fill(series[n].color).frame(width: 8, height: 8)
                        Text(series[n].name)
                    }
                }
            }
            .font(.caption)
            .foregroundStyle(.secondary)
        }
    }

    private var chart: some View {
        let days = self.days
        let y = yDomain
        let first = days.min() ?? Date()
        let last = days.max() ?? Date()
        let span = max(last.timeIntervalSince(first) / 86400, 1)
        let step = span / Double(max(days.count - 1, 1))
        let pad = max(step, 1) * 86400 * 0.6
        return GeometryReader { geo in
            let barWidth = max(2, min(18, (geo.size.width - 40) / CGFloat(span / max(step, 1) + 1) * 0.7))
            Chart {
                if let band, let start = days.first, days.count > 0 {
                    RectangleMark(xStart: .value("from", min(start, first)), xEnd: .value("to", last),
                                  yStart: .value("low", band.low ?? y.lowerBound), yEnd: .value("high", band.high ?? y.upperBound))
                        .foregroundStyle(Color.green.opacity(0.12))
                }
                ForEach(refLines.indices, id: \.self) { n in
                    RuleMark(y: .value("ref", refLines[n].value))
                        .lineStyle(StrokeStyle(lineWidth: 1, dash: [4, 3]))
                        .foregroundStyle(Color.secondary)
                        .annotation(position: .top, alignment: .leading, spacing: 1) {
                            Text(refLines[n].label).font(.caption2).foregroundStyle(.secondary)
                        }
                }
                ForEach(series.indices, id: \.self) { n in
                    marks(series[n], points(series[n], days), floor: y.lowerBound, barWidth: barWidth)
                }
                if let i = selectedIndex {
                    RuleMark(x: .value("selected", days[i]))
                        .foregroundStyle(Color.secondary.opacity(0.5))
                }
            }
            .chartYScale(domain: y)
            .chartXScale(domain: first.addingTimeInterval(-pad)...last.addingTimeInterval(pad))
            .chartXSelection(value: $selected)
        }
        .frame(height: height)
        .accessibilityLabel(label)
    }

    @ChartContentBuilder
    private func marks(_ s: HealthSeries, _ points: [Point], floor: Double, barWidth: CGFloat) -> some ChartContent {
        ForEach(points) { p in
            switch s.kind {
            case .bar:
                BarMark(x: .value("date", p.date), y: .value(s.name, p.value), width: .fixed(barWidth))
                    .foregroundStyle(p.color.opacity(p.opacity))
            case .dot:
                PointMark(x: .value("date", p.date), y: .value(s.name, p.value))
                    .symbolSize(18)
                    .foregroundStyle(p.color.opacity(0.7))
            case .line:
                if s.area {
                    AreaMark(x: .value("date", p.date), yStart: .value("floor", floor), yEnd: .value(s.name, p.value),
                             series: .value("series", s.name))
                        .foregroundStyle(p.color.opacity(0.12))
                        .interpolationMethod(s.curved ? .monotone : .linear)
                }
                LineMark(x: .value("date", p.date), y: .value(s.name, p.value), series: .value("series", s.name))
                    .foregroundStyle(p.color)
                    .interpolationMethod(s.curved ? .monotone : .linear)
                if s.marks || points.count < 2 {
                    PointMark(x: .value("date", p.date), y: .value(s.name, p.value))
                        .symbolSize(22)
                        .foregroundStyle(p.color)
                }
            }
        }
    }
}
