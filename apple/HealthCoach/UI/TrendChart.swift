import Charts
import SwiftUI

/// Simple line chart over dated values; gaps (nil) are skipped, never drawn as zero.
struct TrendChart: View {
    let points: [DatedValue]
    var color: Color = .accentColor
    var height: CGFloat = 140

    private struct Known: Identifiable {
        let date: Date
        let value: Double
        var id: Date { date }
    }

    private var known: [Known] {
        points.compactMap { p in
            guard let v = p.value, let d = Day.date(p.date) else { return nil }
            return Known(date: d, value: v)
        }
    }

    var body: some View {
        if known.isEmpty {
            EmptyStateView(icon: "chart.xyaxis.line", text: tr("Brak danych", "No data"))
        } else {
            Chart(known) { point in
                LineMark(x: .value("date", point.date), y: .value("value", point.value))
                    .foregroundStyle(color)
                    .interpolationMethod(.monotone)
                if known.count < 15 {
                    PointMark(x: .value("date", point.date), y: .value("value", point.value))
                        .foregroundStyle(color)
                }
            }
            .chartYScale(domain: .automatic(includesZero: false))
            .frame(height: height)
        }
    }
}
