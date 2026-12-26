import SwiftUI

/// Standard scrolling page of cards with a large title and pull to refresh.
/// Do not add a NavigationStack inside: the app shell already provides one.
struct Screen<Content: View>: View {
    @EnvironmentObject private var session: AppSession
    private let title: String
    private let content: Content

    init(_ title: String, @ViewBuilder content: () -> Content) {
        self.title = title
        self.content = content()
    }

    var body: some View {
        ScrollView {
            VStack(spacing: Theme.spacing) {
                if session.isDemo {
                    Text(tr("Tryb demo: przykładowe dane", "Demo mode: sample data"))
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
                content
            }
            .frame(maxWidth: Theme.contentWidth)
            .padding()
            .frame(maxWidth: .infinity)
        }
        .background(Theme.background)
        .navigationTitle(title)
        .refreshable { session.reloadData() }
    }
}
