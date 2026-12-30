import SwiftUI
import WebKit

/// Withings connects through a page of the server that redirects to Withings and needs the session.
/// A system browser session would not have the app's cookie, so it is an in-app web view that gets a copy of it.
struct SettingsWithingsConnect: View {
    @EnvironmentObject private var session: AppSession
    @StateObject private var action = ActionRunner()
    let ready: Bool
    @State private var connected: Bool?
    @State private var connecting = false

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            SettingsConnectionState(text: connected.map(settingsConnected) ?? Fmt.dash, connected: connected == true)
            HStack {
                Button(connected == true ? tr("Połącz ponownie", "Reconnect") : tr("Połącz Withings", "Connect Withings")) {
                    connecting = true
                }
                .buttonStyle(.bordered)
                .disabled(!ready || session.isDemo)
                Spacer()
                if connected == true {
                    Button(tr("Rozłącz", "Disconnect")) {
                        action.run {
                            try await session.api.withingsDisconnect()
                            await load()
                        } then: { session.reloadData() }
                    }
                    .buttonStyle(.borderless)
                    .disabled(action.busy)
                }
            }
            if session.isDemo {
                Text(tr("W trybie demo nie można połączyć Withings.", "Withings cannot be connected in demo mode."))
                    .font(.caption).foregroundStyle(.secondary)
            } else if !ready {
                Text(tr("Najpierw zapisz Client ID i Client Secret.", "Save the Client ID and Client Secret first."))
                    .font(.caption).foregroundStyle(.secondary)
            }
        }
        .task { await load() }
        .sheet(isPresented: $connecting, onDismiss: {
            Task { await load() }
            session.reloadData()
        }) {
            if let server = session.serverURL { SettingsWithingsSheet(server: server) }
        }
        .actionAlert(action)
    }

    private func load() async { connected = (try? await session.api.withingsStatus())?.connected }
}

private struct SettingsWithingsSheet: View {
    @Environment(\.dismiss) private var dismiss
    let server: URL
    @StateObject private var model = SettingsWithingsModel()

    var body: some View {
        VStack(spacing: 0) {
            HStack {
                Button(tr("Zamknij", "Close")) { dismiss() }
                Spacer()
                Text("Withings").font(.headline)
                Spacer()
                Button(tr("Zamknij", "Close")) {}.hidden() // keeps the title centred
            }
            .padding()
            if let error = model.error {
                Text(error).font(.footnote).foregroundStyle(.orange).padding(.horizontal)
            }
            SettingsWebView(webView: model.webView)
        }
        #if os(macOS)
        .frame(width: 520, height: 640)
        #endif
        .task { await model.open(server) { dismiss() } }
    }
}

@MainActor
private final class SettingsWithingsModel: NSObject, ObservableObject, WKNavigationDelegate {
    let webView: WKWebView
    @Published var error: String?
    private var server: URL?
    private var done: (() -> Void)?

    override init() {
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent() // nothing of this profile stays behind
        webView = WKWebView(frame: .zero, configuration: config)
        super.init()
        webView.navigationDelegate = self
    }

    func open(_ server: URL, done: @escaping () -> Void) async {
        guard self.server == nil else { return }
        self.server = server
        self.done = done
        for cookie in HTTPCookieStorage.shared.cookies(for: server) ?? [] {
            await webView.configuration.websiteDataStore.httpCookieStore.setCookie(cookie)
        }
        webView.load(URLRequest(url: server.appendingPathComponent("api/withings/authorize")))
    }

    /// The server's callback ends at /?withings=connected: the web app itself is not needed here.
    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction) async -> WKNavigationActionPolicy {
        guard let url = action.request.url, url.host == server?.host,
              URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems?.contains(where: { $0.name == "withings" }) == true
        else { return .allow }
        done?()
        return .cancel
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        guard (error as NSError).code != NSURLErrorCancelled, (error as NSError).domain != "WebKitErrorDomain" else { return }
        self.error = error.localizedDescription
    }
}

#if os(iOS)
private struct SettingsWebView: UIViewRepresentable {
    let webView: WKWebView
    func makeUIView(context: Context) -> WKWebView { webView }
    func updateUIView(_ view: WKWebView, context: Context) {}
}
#else
private struct SettingsWebView: NSViewRepresentable {
    let webView: WKWebView
    func makeNSView(context: Context) -> WKWebView { webView }
    func updateNSView(_ view: WKWebView, context: Context) {}
}
#endif
