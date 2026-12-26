import SwiftUI

/// Add (meal == nil) or edit a meal. Present it in a sheet; it refreshes the app after saving.
struct MealEditor: View {
    @EnvironmentObject private var session: AppSession
    @Environment(\.dismiss) private var dismiss
    @StateObject private var action = ActionRunner()
    private let meal: Meal?

    @State private var name: String
    @State private var kcal: String
    @State private var protein: String
    @State private var carbs: String
    @State private var fat: String
    @State private var date: Date
    @State private var hasTime: Bool
    @State private var time: Date
    @State private var invalid = false
    @State private var confirmDelete = false
    @State private var favorites: [Favorite] = []

    init(meal: Meal?) {
        self.meal = meal
        _name = State(initialValue: meal?.name ?? "")
        _kcal = State(initialValue: Fmt.input(meal?.kcal))
        _protein = State(initialValue: Fmt.input(meal?.protein_g))
        _carbs = State(initialValue: Fmt.input(meal?.carbs_g))
        _fat = State(initialValue: Fmt.input(meal?.fat_g))
        _date = State(initialValue: meal.flatMap { Day.date($0.date) } ?? Date())
        let parsed = meal?.time.flatMap(MealClock.date)
        _hasTime = State(initialValue: meal == nil || parsed != nil)
        _time = State(initialValue: parsed ?? Date())
    }

    var body: some View {
        NavigationStack {
            Form {
                if meal == nil && !favorites.isEmpty {
                    Section(tr("Ulubione", "Favorites")) {
                        ScrollView(.horizontal, showsIndicators: false) {
                            HStack {
                                ForEach(favorites) { favorite in
                                    Button {
                                        let draft = favorite.mealDraft(date: Day.string(date), time: hasTime ? MealClock.string(time) : nil)
                                        action.run { try await session.api.addMeal(draft) } then: { finish() }
                                    } label: {
                                        VStack(alignment: .leading) {
                                            Text(favorite.name)
                                            Text("\(Fmt.int(favorite.kcal)) kcal · \(tr("B", "P")) \(Fmt.dec(favorite.protein_g))").font(.caption2)
                                        }
                                    }
                                    .buttonStyle(.bordered)
                                    .disabled(action.busy)
                                }
                            }
                        }
                    }
                }
                Section {
                    TextField(tr("Co?", "What?"), text: $name, prompt: Text(tr("np. skyr z owocami", "e.g. skyr with fruit")))
                    number(tr("Kalorie (kcal)", "Calories (kcal)"), $kcal, unknown: "")
                    number(tr("Białko (g)", "Protein (g)"), $protein, unknown: "")
                    number(tr("Węgle (g)", "Carbs (g)"), $carbs, unknown: tr("nieznane", "unknown"))
                    number(tr("Tłuszcz (g)", "Fat (g)"), $fat, unknown: tr("nieznany", "unknown"))
                }
                Section {
                    DatePicker(tr("Data", "Date"), selection: $date, displayedComponents: .date)
                    Toggle(tr("Z godziną", "With time"), isOn: $hasTime)
                    if hasTime {
                        DatePicker(tr("Godzina", "Time"), selection: $time, displayedComponents: .hourAndMinute)
                    }
                }
                if invalid {
                    Text(tr("Podaj nazwę i kalorie.", "Enter a name and calories.")).foregroundStyle(.orange)
                }
                if meal != nil {
                    Button(tr("Usuń posiłek", "Delete meal"), role: .destructive) { confirmDelete = true }
                        .disabled(action.busy)
                }
            }
            .formStyle(.grouped)
            .navigationTitle(meal == nil ? tr("Dodaj posiłek", "Add meal") : tr("Edytuj posiłek", "Edit meal"))
            #if os(iOS)
            .navigationBarTitleDisplayMode(.inline)
            #endif
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button(tr("Anuluj", "Cancel")) { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button(meal == nil ? tr("Dodaj", "Add") : tr("Zapisz", "Save"), action: save).disabled(action.busy)
                }
            }
            .confirmationDialog(tr("Usunąć ten posiłek?", "Delete this meal?"), isPresented: $confirmDelete, titleVisibility: .visible) {
                Button(tr("Usuń posiłek", "Delete meal"), role: .destructive) {
                    guard let id = meal?.id else { return }
                    action.run { try await session.api.deleteMeal(id: id) } then: { finish() }
                }
            }
        }
        .actionAlert(action)
        .task {
            if meal == nil { favorites = (try? await session.api.favorites()) ?? [] }
        }
        #if os(macOS)
        .frame(minWidth: 420, minHeight: 480)
        #endif
    }

    private func number(_ label: String, _ text: Binding<String>, unknown: String) -> some View {
        LabeledContent(label) {
            TextField(label, text: text, prompt: Text(unknown))
                .labelsHidden()
                .multilineTextAlignment(.trailing)
                .decimalInput()
        }
    }

    private func finish() {
        session.reloadData()
        dismiss()
    }

    private func save() {
        let title = name.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !title.isEmpty, let energy = Fmt.parse(kcal), energy >= 0 else {
            invalid = true
            return
        }
        invalid = false
        let draft = MealDraft(date: Day.string(date), time: hasTime ? MealClock.string(time) : nil, name: title, kcal: energy,
                              protein_g: Fmt.parse(protein) ?? 0, carbs_g: Fmt.parse(carbs), fat_g: Fmt.parse(fat),
                              confidence: meal?.confidence ?? .medium, origin: meal?.origin ?? .manual)
        if let id = meal?.id {
            action.run { try await session.api.editMeal(id: id, draft) } then: { finish() }
        } else {
            action.run { try await session.api.addMeal(draft) } then: { finish() }
        }
    }
}

enum MealClock {
    private static func formatter() -> DateFormatter {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "HH:mm"
        return f
    }
    static func string(_ date: Date) -> String { formatter().string(from: date) }
    static func date(_ text: String) -> Date? { formatter().date(from: String(text.prefix(5))) }
}

extension Favorite {
    func mealDraft(date: String, time: String?) -> MealDraft {
        MealDraft(date: date, time: time, name: name, kcal: kcal, protein_g: protein_g, carbs_g: carbs_g, fat_g: fat_g,
                  confidence: confidence == .unknown ? nil : confidence, origin: .favorite)
    }
}
