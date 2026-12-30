import SwiftUI

struct SettingsView: View {
    var body: some View {
        Screen(AppSection.settings.title) {
            SettingsProfileCard()
            SettingsKeysLinkCard()
            AsyncContent(load: { try await $0.goals() }) { goals, _ in
                SettingsModeCard(mode: goals.mode)
                SettingsParametersCard(goals: goals)
            }
            AsyncContent(load: { try await $0.today().freshness }) { freshness, _ in
                SettingsSourcesCard(freshness: freshness)
            }
            AsyncContent(load: { try await $0.pushSettings() }) { push, _ in
                SettingsPushCard(auto: push.auto)
            }
            AsyncContent(load: { try await $0.settings() }) { settings, _ in
                SettingsModelCard(llm: settings.llm)
            }
            AsyncContent(load: { try await $0.memory() }) { items, _ in
                SettingsMemoryCard(items: items)
            }
            Card("Język / Language") {
                LanguagePicker().labelsHidden().pickerStyle(.segmented)
            }
        }
    }
}

private struct SettingsProfileCard: View {
    @EnvironmentObject private var session: AppSession
    @State private var confirmSignOut = false

    private var account: String {
        if session.isDemo { return tr("Tryb demo", "Demo mode") }
        if let email = session.auth?.email { return email }
        return session.auth?.mode == "open" ? tr("Bez logowania", "No sign-in") : tr("Zalogowano hasłem", "Signed in with password")
    }

    var body: some View {
        Card(tr("Profil", "Profile")) {
            Text(account).textSelection(.enabled)
            if !session.isDemo {
                Text(session.serverText).font(.footnote).foregroundStyle(.secondary)
            }
            Button(session.isDemo ? tr("Zakończ demo", "Leave demo") : tr("Wyloguj", "Sign out")) {
                if !session.isDemo && TrainingDraftStore.shared.hasDraft(demo: false) {
                    confirmSignOut = true
                } else {
                    Task { await session.signOut() }
                }
            }
            .confirmationDialog(tr("Wylogować? Niezapisany trening przepadnie.", "Sign out? The unsaved workout will be lost."),
                                isPresented: $confirmSignOut, titleVisibility: .visible) {
                Button(tr("Wyloguj", "Sign out"), role: .destructive) { Task { await session.signOut() } }
            }
        }
    }
}

private struct SettingsModeCard: View {
    @EnvironmentObject private var session: AppSession
    @StateObject private var action = ActionRunner()
    let mode: Mode

    private var hint: String {
        switch mode {
        case .normal: return tr("Budżet z deficytem i zwykłe zalecenia.", "A deficit budget and the usual advice.")
        case .sick: return tr("Bez deficytu, bez mocnych treningów.", "No deficit, no hard training.")
        case .travel: return tr("Bez deficytu; brak wagi to nic złego.", "No deficit; missing weigh-ins are fine.")
        case .break: return tr("Utrzymanie. Wrócisz, kiedy zechcesz.", "Maintenance. Come back when you like.")
        case .unknown: return ""
        }
    }

    var body: some View {
        Card(tr("Tryb", "Mode")) {
            Picker(tr("Tryb", "Mode"), selection: Binding(get: { mode }, set: { new in
                action.run { try await session.api.saveGoals(GoalsPatch(mode: new)) } then: { session.reloadData() }
            })) {
                ForEach([Mode.normal, .sick, .travel, .break], id: \.self) { Text($0.name).tag($0) }
            }
            .pickerStyle(.segmented)
            .labelsHidden()
            .disabled(action.busy)
            Text(hint).font(.footnote).foregroundStyle(.secondary)
        }
        .actionAlert(action)
    }
}

private struct SettingsParametersCard: View {
    @EnvironmentObject private var session: AppSession
    @StateObject private var action = ActionRunner()
    let goals: Goals

    @State private var deficit = ""
    @State private var protein = ""
    @State private var height = ""
    @State private var birthYear = ""
    @State private var saved = false
    @State private var problem: String?

