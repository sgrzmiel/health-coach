import SwiftUI

/// Grouped card with an optional title and trailing header action.
struct Card<Action: View, Content: View>: View {
    private let title: String?
    private let action: Action
    private let content: Content

    init(_ title: String? = nil, @ViewBuilder action: () -> Action, @ViewBuilder content: () -> Content) {
        self.title = title
        self.action = action()
        self.content = content()
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            if title != nil || Action.self != EmptyView.self {
                HStack(alignment: .firstTextBaseline) {
                    if let title { Text(title).font(.headline) }
                    Spacer(minLength: 8)
                    action.font(.subheadline)
                }
            }
            content
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Theme.card, in: RoundedRectangle(cornerRadius: Theme.radius, style: .continuous))
    }
}

extension Card where Action == EmptyView {
    init(_ title: String? = nil, @ViewBuilder content: () -> Content) {
        self.init(title, action: { EmptyView() }, content: content)
    }
}

/// One labelled number. Pass a formatted string (see `Fmt`); unknown is a dash.
struct Metric: View {
    let label: String
    let value: String
    var unit: String? = nil
    var detail: String? = nil
    var tone: Tone = .neutral

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(label).font(.caption).foregroundStyle(.secondary)
            // A long value shrinks instead of breaking in the middle of a number.
            HStack(alignment: .firstTextBaseline, spacing: 3) {
                Text(value).font(.title2.weight(.semibold)).monospacedDigit().layoutPriority(1)
                if let unit, value != Fmt.dash { Text(unit).font(.caption).foregroundStyle(.secondary) }
            }
            .lineLimit(1)
            .minimumScaleFactor(0.6)
            if let detail { Text(detail).font(.caption).foregroundStyle(tone.color) }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .accessibilityElement(children: .combine)
    }
}

/// Lays `Metric`s out in as many columns as fit.
struct MetricGrid<Content: View>: View {
    @ViewBuilder let content: Content
    var body: some View {
        LazyVGrid(columns: [GridItem(.adaptive(minimum: 100), spacing: Theme.spacing, alignment: .topLeading)],
                  alignment: .leading, spacing: Theme.spacing) { content }
    }
}

/// Small coloured capsule, e.g. a status or verdict.
struct Badge: View {
    let text: String
    var color: Color = .secondary
    var body: some View {
        Text(text)
            .font(.caption.weight(.semibold))
            .padding(.horizontal, 8)
            .padding(.vertical, 3)
            .foregroundStyle(color)
            .background(color.opacity(0.15), in: Capsule())
    }
}
