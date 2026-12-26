import Charts
import SwiftUI

// Helpers shared by the Today, Sleep and Movement screens.

enum TodayPalette {
    static let sleep = Color.indigo
    static let weight = Color.teal
    static let eaten = Color.orange
    static let protein = Color.purple
    static let move = Color.green
    static let strain = Color.blue
    static let strength = Color.pink
}

enum TodayText {
    static func hours(_ h: Double?) -> String { Fmt.duration(minutes: h.map { $0 * 60 }) }
    static func relative(_ date: String?) -> String { Fmt.ago(date.map { Day.between($0, Day.today) }) }
    static func source(_ key: String) -> String { key == "app" ? tr("w aplikacji", "in app") : key.capitalized }
    static func signedInt(_ v: Double?) -> String { Fmt.signed(v, decimals: 0) }
}

extension Tone {
    var todayIcon: String {
        switch self {
        case .warn: return "exclamationmark.triangle"
        case .good: return "checkmark"
        case .neutral, .unknown: return "info"
        }
    }
}

/// Round tinted icon used in rows and cards.
struct TodayIcon: View {
    let name: String
    let color: Color
    var size: CGFloat = 34
    var body: some View {
        Image(systemName: name)
            .font(.system(size: size * 0.45, weight: .semibold))
            .foregroundStyle(color)
            .frame(width: size, height: size)
            .background(color.opacity(0.15), in: Circle())
            .accessibilityHidden(true)
    }
}

struct TodayChevron: View {
    var body: some View {
        Image(systemName: "chevron.right").font(.caption.weight(.semibold)).foregroundStyle(.tertiary).accessibilityHidden(true)
    }
}

/// Large number with a small unit and a caption under it.
struct TodayBigNumber: View {
    let value: String
    var unit: String? = nil
    let caption: String
    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            HStack(alignment: .firstTextBaseline, spacing: 3) {
                Text(value).font(.system(.largeTitle, design: .rounded).weight(.bold)).monospacedDigit()
                    .lineLimit(1).minimumScaleFactor(0.6)
                if let unit, value != Fmt.dash { Text(unit).font(.headline).foregroundStyle(.secondary) }
            }
            Text(caption).font(.caption).foregroundStyle(.secondary)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .accessibilityElement(children: .combine)
    }
}

struct TodayMeter: View {
    let label: String
    let value: Double?
    let max: Double?
    let color: Color

    var body: some View {
        let fraction = min(1, Swift.max(0, (value ?? 0) / Swift.max(max ?? 1, 1)))
        GeometryReader { g in
            ZStack(alignment: .leading) {
                Capsule().fill(Theme.fill)
                if fraction > 0 { Capsule().fill(color).frame(width: Swift.max(6, g.size.width * fraction)) }
            }
        }
        .frame(height: 7)
        .accessibilityElement()
        .accessibilityLabel(label)
        .accessibilityValue(value == nil ? tr("brak danych", "no data") : "\(Fmt.int(value)) / \(Fmt.int(max))")
    }
}

struct TodayInsightCard: View {
    let title: String
    let text: String
    let tone: Tone
    var body: some View {
        Card {
            HStack(alignment: .top, spacing: 12) {
                TodayIcon(name: tone.todayIcon, color: tone.color)
                VStack(alignment: .leading, spacing: 4) {
                    Text(title).font(.headline)
                    Text(text).font(.subheadline).foregroundStyle(.secondary)
                }
            }
        }
        .accessibilityElement(children: .combine)
    }
}

/// A card that pushes a screen.
struct TodayLinkCard<Destination: View, Content: View>: View {
    @ViewBuilder let destination: () -> Destination
    @ViewBuilder let content: () -> Content
    var body: some View {
        NavigationLink(destination: destination) {
            Card { content() }.contentShape(Rectangle())
        }
        .buttonStyle(.plain)
    }
}