    var body: some View {
        Card(tr("Parametry", "Parameters")) {
            SectionLink(.goals) { Text(AppSection.goals.title) }
        } content: {
            field(tr("Deficyt (kcal/dzień)", "Deficit (kcal/day)"), $deficit)
            field(tr("Białko (g/dzień)", "Protein (g/day)"), $protein)
            field(tr("Wzrost (cm)", "Height (cm)"), $height)
            field(tr("Rok urodzenia", "Birth year"), $birthYear)
            if let problem { Text(problem).font(.footnote).foregroundStyle(.orange) }
            Button(saved ? tr("Zapisane", "Saved") : tr("Zapisz", "Save"), action: save)
                .buttonStyle(.borderedProminent)
                .disabled(action.busy)
            Text(tr("Wagę docelową i termin ustawisz w zakładce Cele.", "Set your goal weight and date under Goals."))
                .font(.caption).foregroundStyle(.secondary)
        }
        .onAppear(perform: fill)
        .onChange(of: goals) { fill() }
        .actionAlert(action)
    }

    private func field(_ label: String, _ text: Binding<String>) -> some View {
        HStack {
            Text(label)
            Spacer(minLength: 8)
            TextField(label, text: Binding(get: { text.wrappedValue }, set: { new in
                if new != text.wrappedValue { saved = false }
                text.wrappedValue = new
            }))
            .labelsHidden()
            .multilineTextAlignment(.trailing)
            .textFieldStyle(.roundedBorder)
            .frame(width: 100)
            .decimalInput()
        }
    }

    private func fill() {
        deficit = Fmt.input(goals.deficit_kcal)
        protein = Fmt.input(goals.protein_target_g)
        height = Fmt.input(goals.height_cm)
        birthYear = Fmt.input(goals.birth_year.map(Double.init))
    }

    private func save() {
        saved = false
        problem = nil
        func read(_ text: String, _ label: String, _ range: ClosedRange<Double>) -> Double? {
            if let n = Fmt.parse(text), range.contains(n) { return n }
            if problem == nil {
                let low = Int(range.lowerBound), high = Int(range.upperBound)
                problem = tr("\(label): podaj wartość od \(low) do \(high).", "\(label): enter a value from \(low) to \(high).")
            }
            return nil
        }
        let d = read(deficit, tr("Deficyt", "Deficit"), 0...1000)
        let p = read(protein, tr("Białko", "Protein"), 40...300)
        let h = read(height, tr("Wzrost", "Height"), 120...230)
        let y = read(birthYear, tr("Rok urodzenia", "Birth year"), 1920...2015)
        guard let d, let p, let h, let y else { return }
        let patch = GoalsPatch(deficit_kcal: d, protein_target_g: p, height_cm: h, birth_year: Int(y))
        action.run { try await session.api.saveGoals(patch) } then: {
            saved = true
            session.reloadData()
        }
    }
}

private struct SettingsSourcesCard: View {
    @EnvironmentObject private var session: AppSession
    @StateObject private var action = ActionRunner()
    let freshness: [Freshness]
    @State private var results: [SyncResult]?

    var body: some View {
        Card(tr("Źródła danych", "Data sources")) {
            ForEach(freshness) { item in
                HStack {
                    Text(item.source.name).fontWeight(.semibold)
                    Spacer()
                    Text(item.connected ? Fmt.ago(item.days_old) : tr("niepołączone", "not connected"))
                        .foregroundStyle(item.connected && (item.days_old ?? 99) <= 1 ? Color.green : Color.orange)
                }
            }
            Button {
                results = nil
                action.run { results = try await session.api.sync().results } then: { session.reloadData() }
            } label: {
                HStack(spacing: 8) {
                    if action.busy { ProgressView().controlSize(.small) } else { Image(systemName: "arrow.triangle.2.circlepath") }
                    Text(action.busy ? tr("Synchronizuję…", "Syncing…") : tr("Synchronizuj", "Sync"))
                }
                .frame(maxWidth: .infinity)
            }
            .buttonStyle(.bordered)
            .disabled(action.busy)
            if let results {
                ForEach(results) { result in
                    Label {
                        Text("\(DataSourceName(rawValue: result.source)?.name ?? result.source): \(result.message)")
                    } icon: {
                        Image(systemName: result.ok ? "checkmark" : "exclamationmark")
                            .foregroundStyle(result.ok ? Color.green : Color.orange)
                    }
                    .font(.footnote)
                }
                if results.isEmpty {
                    Text(tr("Brak połączonych źródeł.", "No connected sources.")).font(.footnote).foregroundStyle(.secondary)
                }
            }
        }
        .actionAlert(action)
    }
}

private struct SettingsPushCard: View {
    @EnvironmentObject private var session: AppSession
    @StateObject private var action = ActionRunner()
    let auto: Bool

