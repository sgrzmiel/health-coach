import SwiftUI
import WebKit

/// Cloudflare Access sign-in (email code) in a web view. Its cookies are copied to the cookie
/// storage URLSession uses, after which API calls pass the gate.
struct AccessSheet: View {
    @EnvironmentObject private var session: AppSession
    @Environment(\.dismiss) private var dismiss
    let server: URL
    @StateObject private var model = AccessModel()

    var body: some View {
        VStack(spacing: 0) {
            HStack {
                Button(tr("Anuluj", "Cancel")) { dismiss() }
                Spacer()
                Text("Cloudflare Access").font(.headline)
                Spacer()
                Button(tr("Gotowe", "Done")) { model.finish() }
            }
            .padding()
            AccessWebView(model: model)
        }
        #if os(macOS)
        .frame(width: 520, height: 640)
        #endif
        .onAppear {
            model.open(server) { Task { await session.accessFinished() } }
        }
    }
}

@MainActor
final class AccessModel: NSObject, ObservableObject, WKNavigationDelegate {
    let webView = WKWebView(frame: .zero)
    private var server: URL?
    private var completion: (() -> Void)?

    func open(_ server: URL, completion: @escaping () -> Void) {
        guard self.server == nil else { return }
        self.server = server
        self.completion = completion
        webView.navigationDelegate = self
        // A small protected JSON endpoint: Access sends the browser to its login and back.
        webView.load(URLRequest(url: server.appendingPathComponent("api/auth/status")))
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        Task {
            guard let host = server?.host, webView.url?.host == host else { return }
            let cookies = await cookies()
            if cookies.contains(where: { $0.name == "CF_Authorization" && Self.belongs($0, to: host) }) { finish() }
        }
    }

    private func cookies() async -> [HTTPCookie] {
        await withCheckedContinuation { continuation in
            webView.configuration.websiteDataStore.httpCookieStore.getAllCookies { continuation.resume(returning: $0) }
        }
    }

    /// Whether a browser would send this cookie to `host`.
    static func belongs(_ cookie: HTTPCookie, to host: String) -> Bool {
        let domain = cookie.domain.lowercased()
        let host = host.lowercased()
        guard domain.hasPrefix(".") else { return host == domain }
        return host == domain.dropFirst() || host.hasSuffix(domain)
    }

    /// Removes the sign-in of `host` (and of the Access team domain) from the web view and URLSession,
    /// so that after signing out nothing gets in without signing in again.
    static func forget(_ host: String) async {
        func ours(_ cookie: HTTPCookie) -> Bool {
            belongs(cookie, to: host) || cookie.domain.hasSuffix(".cloudflareaccess.com")
        }
        let shared = HTTPCookieStorage.shared
        for cookie in shared.cookies ?? [] where ours(cookie) { shared.deleteCookie(cookie) }
        let store = WKWebsiteDataStore.default().httpCookieStore
        for cookie in await store.allCookies() where ours(cookie) { await store.deleteCookie(cookie) }
    }

    /// Copies the server's cookies (URLSession talks to nothing else) and closes the sheet.
    func finish() {
        Task {
            guard let host = server?.host else { return }
            let all = await cookies()
            // Taken only now: a second call (auto and button at once) must not complete twice.
            guard let done = completion else { return }
            completion = nil
            for cookie in all where Self.belongs(cookie, to: host) {
                HTTPCookieStorage.shared.setCookie(cookie)
            }
            done()
        }
    }
}

#if os(iOS)
private struct AccessWebView: UIViewRepresentable {
    let model: AccessModel
    func makeUIView(context: Context) -> WKWebView { model.webView }
    func updateUIView(_ view: WKWebView, context: Context) {}
}
#else
private struct AccessWebView: NSViewRepresentable {
    let model: AccessModel
    func makeNSView(context: Context) -> WKWebView { model.webView }
    func updateNSView(_ view: WKWebView, context: Context) {}
}
#endif
