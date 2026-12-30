import SwiftUI

/// App-wide state: which data source is used and whether the user is signed in.
@MainActor
final class AppSession: ObservableObject {
    enum Phase { case checking, signedOut, signedIn }

    @Published private(set) var phase: Phase = .checking
    @Published private(set) var isDemo = false
    /// What the server at `authServer` last said about signing in.
    @Published private(set) var auth: AuthStatus?
    @Published private(set) var authServer: String?
    @Published var serverText: String
    @Published var rememberPassword: Bool
    @Published var loginError: String?
    @Published private(set) var busy = false
    @Published var garminNotice: GarminPush?
    /// The section the shell shows.
    @Published var section: AppSection = .today
    /// Bumped to make every `AsyncContent` load again.
    @Published private(set) var dataVersion = 0
    @Published var language: AppLanguage {
        didSet {
            AppLanguage.current = language
            reloadData()
        }
    }

    private(set) var api: APIClient
    private(set) var serverURL: URL?
    private var relogin = false
    private var lastRelogin = Date.distantPast

    private static let serverKey = "serverURL"
    private static let rememberKey = "rememberPassword"
    /// Server and e-mail of whoever the local drafts belong to.
    private static let profileKey = "lastProfile"
    /// Empty on purpose: the repository is public, so the owner types the address once.
    static let defaultServer = ""

    init() {
        let defaults = UserDefaults.standard
        serverText = defaults.string(forKey: Self.serverKey) ?? Self.defaultServer
        rememberPassword = defaults.object(forKey: Self.rememberKey) as? Bool ?? true
        language = AppLanguage.current
        api = APIClient(source: DemoDataSource())
    }

    func reloadData() { dataVersion += 1 }

    /// Called once when the UI appears. Contacts a server only if the user signed in to it before.
    func start() async {
        guard phase == .checking else { return }
        if ProcessInfo.processInfo.arguments.contains("-demo") {
            startDemo()
        } else if UserDefaults.standard.string(forKey: Self.serverKey) != nil {
            await connect()
        } else {
            phase = .signedOut
        }
    }

    func startDemo() {
        api = APIClient(source: DemoDataSource())
        isDemo = true
        auth = nil
        authServer = nil
        loginError = nil
        section = .today
        activateDrafts()
        phase = .signedIn
        reloadData()
    }

    /// Demo and real drafts are kept apart.
    private func activateDrafts() {
        CoachOutbox.shared.activate(demo: isDemo)
        TrainingDraftStore.shared.activate(demo: isDemo)
    }

    /// Forgets unsent input. The workout being logged survives an expired session.
    private func clearDrafts(keepWorkout: Bool) {
        activateDrafts()
        CoachOutbox.shared.reset()
        CoachOutbox.shared.draft = ""
        guard !keepWorkout else { return }
        TrainingDraftStore.shared.draft = nil
        UserDefaults.standard.removeObject(forKey: TrainingFocusStore.key)
        UserDefaults.standard.removeObject(forKey: "trainingSection")
    }

    private func useServer() -> Bool {
        guard let url = HTTPDataSource.normalize(serverText) else {
            loginError = tr("Nieprawidłowy adres serwera.", "Invalid server address.")
            phase = .signedOut
            return false
        }
        serverURL = url
        serverText = url.absoluteString
        isDemo = false
        api = APIClient(
            source: HTTPDataSource(baseURL: url),
            onAuthFailure: { [weak self] error in Task { @MainActor in await self?.authFailed(error) } },
            onGarmin: { [weak self] push in Task { @MainActor in self?.garminNotice = push } }
        )
        return true
    }

    /// The status of the server whose address is in the field, nil after the address was edited.
    var serverAuth: AuthStatus? {
        HTTPDataSource.normalize(serverText)?.absoluteString == authServer ? auth : nil
    }

    private func loadAuth() async throws -> AuthStatus {
        let status = try await api.authStatus()
        auth = status
        authServer = serverURL?.absoluteString
        UserDefaults.standard.set(serverText, forKey: Self.serverKey)
        return status
    }

    /// Checks the session, logging in with the remembered password if needed.
    func connect() async {
        guard useServer(), let server = serverURL else { return }
        busy = true
        loginError = nil
        defer { busy = false }
        do {
            let status = try await loadAuth()
            if status.authenticated {
                signedIn()
            } else if status.allowsPassword, let password = PasswordStore.load(server: server.absoluteString) {
                try await api.login(password: password)
                signedIn()
            } else {
                phase = .signedOut
            }
        } catch {
            fail(error)
        }
    }

