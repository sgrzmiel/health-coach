import SwiftUI

private struct TrainingEditTarget: Identifiable { let id: String }

struct TrainingProgramSection: View {
    @Binding var edited: [ProgramDay]?
    let onStart: (NextWorkout?) -> Void

    var body: some View {
        AsyncContent(load: { try await $0.program() }) { program, _ in
            TrainingProgramEditor(server: program.days, edited: $edited, onStart: onStart)
        }
    }
}

private struct TrainingProgramEditor: View {
    @EnvironmentObject private var session: AppSession
    @ObservedObject private var store = TrainingDraftStore.shared
    @StateObject private var action = ActionRunner()

    let server: [ProgramDay]
    @Binding var edited: [ProgramDay]?
    let onStart: (NextWorkout?) -> Void

    @State private var index = 0
    @State private var editing: TrainingEditTarget?
    @State private var picking = false
    @State private var ordering = false
    @State private var confirmDelete = false

    private var days: [ProgramDay] { edited ?? server }
    private var current: Int { min(index, max(0, days.count - 1)) }

    var body: some View {
        if edited != nil { saveBar }
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 8) {
                ForEach(Array(days.enumerated()), id: \.offset) { i, day in
                    TrainingChip(title: day.name.isEmpty ? tr("bez nazwy", "untitled") : day.name, selected: i == current) { index = i }
                }
                if days.count < 7 {
                    Button(action: addDay) { Label(tr("Dzień", "Day"), systemImage: "plus") }
                        .buttonStyle(.bordered)
                        .buttonBorderShape(.capsule)
                }
            }
        }
        if days.indices.contains(current) {
            dayCard(days[current])
        } else {
            Card { EmptyStateView(icon: "list.bullet", text: tr("Program jest pusty. Dodaj pierwszy dzień.", "The program is empty. Add the first day.")) }
        }
    }

    private var saveBar: some View {
        Card {
            HStack {
                Label(tr("Niezapisane zmiany", "Unsaved changes"), systemImage: "pencil.circle").foregroundStyle(.orange)
                Spacer(minLength: 8)
                Button(tr("Cofnij", "Revert")) { edited = nil }.buttonStyle(.bordered)
                Button(action.busy ? tr("Zapisuję…", "Saving…") : tr("Zapisz program", "Save program"), action: save)
                    .buttonStyle(.borderedProminent)
                    .disabled(action.busy)
            }
        }
    }

    private func dayCard(_ day: ProgramDay) -> some View {
        Card {
            HStack {
                TextField(tr("Nazwa dnia", "Day name"), text: Binding(
                    get: { days.indices.contains(current) ? days[current].name : "" },
                    set: { name in patch { $0.name = name } }))
                    .textFieldStyle(.plain)
                    .font(.title3.weight(.semibold))
                if day.exercises.count > 1 {
                    Button(tr("Kolejność", "Reorder")) { ordering = true }.buttonStyle(.borderless)
                }
            }
            VStack(spacing: 0) {
                ForEach(Array(day.exercises.enumerated()), id: \.element.id) { k, e in
                    HStack(spacing: 10) {
                        Button { editing = TrainingEditTarget(id: e.key) } label: {
                            HStack(spacing: 10) {
                                Text("\(k + 1)").font(.caption.weight(.bold)).foregroundStyle(.secondary).frame(width: 18)
                                VStack(alignment: .leading, spacing: 1) {
                                    Text(e.name).font(.body.weight(.medium))
                                    Text(TrainingLabels.prescription(sets: e.sets, reps: e.reps, weight: e.weight_kg, rest: e.rest_s))
                                        .font(.caption).foregroundStyle(.secondary)
                                    TrainingGarminLabel(key: e.key, name: e.name)
                                }
                                Spacer(minLength: 4)
                                Image(systemName: "chevron.right").font(.caption).foregroundStyle(.tertiary)
                            }
                            .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                        TrainingGuideButton(key: e.key, name: e.name)
                    }
                    .padding(.vertical, 8)
                    .contextMenu {
                        if k > 0 {
                            Button { patch { $0.exercises.swapAt(k, k - 1) } } label: { Label(tr("Wyżej", "Move up"), systemImage: "arrow.up") }
                        }
                        if k < day.exercises.count - 1 {
                            Button { patch { $0.exercises.swapAt(k, k + 1) } } label: { Label(tr("Niżej", "Move down"), systemImage: "arrow.down") }
                        }
                        Button(role: .destructive) { patch { $0.exercises.removeAll { $0.key == e.key } } } label: {
                            Label(tr("Usuń z dnia", "Remove from day"), systemImage: "trash")
                        }
                    }
                    if e.id != day.exercises.last?.id { Divider() }
                }
                if day.exercises.isEmpty {
                    EmptyStateView(icon: "dumbbell", text: tr("Ten dzień nie ma jeszcze ćwiczeń.", "This day has no exercises yet."))
                }
            }
            HStack {
                Button { picking = true } label: { Label(tr("Ćwiczenie", "Exercise"), systemImage: "plus").frame(maxWidth: .infinity) }
                    .buttonStyle(.bordered)
                Button { train(day) } label: {
                    Label(store.draft == nil ? tr("Trenuj", "Train") : tr("Wróć do treningu", "Resume workout"), systemImage: "play.fill")
                        .frame(maxWidth: .infinity)
                }
                .buttonStyle(.borderedProminent)
                .disabled(edited != nil || day.id.isEmpty || day.exercises.isEmpty || action.busy)
            }
            .controlSize(.large)
            if days.count > 1 {
                Button(tr("Usuń ten dzień", "Delete this day"), role: .destructive) { confirmDelete = true }
                    .buttonStyle(.borderless)
                    .frame(maxWidth: .infinity)
                    .confirmationDialog(tr("Usunąć ten dzień?", "Delete this day?"), isPresented: $confirmDelete, titleVisibility: .visible) {
                        Button(tr("Usuń", "Delete"), role: .destructive) {
                            var next = days
                            next.remove(at: current)
                            edited = next
                            index = 0
                        }
                    }
            }
        }
        .actionAlert(action)
        .sheet(item: $editing) { target in
            if let e = day.exercises.first(where: { $0.key == target.id }) {
                TrainingExerciseEditor(exercise: e) { changed in
                    patch { d in
                        if let i = d.exercises.firstIndex(where: { $0.key == target.id }) { d.exercises[i] = changed }
                    }
                } onRemove: {
                    patch { $0.exercises.removeAll { $0.key == target.id } }
                }
            }
        }
        .sheet(isPresented: $picking) {
            TrainingExercisePicker(taken: Set(day.exercises.map(\.key))) { x in
                patch {
                    $0.exercises.append(ProgramExercise(key: x.key, name: x.name, sets: 3, reps: "8-12",
                                                        weight_kg: x.last?.weight_kg, rest_s: nil, cue: x.cue))
                }
            }
        }
        .sheet(isPresented: $ordering) {
            TrainingOrderSheet(exercises: day.exercises) { ordered in patch { $0.exercises = ordered } }
        }
    }

    private func patch(_ change: (inout ProgramDay) -> Void) {
        var next = days
        guard next.indices.contains(current) else { return }
        change(&next[current])
        if next != days { edited = next }
    }

    private func addDay() {
        let letter = String(UnicodeScalar(UInt8(65 + days.count)))
        edited = days + [ProgramDay(id: "", name: tr("Dzień \(letter)", "Day \(letter)"), exercises: [])]
        index = days.count - 1
    }

    private func save() {
        let api = session.api
        let program = Program(days: days)
        action.run { try await api.saveProgram(program) } then: {
            edited = nil
            session.reloadData()
        }
    }

    private func train(_ day: ProgramDay) {
        if store.draft != nil { return onStart(nil) }
        let api = session.api
        var loaded: NextWorkout?
        action.run { loaded = try await api.nextWorkout(dayId: day.id) } then: { onStart(loaded) }
    }
}

