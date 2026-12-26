import SwiftUI

struct TrainingEquipmentSection: View {
    @State private var adding = false
    @State private var editing: EquipmentItem?

    var body: some View {
        AsyncContent(load: { try await $0.equipment() }) { items, _ in
            Card(tr("Twoja siłownia", "Your gym"), action: {
                Button { adding = true } label: { Label(tr("Dodaj", "Add"), systemImage: "plus") }
                    .buttonStyle(.bordered)
            }) {
                if items.isEmpty {
                    EmptyStateView(icon: "dumbbell", text: tr("Dodaj sprzęt, który masz. Od tego zależą dostępne ćwiczenia.",
                                                              "Add the equipment you have. It decides which exercises are available."))
                } else {
                    VStack(spacing: 0) {
                        ForEach(items) { item in
                            Button { editing = item } label: { row(item) }
                                .buttonStyle(.plain)
                            if item.id != items.last?.id { Divider() }
                        }
                    }
                }
            }
            Text(tr("Ćwiczenia bez wymaganego sprzętu są oznaczone jako niedostępne i nie trafiają do wariantów.",
                    "Exercises missing their equipment are marked unavailable and are left out of the variants."))
                .font(.caption).foregroundStyle(.secondary).multilineTextAlignment(.center)
        }
        .sheet(isPresented: $adding) { TrainingEquipmentSheet(item: nil) }
        .sheet(item: $editing) { TrainingEquipmentSheet(item: $0) }
    }

    private func row(_ item: EquipmentItem) -> some View {
        HStack(spacing: 12) {
            Image(systemName: item.kind == "bike" ? "bicycle" : "dumbbell")
                .foregroundStyle(.purple)
                .frame(width: 34, height: 34)
                .background(Color.purple.opacity(0.14), in: Circle())
            VStack(alignment: .leading, spacing: 1) {
                Text(item.name)
                Text([TrainingLabels.equipment(item.kind), item.detail].filter { !$0.isEmpty }.joined(separator: " · "))
                    .font(.caption).foregroundStyle(.secondary)
            }
            Spacer(minLength: 4)
            Image(systemName: "chevron.right").font(.caption).foregroundStyle(.tertiary)
        }
        .padding(.vertical, 8)
        .contentShape(Rectangle())
    }
}

private struct TrainingEquipmentSheet: View {
    @EnvironmentObject private var session: AppSession
    @Environment(\.dismiss) private var dismiss
    @StateObject private var action = ActionRunner()

    let item: EquipmentItem?
    @State private var name: String
    @State private var kind: String
    @State private var detail: String
    @State private var confirmDelete = false

    init(item: EquipmentItem?) {
        self.item = item
        _name = State(initialValue: item?.name ?? "")
        _kind = State(initialValue: item?.kind ?? "dumbbell")
        _detail = State(initialValue: item?.detail ?? "")
    }

    private var kinds: [String] {
        let known = TrainingLabels.equipmentKeys
        if let item, !known.contains(item.kind) { return known + [item.kind] }
        return known
    }

    var body: some View {
        TrainingSheet(title: item == nil ? tr("Nowy sprzęt", "New equipment") : tr("Edytuj sprzęt", "Edit equipment")) {
            Form {
                TextField(tr("Nazwa", "Name"), text: $name, prompt: Text(tr("np. Kettlebell 16 kg", "e.g. Kettlebell 16 kg")))
                Picker(tr("Rodzaj", "Type"), selection: $kind) {
                    ForEach(kinds, id: \.self) { Text(TrainingLabels.equipment($0)).tag($0) }
                }
                TextField(tr("Szczegóły (opcjonalnie)", "Details (optional)"), text: $detail,
                          prompt: Text(tr("np. 4×5 kg, 2×10 kg", "e.g. 4×5 kg, 2×10 kg")))
                Section {
                    Button(tr("Zapisz", "Save"), action: save)
                        .disabled(action.busy || name.trimmingCharacters(in: .whitespaces).isEmpty)
                    if let item {
                        Button(tr("Usuń", "Delete"), role: .destructive) { confirmDelete = true }
                            .disabled(action.busy)
                            .confirmationDialog(tr("Usunąć ten sprzęt?", "Delete this equipment?"), isPresented: $confirmDelete, titleVisibility: .visible) {
                                Button(tr("Usuń", "Delete"), role: .destructive) {
                                    write { try await $0.deleteEquipment(id: item.id) }
                                }
                            }
                    }
                }
            }
            .trainingForm()
        }
        .actionAlert(action)
    }

    private func save() {
        let body = EquipmentDraft(name: name.trimmingCharacters(in: .whitespaces), kind: kind,
                                  detail: detail.trimmingCharacters(in: .whitespaces))
        let id = item?.id
        write { api in
            if let id { try await api.editEquipment(id: id, body) } else { try await api.addEquipment(body) }
        }
    }

    private func write(_ work: @escaping (APIClient) async throws -> Void) {
        let api = session.api
        action.run { try await work(api) } then: {
            session.reloadData()
            dismiss()
        }
    }
}
