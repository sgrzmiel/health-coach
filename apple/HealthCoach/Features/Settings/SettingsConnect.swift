import SwiftUI

struct SettingsConnectionState: View {
    let text: String
    let connected: Bool
    var body: some View {
        Label(text, systemImage: connected ? "checkmark.circle" : "circle.dashed")
            .font(.subheadline)
            .foregroundStyle(connected ? Color.green : Color.secondary)
    }
}

func settingsConnected(_ connected: Bool) -> String {
    connected ? tr("Połączone", "Connected") : tr("niepołączone", "not connected")
}

struct SettingsGarminConnect: View {
    @EnvironmentObject private var session: AppSession
    @StateObject private var action = ActionRunner()
    /// Both keys are saved.
    let ready: Bool
    @State private var status: GarminStatus?
    @State private var code = ""

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            SettingsConnectionState(text: status?.status == "in_progress" ? tr("Logowanie w toku", "Signing in")
                                        : settingsConnected(status?.connected == true),
                                    connected: status?.connected == true)
            if status?.status == "mfa_pending" {
                TextField(tr("Kod z e-maila lub SMS (MFA)", "Code from e-mail or SMS (MFA)"), text: $code)
                    .textFieldStyle(.roundedBorder)
                    .textContentType(.oneTimeCode)
                    #if os(iOS)
                    .keyboardType(.numberPad)
                    #endif
                Button(tr("Potwierdź kod", "Confirm code")) {
                    let value = code.trimmingCharacters(in: .whitespacesAndNewlines)
                    run { try await session.api.garminMFA(code: value) }
                }
                .buttonStyle(.borderedProminent)
                .disabled(code.isEmpty || action.busy)
            }
            if status?.status == "in_progress" {
                Button(tr("Sprawdź stan", "Check status")) { run { try await session.api.garminStatus() } }
                    .disabled(action.busy)
            }
            if status?.status == "error", let error = status?.error {
                Text(error).font(.footnote).foregroundStyle(.orange)
            }
            Button {
                run { try await session.api.garminLogin() }
            } label: {
                HStack(spacing: 8) {
                    if action.busy { ProgressView().controlSize(.small) }
                    Text(status?.connected == true ? tr("Połącz ponownie", "Reconnect") : tr("Połącz Garmin", "Connect Garmin"))
                }
            }
            .buttonStyle(.bordered)
            .disabled(!ready || action.busy)
            if !ready {
                Text(tr("Najpierw zapisz e-mail i hasło.", "Save the e-mail and password first."))
                    .font(.caption).foregroundStyle(.secondary)
            }
        }
        .task { status = try? await session.api.garminStatus() }
        .actionAlert(action)
    }

    private func run(_ work: @escaping () async throws -> GarminStatus) {
        action.run {
            status = try await work()
            code = ""
        } then: {
            if status?.connected == true { session.reloadData() }
        }
    }
}

struct SettingsFitatuConnect: View {
    @EnvironmentObject private var session: AppSession
    @StateObject private var action = ActionRunner()
    let ready: Bool
    @State private var connected: Bool?

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            SettingsConnectionState(text: connected.map(settingsConnected) ?? Fmt.dash, connected: connected == true)
            HStack {
                Button(connected == true ? tr("Połącz ponownie", "Reconnect") : tr("Połącz Fitatu", "Connect Fitatu")) {
                    run { try await session.api.fitatuLogin() }
                }
                .buttonStyle(.bordered)
                .disabled(!ready || action.busy)
                if action.busy { ProgressView().controlSize(.small) }
                Spacer()
                if connected == true {
                    Button(tr("Rozłącz", "Disconnect")) { run { try await session.api.fitatuDisconnect() } }
                        .buttonStyle(.borderless)
                        .disabled(action.busy)
                }
            }
            if !ready {
                Text(tr("Najpierw zapisz e-mail i hasło.", "Save the e-mail and password first."))
                    .font(.caption).foregroundStyle(.secondary)
            }
        }
        .task { await load() }
        .actionAlert(action)
    }

    private func load() async { connected = (try? await session.api.fitatuStatus())?.connected }

    private func run(_ work: @escaping () async throws -> Void) {
        action.run {
            try await work()
            await load()
        } then: { session.reloadData() }
    }
}
