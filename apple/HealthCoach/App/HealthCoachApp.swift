import SwiftUI

@main
struct HealthCoachApp: App {
    @StateObject private var session = AppSession()

    var body: some Scene {
        WindowGroup {
            RootView()
                .environmentObject(session)
                #if os(macOS)
                .frame(minWidth: 760, minHeight: 540)
                #endif
        }
        .commands {
            CommandGroup(after: .toolbar) {
                Button(tr("Odśwież", "Refresh")) { session.reloadData() }
                    .keyboardShortcut("r")
            }
        }
    }
}
