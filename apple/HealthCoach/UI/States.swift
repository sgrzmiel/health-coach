import SwiftUI

struct LoadingView: View {
    var body: some View {
        ProgressView()
            .frame(maxWidth: .infinity, minHeight: 120)
            .accessibilityLabel(tr("Wczytywanie", "Loading"))
    }
}

struct EmptyStateView: View {
    var icon: String = "tray"
    let text: String
    var actionTitle: String? = nil
    var action: (() -> Void)? = nil

    var body: some View {
        VStack(spacing: 10) {
            Image(systemName: icon).font(.title2).foregroundStyle(.secondary)
            Text(text).multilineTextAlignment(.center).foregroundStyle(.secondary)
            if let actionTitle, let action { Button(actionTitle, action: action).buttonStyle(.bordered) }
        }
        .frame(maxWidth: .infinity)
        .padding(.vertical, 20)
    }
}

struct ErrorStateView: View {
    let message: String
    let retry: () -> Void

    var body: some View {
        Card {
            EmptyStateView(icon: "wifi.exclamationmark", text: message,
                           actionTitle: tr("Spróbuj ponownie", "Try again"), action: retry)
        }
    }
}

struct LanguagePicker: View {
    @EnvironmentObject private var session: AppSession
    var body: some View {
        Picker("Język / Language", selection: $session.language) {
            Text("Polski").tag(AppLanguage.pl)
            Text("English").tag(AppLanguage.en)
        }
    }
}
