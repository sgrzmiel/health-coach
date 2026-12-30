import SwiftUI
import UniformTypeIdentifiers

struct SettingsKeysLinkCard: View {
    var body: some View {
        Card {
            NavigationLink {
                SettingsKeysScreen()
            } label: {
                HStack {
                    Label(tr("Klucze i połączenia", "Keys & connections"), systemImage: "key").font(.headline)
                    Spacer()
                    Image(systemName: "chevron.right").foregroundStyle(.tertiary)
                }
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
        }
    }
}

/// The profile's own integration keys and the accounts connected with them.
struct SettingsKeysScreen: View {
    var body: some View {
        Screen(tr("Klucze i połączenia", "Keys & connections")) {
            AsyncContent(load: { try await $0.keys() }) { keys, reload in
                SettingsKeyGroups(loaded: keys, reload: reload)
            }
        }
    }
}

private struct SettingsKeyGroups: View {
    @EnvironmentObject private var session: AppSession
    let loaded: KeysData
    let reload: () -> Void
    /// The answer to the last save, newer than `loaded`.
    @State private var saved: KeysData?

    private var data: KeysData { saved ?? loaded }

    private func items(_ group: String) -> [KeyItem] { data.items.filter { $0.group == group } }
    private func ready(_ names: String...) -> Bool { names.allSatisfy { name in data.items.contains { $0.key == name && $0.set } } }

    var body: some View {
        Group {
            Card("Garmin") {
                rows("garmin")
                Divider()
                SettingsGarminConnect(ready: ready("GARMIN_EMAIL", "GARMIN_PASSWORD"))
            }
            Card("Fitatu") {
                rows("fitatu")
                Divider()
                SettingsFitatuConnect(ready: ready("FITATU_EMAIL", "FITATU_PASSWORD"))
            }
            Card("Withings") {
                Text(tr("Adres przekierowania do zarejestrowania:", "Redirect URI to register:"))
                    .font(.footnote).foregroundStyle(.secondary)
                Text("\(server)/api/withings/callback").font(.footnote.monospaced()).textSelection(.enabled)
                rows("withings")
                Divider()
                SettingsWithingsConnect(ready: ready("WITHINGS_CLIENT_ID", "WITHINGS_CLIENT_SECRET"))
            }
            Card(tr("Modele AI", "AI models")) {
                rows("ai")
            }
            if data.owner {
                Card(tr("Logowanie (tylko właściciel)", "Sign-in (owner only)")) {
                    Text(tr("Adresy przekierowań do zarejestrowania:", "Redirect URIs to register:"))
                        .font(.footnote).foregroundStyle(.secondary)
                    ForEach(AuthProvider.allCases, id: \.self) { provider in
                        Text(redirect(provider)).font(.footnote.monospaced()).textSelection(.enabled)
                    }
                    rows("login")
                }
            }
        }
        .onChange(of: loaded) { saved = nil }
    }

    private var server: String {
        session.isDemo ? "https://coach.example.com" : (session.serverURL?.absoluteString ?? "")
    }

    private func redirect(_ provider: AuthProvider) -> String { "\(server)/api/auth/\(provider.rawValue)/callback" }

    private func rows(_ group: String) -> some View {
        ForEach(items(group)) { item in
            SettingsKeyRow(item: item) { value in
                saved = try await session.api.saveKeys([item.key: value])
            }
        }
    }
}

private func settingsKeyLabel(_ key: String) -> String {
    switch key {
    case "ANTHROPIC_API_KEY": return tr("Klucz Anthropic (Claude)", "Anthropic (Claude) key")
    case "DEEPSEEK_API_KEY": return tr("Klucz DeepSeek", "DeepSeek key")
    case "GARMIN_EMAIL": return tr("E-mail Garmin", "Garmin e-mail")
    case "GARMIN_PASSWORD": return tr("Hasło Garmin", "Garmin password")
    case "FITATU_EMAIL": return tr("E-mail Fitatu", "Fitatu e-mail")
    case "FITATU_PASSWORD": return tr("Hasło Fitatu", "Fitatu password")
    case "WITHINGS_CLIENT_ID": return "Withings Client ID"
    case "WITHINGS_CLIENT_SECRET": return "Withings Client Secret"
    case "GOOGLE_CLIENT_ID": return "Google Client ID"
    case "GOOGLE_CLIENT_SECRET": return "Google Client Secret"
    case "APPLE_CLIENT_ID": return "Apple Client ID (Services ID)"
    case "APPLE_TEAM_ID": return "Apple Team ID"
    case "APPLE_KEY_ID": return "Apple Key ID"
    case "APPLE_PRIVATE_KEY": return tr("Klucz prywatny Apple (.p8)", "Apple private key (.p8)")
    case "ALLOWED_EMAILS": return tr("Dozwolone adresy e-mail (po przecinku)", "Allowed e-mail addresses (comma separated)")
    default: return key
    }
}

/// One key: status, a field for a new value, save and clear. A secret is never shown.
private struct SettingsKeyRow: View {
    let item: KeyItem
    let save: (String) async throws -> Void
    @EnvironmentObject private var session: AppSession
    @StateObject private var action = ActionRunner()
    @State private var text = ""
    @State private var confirmClear = false
    @State private var importing = false

