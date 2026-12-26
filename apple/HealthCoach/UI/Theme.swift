import SwiftUI

enum Theme {
    static let spacing: CGFloat = 12
    static let radius: CGFloat = 18
    static let contentWidth: CGFloat = 720

    #if os(iOS)
    static let background = Color(uiColor: .systemGroupedBackground)
    static let card = Color(uiColor: .secondarySystemGroupedBackground)
    static let fill = Color(uiColor: .tertiarySystemFill)
    #else
    static let background = Color(nsColor: .windowBackgroundColor)
    static let card = Color(nsColor: .controlBackgroundColor)
    static let fill = Color.primary.opacity(0.06)
    #endif
}

// No shame colors: attention is orange, never alarm red.
extension Tone {
    var color: Color {
        switch self {
        case .good: return .green
        case .warn: return .orange
        case .neutral, .unknown: return .secondary
        }
    }
}
extension Verdict {
    var color: Color {
        switch self {
        case .go: return .green
        case .easy: return .orange
        case .rest: return .indigo
        case .unknown: return .gray
        }
    }
    var icon: String {
        switch self {
        case .go: return "arrow.up"
        case .easy: return "minus"
        case .rest: return "moon"
        case .unknown: return "info"
        }
    }
    var word: String {
        switch self {
        case .go: return tr("Mocno", "Go")
        case .easy: return tr("Lżej", "Easier")
        case .rest: return tr("Odpuść", "Rest")
        case .unknown: return tr("Brak danych", "No data")
        }
    }
}
extension Band {
    var color: Color {
        switch self {
        case .green: return .green
        case .yellow: return .yellow
        case .red: return .orange
        case .unknown: return .gray
        }
    }
}
extension Mode {
    var name: String {
        switch self {
        case .normal: return tr("Normalny", "Normal")
        case .sick: return tr("Choroba", "Sick")
        case .travel: return tr("Delegacja", "Travel")
        case .break: return tr("Przerwa", "Break")
        case .unknown: return Fmt.dash
        }
    }
}
extension DataSourceName {
    var name: String { rawValue.capitalized }
}

extension View {
    /// Decimal keyboard on iOS; nothing on macOS.
    @ViewBuilder func decimalInput() -> some View {
        #if os(iOS)
        keyboardType(.decimalPad)
        #else
        self
        #endif
    }
    @ViewBuilder func urlInput() -> some View {
        #if os(iOS)
        keyboardType(.URL).textInputAutocapitalization(.never).autocorrectionDisabled()
        #else
        autocorrectionDisabled()
        #endif
    }
}
