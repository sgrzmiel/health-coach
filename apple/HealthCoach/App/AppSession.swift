import SwiftUI

/// App-wide state: which data source is used and whether the user is signed in.
@MainActor
final class AppSession: ObservableObject {
    enum Phase { case checking, signedOut, signedIn }

    @Published private(set) var phase: Phase = .checking
    @Published private(set) var isDemo = false
    /// false when the server has no APP_PASSWORD (or in demo mode).
    @Published private(set) var passwordMode = false
    @Published var serverText: String
    @Published var rememberPassword: Bool
    @Published var showAccess = false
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
    /// Set after the Access sheet closed, so a still-blocked server does not reopen it in a loop.
    private var accessJustCompleted = false
    private var lastRelogin = Date.distantPast

    private static let serverKey = "serverURL"
    private static let rememberKey = "rememberPassword"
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
        passwordMode = false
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
        if !keepWorkout { TrainingDraftStore.shared.draft = nil }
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

    /// Checks the session, logging in with the remembered password if needed.
    func connect() async {
        guard useServer(), let server = serverURL else { return }
        busy = true
        loginError = nil
        defer { busy = false }
        do {
            let status = try await api.authStatus()
            passwordMode = status.mode == "password"
            if status.authenticated {
                signedIn()
            } else if let password = PasswordStore.load(server: server.absoluteString) {
                try await api.login(password: password)
                signedIn()
            } else {
                accessJustCompleted = false
                phase = .signedOut
            }
        } catch {
            fail(error)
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
            passwordMode = true
            signedIn()
        } catch {
            fail(error)
        }
    }

    private func signedIn() {
        UserDefaults.standard.set(serverText, forKey: Self.serverKey)
        accessJustCompleted = false
        activateDrafts()
        phase = .signedIn
        reloadData()
    }

    private func fail(_ error: Error) {
        phase = .signedOut
        switch error {
        case APIError.accessRequired:
            loginError = error.localizedDescription
            if !accessJustCompleted { showAccess = true }
        case APIError.server(let status, _) where status == 401:
            if let server = serverURL { PasswordStore.delete(server: server.absoluteString) }
            loginError = tr("Nieprawidłowe hasło", "Wrong password")
        default:
            loginError = error.localizedDescription
        }
    }

    /// The Access sheet copied its cookies; try again.
    func accessFinished() async {
        showAccess = false
        accessJustCompleted = true
        await connect()
    }

    private func authFailed(_ error: APIError) async {
        guard !isDemo, phase == .signedIn else { return }
        if error == .accessRequired {
            showAccess = true
            return
        }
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
        // Leave the signed-in screens first, so that answers to the logout cannot bring up a sign-in sheet.
        phase = .signedOut
        isDemo = false
        loginError = nil
        showAccess = false
        garminNotice = nil
        section = .today
        guard !wasDemo else { return }
        busy = true
        defer { busy = false }
        try? await api.logout()
        if let server = serverURL {
            PasswordStore.delete(server: server.absoluteString)
            if let host = server.host { await AccessModel.forget(host) }
        }
        UserDefaults.standard.removeObject(forKey: Self.serverKey)
    }
}