    private var multiline: Bool { item.key == "APPLE_PRIVATE_KEY" }
    private var value: String { text.trimmingCharacters(in: .whitespacesAndNewlines) }
    private var changed: Bool { !value.isEmpty && (item.secret || value != item.value) }

    private var status: String {
        guard item.set else { return tr("brak", "not set") }
        guard item.secret else { return "" }
        return tr("ustawiony", "set") + (item.preview.map { " …\($0)" } ?? "")
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack(alignment: .firstTextBaseline) {
                Text(settingsKeyLabel(item.key)).font(.subheadline)
                Spacer(minLength: 8)
                Text(status).font(.caption).foregroundStyle(.secondary)
            }
            if multiline { keyFile } else { field }
            if changed || item.set {
                HStack {
                    if changed {
                        Button(tr("Zapisz", "Save")) { send(value) }.buttonStyle(.bordered)
                    }
                    Spacer()
                    if item.set {
                        Button(tr("Wyczyść", "Clear")) { confirmClear = true }
                            .buttonStyle(.borderless)
                            .confirmationDialog(tr("Usunąć zapisaną wartość?", "Remove the saved value?"),
                                                isPresented: $confirmClear, titleVisibility: .visible) {
                                Button(tr("Wyczyść", "Clear"), role: .destructive) { send("") }
                            }
                    }
                }
                .disabled(action.busy)
            }
        }
        .onAppear { text = item.secret ? "" : item.value ?? "" }
        .onChange(of: item) { text = item.secret ? "" : item.value ?? "" }
        .actionAlert(action)
    }

    @ViewBuilder private var field: some View {
        Group {
            if item.secret {
                SecureField(settingsKeyLabel(item.key), text: $text,
                            prompt: Text(item.set ? tr("Nowa wartość", "New value") : ""))
            } else {
                TextField(settingsKeyLabel(item.key), text: $text, prompt: Text(""))
                    #if os(iOS)
                    .textInputAutocapitalization(.never)
                    #endif
            }
        }
        .labelsHidden()
        .textFieldStyle(.roundedBorder)
        .autocorrectionDisabled()
    }

    /// A secure field would drop the line breaks of a .p8 key, so it is pasted or read from the file, unseen.
    private var keyFile: some View {
        HStack {
            Button(tr("Wklej", "Paste")) {
                #if os(iOS)
                text = UIPasteboard.general.string ?? ""
                #else
                text = NSPasteboard.general.string(forType: .string) ?? ""
                #endif
            }
            Button(tr("Wybierz plik .p8", "Choose .p8 file")) { importing = true }
            if !value.isEmpty { Image(systemName: "checkmark").foregroundStyle(.green) }
        }
        .buttonStyle(.bordered)
        .fileImporter(isPresented: $importing, allowedContentTypes: [.data]) { result in
            guard case .success(let url) = result else { return }
            let access = url.startAccessingSecurityScopedResource()
            defer { if access { url.stopAccessingSecurityScopedResource() } }
            text = (try? String(contentsOf: url, encoding: .utf8)) ?? ""
        }
    }

    private func send(_ new: String) {
        action.run { try await save(new) } then: {
            text = item.secret ? "" : new
            session.reloadData()
        }
    }
}