    var body: some View {
        Card(tr("Wysyłanie do Garmina", "Send to Garmin")) {
            Picker(tr("Automatyczne wysyłanie", "Automatic sending"), selection: Binding(get: { auto }, set: { new in
                action.run { try await session.api.savePushSettings(auto: new) } then: { session.reloadData() }
            })) {
                Text(tr("Automatycznie", "Automatic")).tag(true)
                Text(tr("Wyłączone", "Off")).tag(false)
            }
            .pickerStyle(.segmented)
            .labelsHidden()
            .disabled(action.busy)
            Text(tr("Ręczne pomiary ciśnienia i wagi oraz zapisane treningi. Bez duplikatów; aktywności z zegarka nie są zmieniane.",
                    "Manual blood pressure and weight entries and logged workouts. No duplicates; activities from the watch are not changed."))
                .font(.footnote).foregroundStyle(.secondary)
        }
        .actionAlert(action)
    }
}

private struct SettingsModelCard: View {
    @EnvironmentObject private var session: AppSession
    @StateObject private var action = ActionRunner()
    let llm: Settings.LLM
    @State private var expanded = false

    var body: some View {
        Card {
            DisclosureGroup(isExpanded: $expanded) {
                VStack(alignment: .leading, spacing: 10) {
                    provider(.auto, "Auto", available: true)
                    provider(.anthropic, "Claude", available: llm.available.anthropic)
                    provider(.deepseek, "DeepSeek", available: llm.available.deepseek)
                    provider(.ollama, tr("Lokalny", "Local"), available: llm.available.ollama)
                    if llm.provider == .deepseek {
                        Text(tr("DeepSeek to zewnętrzny dostawca: Twoje dane zdrowotne trafią na jego serwery.",
                                "DeepSeek is an external provider: your health data will be sent to its servers."))
                            .font(.footnote).foregroundStyle(.orange)
                    }
                    if !llm.available.deepseek {
                        Text(tr("DeepSeek: brak klucza. Dodaj go w „Klucze i połączenia”.", "DeepSeek: no key. Add it under Keys & connections."))
                            .font(.caption).foregroundStyle(.secondary)
                    }
                    Divider()
                    SettingsModelField(label: tr("Model Claude", "Claude model"), value: llm.anthropic_model) {
                        save(SettingsPatch(anthropic_model: $0))
                    }
                    SettingsModelField(label: tr("Model DeepSeek", "DeepSeek model"), value: llm.deepseek_model) {
                        save(SettingsPatch(deepseek_model: $0))
                    }
                    SettingsModelField(label: tr("Model lokalny (Ollama)", "Local model (Ollama)"), value: llm.ollama_model) {
                        save(SettingsPatch(ollama_model: $0))
                    }
                }
                .padding(.top, 10)
            } label: {
                Text(tr("Model coacha", "Coach model")).font(.headline)
            }
        }
        .actionAlert(action)
    }

    private func save(_ patch: SettingsPatch) {
        action.run { try await session.api.saveSettings(patch) } then: { session.reloadData() }
    }

    private func provider(_ value: Provider, _ name: String, available: Bool) -> some View {
        Button { save(SettingsPatch(provider: value)) } label: {
            HStack {
                Text(name)
                Spacer()
                if llm.provider == value { Image(systemName: "checkmark").foregroundStyle(.tint) }
            }
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .foregroundStyle(available ? .primary : .tertiary)
        .disabled(!available || action.busy)
        .accessibilityAddTraits(llm.provider == value ? .isSelected : [])
    }
}

/// A model name, saved on Return or when the field loses focus.
private struct SettingsModelField: View {
    let label: String
    let value: String
    let save: (String) -> Void
    @State private var text = ""
    @FocusState private var focused: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(label).font(.caption).foregroundStyle(.secondary)
            TextField(label, text: $text)
                .labelsHidden()
                .textFieldStyle(.roundedBorder)
                .focused($focused)
                .autocorrectionDisabled()
                #if os(iOS)
                .textInputAutocapitalization(.never)
                #endif
                .onSubmit { focused = false }
        }
        .onAppear { text = value }
        .onChange(of: value) { text = value }
        .onChange(of: focused) {
            let new = text.trimmingCharacters(in: .whitespacesAndNewlines)
            if !focused && !new.isEmpty && new != value { save(new) }
        }
    }
}
