import SwiftUI

private enum SettingsCategory {
    static let keys = ["profile", "goal", "health", "preference", "equipment", "decision", "event"]
    static func name(_ key: String) -> String {
        switch key {
        case "profile": return tr("Profil", "Profile")
        case "goal": return tr("Cele", "Goals")
        case "health": return tr("Zdrowie", "Health")
        case "preference": return tr("Preferencje", "Preferences")
        case "equipment": return tr("Sprzęt", "Equipment")
        case "decision": return tr("Decyzje", "Decisions")
        case "event": return tr("Wydarzenia", "Events")
        default: return key
        }
    }
}

private struct SettingsMemoryTarget: Identifiable {
    let item: MemoryItem?
    var id: Int { item?.id ?? -1 }
}

/// What the coach remembers.
struct SettingsMemoryCard: View {
    let items: [MemoryItem]
    @State private var expanded = false
    @State private var editing: SettingsMemoryTarget?

    var body: some View {
        Card {
            DisclosureGroup(isExpanded: $expanded) {
                VStack(alignment: .leading, spacing: 10) {
                    if items.isEmpty {
                        Text(tr("Pusto. Dodaj fakty, które coach ma zawsze brać pod uwagę.",
                                "Empty. Add facts the coach should always take into account."))
                            .foregroundStyle(.secondary)
                    }
                    ForEach(items) { item in
                        Button { editing = SettingsMemoryTarget(item: item) } label: {
                            HStack {
                                VStack(alignment: .leading, spacing: 2) {
                                    Text(SettingsCategory.name(item.category)).font(.caption).foregroundStyle(.secondary)
                                    Text(item.text).multilineTextAlignment(.leading)
                                }
                                Spacer(minLength: 8)
                                Image(systemName: "chevron.right").font(.caption).foregroundStyle(.tertiary)
                            }
                            .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                        Divider()
                    }
                    Button { editing = SettingsMemoryTarget(item: nil) } label: {
                        Label(tr("Dodaj", "Add"), systemImage: "plus").frame(maxWidth: .infinity)
                    }
                    .buttonStyle(.bordered)
                }
                .padding(.top, 10)
            } label: {
                HStack {
                    Text(tr("Co coach pamięta", "What the coach remembers")).font(.headline)
                    Spacer()
                    Text("\(items.count)").foregroundStyle(.secondary)
                }
            }
        }
        .sheet(item: $editing) { SettingsMemoryEditor(item: $0.item) }
    }
}

private struct SettingsMemoryEditor: View {
    @EnvironmentObject private var session: AppSession
    @Environment(\.dismiss) private var dismiss
    @StateObject private var action = ActionRunner()
    let item: MemoryItem?
    @State private var category: String
    @State private var text: String
    @State private var confirmDelete = false

    init(item: MemoryItem?) {
        self.item = item
        _category = State(initialValue: item?.category ?? "preference")
        _text = State(initialValue: item?.text ?? "")
    }

    private var trimmed: String { text.trimmingCharacters(in: .whitespacesAndNewlines) }

    var body: some View {
        NavigationStack {
            Form {
                Picker(tr("Kategoria", "Category"), selection: $category) {
                    ForEach(SettingsCategory.keys.contains(category) ? SettingsCategory.keys : SettingsCategory.keys + [category], id: \.self) {
                        Text(SettingsCategory.name($0)).tag($0)
                    }
                }
                Section(tr("Treść", "Content")) {
                    TextField(tr("Treść", "Content"), text: $text, axis: .vertical)
                        .labelsHidden()
                        .lineLimit(4...10)
                }
                if item != nil {
                    Button(tr("Usuń", "Delete"), role: .destructive) { confirmDelete = true }
                        .disabled(action.busy)
                }
            }
            .formStyle(.grouped)
            .navigationTitle(item == nil ? tr("Nowy wpis", "New entry") : tr("Edytuj wpis", "Edit entry"))
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button(tr("Anuluj", "Cancel")) { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button(tr("Zapisz", "Save"), action: save).disabled(trimmed.isEmpty || action.busy)
                }
            }
            .confirmationDialog(tr("Usunąć ten wpis?", "Delete this entry?"), isPresented: $confirmDelete, titleVisibility: .visible) {
                Button(tr("Usuń", "Delete"), role: .destructive) {
                    guard let id = item?.id else { return }
                    action.run { try await session.api.deleteMemory(id: id) } then: { finish() }
                }
            }
        }
        .actionAlert(action)
        #if os(macOS)
        .frame(minWidth: 420, minHeight: 340)
        #endif
    }

    private func save() {
        let value = trimmed, key = category, id = item?.id
        action.run {
            if let id { try await session.api.editMemory(id: id, category: key, text: value) }
            else { try await session.api.addMemory(category: key, text: value) }
        } then: { finish() }
    }

    private func finish() {
        session.reloadData()
        dismiss()
    }
}
