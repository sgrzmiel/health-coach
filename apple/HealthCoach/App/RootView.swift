import SwiftUI

struct RootView: View {
    @EnvironmentObject private var session: AppSession

    var body: some View {
        content
            .id(session.language) // strings are read at render time: rebuild on change
            .environment(\.locale, session.language.locale)
            .task { await session.start() }
            .sheet(isPresented: $session.showAccess) {
                if let url = session.serverURL {
                    AccessSheet(server: url)
                }
            }
    }

    @ViewBuilder private var content: some View {
        switch session.phase {
        case .checking:
            ProgressView().frame(maxWidth: .infinity, maxHeight: .infinity)
        case .signedOut:
            LoginView()
        case .signedIn:
            MainView()
                .overlay(alignment: .top) { GarminBanner() }
        }
    }
}

#if os(iOS)
/// Five tabs (HIG limit); Form and Settings are one tap away from Today.
struct MainView: View {
    @EnvironmentObject private var session: AppSession

    var body: some View {
        TabView(selection: $session.section) {
            NavigationStack {
                TodayView()
                    .toolbar {
                        ToolbarItemGroup(placement: .topBarTrailing) {
                            ForEach([AppSection.form, .settings]) { section in
                                NavigationLink {
                                    section.view
                                } label: {
                                    Label(section.title, systemImage: section.icon)
                                }
                            }
                        }
                    }
            }
            .tabItem { Label(AppSection.today.title, systemImage: AppSection.today.icon) }
            .tag(AppSection.today)

            ForEach([AppSection.training, .health, .goals, .coach]) { section in
                NavigationStack { section.view }
                    .tabItem { Label(section.title, systemImage: section.icon) }
                    .tag(section)
            }
        }
    }
}
#else
struct MainView: View {
    @EnvironmentObject private var session: AppSession

    private var selection: Binding<AppSection?> {
        Binding(get: { session.section }, set: { if let new = $0 { session.section = new } })
    }

    var body: some View {
        NavigationSplitView {
            List(AppSection.allCases, selection: selection) { section in
                Label(section.title, systemImage: section.icon).tag(section)
            }
            .navigationSplitViewColumnWidth(min: 170, ideal: 190)
        } detail: {
            NavigationStack {
                session.section.view
            }
            .id(session.section)
        }
    }
}
#endif

/// What happened on Garmin's side after a save.
private struct GarminBanner: View {
    @EnvironmentObject private var session: AppSession

    var body: some View {
        if let notice = session.garminNotice {
            Label(notice.message, systemImage: notice.status == .error ? "exclamationmark.triangle" : "applewatch")
                .font(.footnote)
                .padding(12)
                .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 14))
                .padding(.horizontal)
                .onTapGesture { session.garminNotice = nil }
                .task(id: notice) {
                    try? await Task.sleep(nanoseconds: 6_000_000_000)
                    if !Task.isCancelled { session.garminNotice = nil }
                }
        }
    }
}