    /// Updates the sign-in options on the login screen (the owner may have just configured a provider).
    func refreshAuth() async {
        guard phase == .signedOut, !busy, HTTPDataSource.normalize(serverText) != nil,
              UserDefaults.standard.string(forKey: Self.serverKey) == serverText, useServer() else { return }
        if let status = try? await api.authStatus() {
            auth = status
            authServer = serverURL?.absoluteString
        }
    }

    func signIn(password: String) async {
        guard useServer(), let server = serverURL else { return }
        busy = true
        loginError = nil
        defer { busy = false }
        do {
            try await api.login(password: password)
            UserDefaults.standard.set(rememberPassword, forKey: Self.rememberKey)
            if rememberPassword {
                PasswordStore.save(password, server: server.absoluteString)
            } else {
                PasswordStore.delete(server: server.absoluteString)
            }
            _ = try await loadAuth()
            signedIn()
        } catch {
            fail(error)
        }
    }

    /// OAuth sign-in. `authenticate` shows the browser and returns the healthcoach:// callback, nil if the user closed it.
    func signIn(with provider: AuthProvider, authenticate: (URL) async throws -> URL?) async {
        guard !busy, useServer(), let server = serverURL else { return }
        busy = true
        loginError = nil
        defer { busy = false }
        do {
            let pkce = PKCE()
            let request = APIRequest("GET", "/api/auth/\(provider.rawValue)/start",
                                     query: [("next", "app"), ("challenge", pkce.challenge)])
            guard let url = HTTPDataSource(baseURL: server).url(for: request),
                  let callback = try await authenticate(url) else { return }
            try await api.exchange(code: PKCE.code(from: callback), verifier: pkce.verifier)
            guard try await loadAuth().authenticated else { throw AuthCallbackError.failed }
            // The account replaces whatever password this device remembered for the server.
            PasswordStore.delete(server: server.absoluteString)
            signedIn()
        } catch {
            fail(error)
        }
    }

    private func signedIn() {
        UserDefaults.standard.set(serverText, forKey: Self.serverKey)
        activateDrafts()
        enterProfile()
        phase = .signedIn
        reloadData()
    }

    /// Another account or server must not see the drafts left by the previous one.
    private func enterProfile() {
        let profile = "\(serverURL?.absoluteString ?? "")|\(auth?.email?.lowercased() ?? "")"
        if let previous = UserDefaults.standard.string(forKey: Self.profileKey), previous != profile {
            clearDrafts(keepWorkout: false)
        }
        UserDefaults.standard.set(profile, forKey: Self.profileKey)
    }

    private func fail(_ error: Error) {
        phase = .signedOut
        switch error {
        case APIError.server(let status, _) where status == 401:
            if let server = serverURL { PasswordStore.delete(server: server.absoluteString) }
            loginError = tr("Nieprawidłowe hasło", "Wrong password")
        default:
            loginError = error.localizedDescription
        }
    }

    private func authFailed(_ error: APIError) async {
        guard !isDemo, phase == .signedIn else { return }
        guard !relogin, let server = serverURL else { return }
        // Requests still refused right after a successful login: the cookie does not stick, do not loop.
        guard let password = PasswordStore.load(server: server.absoluteString),
              Date().timeIntervalSince(lastRelogin) > 30 else {
            expire()
            return
        }
        relogin = true
        defer { relogin = false }
        do {
            try await api.login(password: password)
            lastRelogin = Date()
            reloadData()
        } catch APIError.offline {
            // the screens show it; the next request tries again
        } catch {
            clearDrafts(keepWorkout: true)
            fail(error)
        }
    }

    /// The session ran out and cannot be renewed silently.
    private func expire() {
        clearDrafts(keepWorkout: true)
        garminNotice = nil
        phase = .signedOut
    }

    func signOut() async {
        clearDrafts(keepWorkout: false)
        let wasDemo = isDemo
        // Leave the signed-in screens first, so that answers to the logout cannot bring them back.
        phase = .signedOut
        isDemo = false
        loginError = nil
        garminNotice = nil
        section = .today
        guard !wasDemo else { return }
        auth?.authenticated = false
        auth?.email = nil
        busy = true
        defer { busy = false }
        try? await api.logout()
        if let server = serverURL {
            PasswordStore.delete(server: server.absoluteString)
            let cookies = HTTPCookieStorage.shared
            for cookie in cookies.cookies(for: server) ?? [] { cookies.deleteCookie(cookie) }
        }
    }
}