private struct TrainingOrderSheet: View {
    @Environment(\.dismiss) private var dismiss
    @State var exercises: [ProgramExercise]
    let onDone: ([ProgramExercise]) -> Void

    var body: some View {
        TrainingSheet(title: tr("Kolejność", "Order")) {
            List {
                ForEach(exercises) { e in
                    Label(e.name, systemImage: "line.3.horizontal")
                }
                .onMove { exercises.move(fromOffsets: $0, toOffset: $1) }
            }
            #if os(iOS)
            .environment(\.editMode, .constant(.active))
            #endif
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button(tr("Gotowe", "Done")) {
                        onDone(exercises)
                        dismiss()
                    }
                }
            }
        }
    }
}

private struct TrainingExerciseEditor: View {
    @Environment(\.dismiss) private var dismiss

    let exercise: ProgramExercise
    let onSave: (ProgramExercise) -> Void
    let onRemove: () -> Void

    @State private var sets: Int
    @State private var reps: String
    @State private var kg: String
    @State private var rest: Int?
    @State private var cue: String
    @State private var confirmRemove = false
    @ObservedObject private var garmin = TrainingGarminStore.shared

    init(exercise: ProgramExercise, onSave: @escaping (ProgramExercise) -> Void, onRemove: @escaping () -> Void) {
        self.exercise = exercise
        self.onSave = onSave
        self.onRemove = onRemove
        _sets = State(initialValue: exercise.sets)
        _reps = State(initialValue: exercise.reps)
        _kg = State(initialValue: Fmt.input(exercise.weight_kg))
        _rest = State(initialValue: exercise.rest_s)
        _cue = State(initialValue: exercise.cue ?? "")
    }

    private var problem: String? {
        if reps.trimmingCharacters(in: .whitespaces).isEmpty { return tr("Podaj powtórzenia, np. 8-12.", "Enter reps, e.g. 8-12.") }
        if !kg.trimmingCharacters(in: .whitespaces).isEmpty && !(Fmt.parse(kg).map { $0 >= 0 } ?? false) {
            return tr("Ciężar musi być liczbą.", "Weight must be a number.")
        }
        return nil
    }

