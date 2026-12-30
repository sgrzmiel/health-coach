import AuthenticationServices
import SwiftUI

struct LoginView: View {
    @EnvironmentObject private var session: AppSession
    @Environment(\.webAuthenticationSession) private var web
    @State private var password = ""

    var body: some View {
        Form {
            Section {
                VStack(spacing: 8) {
                    Image(systemName: "figure.strengthtraining.traditional")
                        .font(.system(size: 48))
                        .foregroundStyle(.tint)
                    Text("Forma").font(.largeTitle.bold())
                    Text(tr("Trening, zdrowie i spokojny deficyt.", "Training, health and a calm deficit."))
                        .font(.subheadline)
                        .foregroundStyle(.secondary)
                }
                .frame(maxWidth: .infinity)
            }
            Section(tr("Serwer", "Server")) {
                TextField("https://coach.example.com", text: $session.serverText)
                    .urlInput()
                    .labelsHidden()
                    .onSubmit(connect)
                Button(action: connect) {
                    HStack {
                        Text(tr("Połącz", "Connect"))
                        if session.busy { Spacer(); ProgressView().controlSize(.small) }
                    }
                }
                .disabled(session.serverText.isEmpty || session.busy)
            }
            if let auth = session.serverAuth, !auth.authProviders.isEmpty {
                Section {
                    ForEach(auth.authProviders, id: \.self) { provider in
                        Button { signIn(provider) } label: {
                            Label(tr("Zaloguj przez \(provider.name)", "Sign in with \(provider.name)"),
                                  systemImage: provider == .apple ? "apple.logo" : "person.crop.circle")
                        }
                        .disabled(session.busy)
                    }
                }
            }
            if session.serverAuth?.allowsPassword == true {
                Section(tr("Hasło", "Password")) {
                    SecureField(tr("Hasło", "Password"), text: $password)
                        .textContentType(.password)
                        .labelsHidden()
                        .onSubmit(signIn)
                    Toggle(tr("Zapamiętaj hasło w pęku kluczy", "Remember password in Keychain"), isOn: $session.rememberPassword)
                    Button(tr("Zaloguj", "Sign in"), action: signIn)
                        .disabled(password.isEmpty || session.busy)
                }
            }
            if let error = session.loginError {
                Section { Text(error).foregroundStyle(.secondary) }
            }
            Section {
                Button(tr("Tryb demo (przykładowe dane)", "Demo mode (sample data)")) { session.startDemo() }
                LanguagePicker()
            }
        }
        .formStyle(.grouped)
        .frame(maxWidth: 520)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .task { await session.refreshAuth() }
    }

    private func connect() {
        guard !session.serverText.isEmpty, !session.busy else { return }
        Task { await session.connect() }
    }

    private func signIn() {
        guard !password.isEmpty, !session.busy else { return }
        Task { await session.signIn(password: password) }
    }

    private func signIn(_ provider: AuthProvider) {
        Task {
            await session.signIn(with: provider) { url in
                do {
                    // Ephemeral: no account stays signed in to the browser for the next profile.
                    return try await web.authenticate(using: url, callbackURLScheme: PKCE.scheme,
                                                      preferredBrowserSession: .ephemeral)
                } catch ASWebAuthenticationSessionError.canceledLogin {
                    return nil
                }
            }
        }
    }
}
