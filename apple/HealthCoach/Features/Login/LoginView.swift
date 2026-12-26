import SwiftUI

struct LoginView: View {
    @EnvironmentObject private var session: AppSession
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
                SecureField(tr("Hasło", "Password"), text: $password)
                    .textContentType(.password)
                    .onSubmit(signIn)
                Toggle(tr("Zapamiętaj hasło w pęku kluczy", "Remember password in Keychain"), isOn: $session.rememberPassword)
            }
            if let error = session.loginError {
                Section { Text(error).foregroundStyle(.secondary) }
            }
            Section {
                Button(action: signIn) {
                    HStack {
                        Text(tr("Zaloguj", "Sign in"))
                        if session.busy { Spacer(); ProgressView().controlSize(.small) }
                    }
                }
                .disabled(password.isEmpty || session.busy)
                // No password needed: open server, or a still valid session.
                Button(tr("Połącz bez hasła", "Connect without password")) { Task { await session.connect() } }
                    .disabled(session.busy)
                Button(tr("Zaloguj przez Cloudflare Access", "Sign in with Cloudflare Access")) {
                    Task {
                        await session.connect()
                        if session.phase == .signedOut && session.serverURL != nil { session.showAccess = true }
                    }
                }
                .disabled(session.busy)
            }
            Section {
                Button(tr("Tryb demo (przykładowe dane)", "Demo mode (sample data)")) { session.startDemo() }
                LanguagePicker()
            }
        }
        .formStyle(.grouped)
        .frame(maxWidth: 520)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }

    private func signIn() {
        guard !password.isEmpty, !session.busy else { return }
        Task { await session.signIn(password: password) }
    }
}