    var body: some View {
        TrainingSheet(title: exercise.name) {
            Form {
                if let key = garmin.key(exercise.key, name: exercise.name) {
                    NavigationLink {
                        ScrollView { TrainingGuideContent(key: key).padding() }
                            .background(Theme.background)
                            .navigationTitle(exercise.name)
                    } label: {
                        Label(tr("Jak wykonać", "How to do it"), systemImage: "info.circle")
                    }
                }
                Section {
                    Stepper(value: $sets, in: 1...10) { Text(tr("Serie", "Sets") + ": \(sets)") }
                    LabeledContent(tr("Powtórzenia", "Reps")) {
                        TextField(tr("Powtórzenia", "Reps"), text: $reps, prompt: Text(tr("np. 8-12", "e.g. 8-12")))
                            .labelsHidden()
                            .multilineTextAlignment(.trailing)
                    }
                }
                Section {
                    HStack {
                        Button("−\(Fmt.num(2.5))") { bump(-2.5) }.buttonStyle(.bordered)
                        TextField("kg", text: $kg)
                            .multilineTextAlignment(.center)
                            .decimalInput()
                            .labelsHidden()
                            .accessibilityLabel(tr("Ciężar w kg", "Weight in kg"))
                        Button("+\(Fmt.num(2.5))") { bump(2.5) }.buttonStyle(.bordered)
                    }
                } header: {
                    Text(tr("Ciężar (kg), puste = bez obciążenia", "Weight (kg), empty = bodyweight"))
                }
                Section(tr("Przerwa między seriami", "Rest between sets")) {
                    TrainingFlow {
                        ForEach([60, 90, 120, 150, 180], id: \.self) { r in
                            TrainingChip(title: "\(r) s", selected: rest == r) { rest = r }
                        }
                    }
                }
                TextField(tr("Wskazówka techniczna", "Technique cue"), text: $cue, axis: .vertical).lineLimit(2...4)
                Section {
                    if let problem { Text(problem).foregroundStyle(.orange) }
                    Button(tr("Gotowe", "Done"), action: save).disabled(problem != nil)
                    Button(tr("Usuń z dnia", "Remove from day"), role: .destructive) { confirmRemove = true }
                        .confirmationDialog(tr("Usunąć z dnia?", "Remove from this day?"), isPresented: $confirmRemove, titleVisibility: .visible) {
                            Button(tr("Usuń", "Remove"), role: .destructive) {
                                onRemove()
                                dismiss()
                            }
                        }
                }
            }
            .trainingForm()
        }
    }

    private func bump(_ by: Double) {
        kg = Fmt.input(max(0, (((Fmt.parse(kg) ?? 0) + by) * 100).rounded() / 100))
    }

    private func save() {
        var out = exercise
        out.sets = sets
        out.reps = reps.trimmingCharacters(in: .whitespaces)
        out.weight_kg = Fmt.parse(kg)
        out.rest_s = rest
        let note = cue.trimmingCharacters(in: .whitespacesAndNewlines)
        out.cue = note.isEmpty ? nil : note
        onSave(out)
        dismiss()
    }
}

private struct TrainingExercisePicker: View {
    @Environment(\.dismiss) private var dismiss
    let taken: Set<String>
    let onPick: (LibraryExercise) -> Void
    @State private var query = ""

    var body: some View {
        TrainingSheet(title: tr("Dodaj z biblioteki", "Add from library")) {
            ScrollView {
                VStack(spacing: Theme.spacing) {
                    TrainingSearchField(prompt: tr("Nazwa, mięsień, ruch", "Name, muscle, movement"), text: $query)
                    AsyncContent(load: { try await $0.exercises() }) { items, _ in
                        list(items)
                    }
                }
                .padding()
            }
            .background(Theme.background)
        }
    }

    private func list(_ items: [LibraryExercise]) -> some View {
        let found = items
            .filter { e in
                !taken.contains(e.key) && (query.isEmpty
                    || "\(e.name) \(e.muscles.joined(separator: " ")) \(TrainingLabels.pattern(e.pattern))".localizedCaseInsensitiveContains(query))
            }
            .sorted { a, b in
                if a.available != b.available { return a.available }
                return a.name.compare(b.name, locale: AppLanguage.current.locale) == .orderedAscending
            }
        return Card {
            LazyVStack(spacing: 0) {
                ForEach(found) { e in
                    Button {
                        onPick(e)
                        dismiss()
                    } label: {
                        HStack {
                            VStack(alignment: .leading, spacing: 1) {
                                Text(e.name)
                                Text(([TrainingLabels.pattern(e.pattern)] + (e.muscles.isEmpty ? [] : [e.muscles.joined(separator: ", ")])).joined(separator: " · "))
                                    .font(.caption).foregroundStyle(.secondary)
                                TrainingGarminLabel(key: e.key, name: e.name)
                            }
                            Spacer(minLength: 4)
                            if !e.available { Badge(text: tr("brak sprzętu", "no equipment"), color: .orange) }
                            Image(systemName: "plus.circle").foregroundStyle(.tint)
                        }
                        .padding(.vertical, 8)
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    Divider()
                }
                if found.isEmpty { Text(tr("Nic nie pasuje.", "Nothing matches.")).foregroundStyle(.secondary) }
            }
        }
    }
}
