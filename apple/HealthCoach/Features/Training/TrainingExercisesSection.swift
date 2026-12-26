import Charts
import SwiftUI

struct TrainingExercisesSection: View {
    @State private var query = ""
    @State private var pattern: String?
    @State private var adding = false

    var body: some View {
        AsyncContent(load: { try await $0.exercises() }) { items, _ in
            content(items)
        }
        .sheet(isPresented: $adding) { TrainingNewExerciseSheet() }
    }

    @ViewBuilder private func content(_ items: [LibraryExercise]) -> some View {
        let list = items
            .filter { e in
                (pattern == nil || e.pattern == pattern)
                    && (query.isEmpty || "\(e.name) \(e.muscles.joined(separator: " "))".localizedCaseInsensitiveContains(query))
            }
            .sorted { a, b in
                if a.available != b.available { return a.available }
                return a.name.compare(b.name, locale: AppLanguage.current.locale) == .orderedAscending
            }

        TrainingSearchField(prompt: tr("Szukaj ćwiczenia lub mięśnia", "Search exercise or muscle"), text: $query)
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 8) {
                TrainingChip(title: tr("Wszystkie", "All"), selected: pattern == nil) { pattern = nil }
                ForEach(TrainingLabels.patternKeys.filter { key in items.contains { $0.pattern == key } }, id: \.self) { key in
                    TrainingChip(title: TrainingLabels.pattern(key), selected: pattern == key) { pattern = pattern == key ? nil : key }
                }
            }
        }
        group(tr("W Twoim programie", "In your program"), list.filter(\.in_program))
        group(tr("Pozostałe", "Others"), list.filter { !$0.in_program })
        if list.isEmpty {
            Card { EmptyStateView(icon: "magnifyingglass", text: tr("Nic nie pasuje do wyszukiwania.", "Nothing matches the search.")) }
        }
        Button { adding = true } label: {
            Label(tr("Własne ćwiczenie", "Custom exercise"), systemImage: "plus").frame(maxWidth: .infinity)
        }
        .buttonStyle(.bordered)
        .controlSize(.large)
    }

    @ViewBuilder private func group(_ title: String, _ list: [LibraryExercise]) -> some View {
        if !list.isEmpty {
            Card(title, action: { Text("\(list.count)").foregroundStyle(.secondary) }) {
                LazyVStack(spacing: 0) {
                    ForEach(list) { e in
                        NavigationLink {
                            TrainingExerciseDetail(exercise: e)
                        } label: {
                            row(e)
                        }
                        .buttonStyle(.plain)
                        if e.id != list.last?.id { Divider() }
                    }
                }
            }
        }
    }

    private func row(_ e: LibraryExercise) -> some View {
        HStack(spacing: 10) {
            VStack(alignment: .leading, spacing: 2) {
                Text(e.name)
                TrainingGarminLabel(key: e.key, name: e.name)
                if !e.available { Badge(text: tr("brak sprzętu", "no equipment"), color: .orange) }
            }
            Spacer(minLength: 4)
            if let max = e.best?.e1rm_kg {
                VStack(alignment: .trailing, spacing: 0) {
                    Text("\(Fmt.dec(max)) kg").font(.subheadline.weight(.semibold)).monospacedDigit()
                    Text(tr("szac. maks", "est. max")).font(.caption2).foregroundStyle(.secondary)
                }
            }
            Image(systemName: "chevron.right").font(.caption).foregroundStyle(.tertiary)
        }
        .padding(.vertical, 8)
        .contentShape(Rectangle())
    }
}

// MARK: Detail

private struct TrainingExerciseDetail: View {
    let exercise: LibraryExercise
    @State private var table = false

    var body: some View {
        Screen(exercise.name) {
            TrainingFlow {
                Badge(text: TrainingLabels.pattern(exercise.pattern), color: .accentColor)
                ForEach(exercise.muscles, id: \.self) { Badge(text: $0) }
                ForEach(exercise.equipment, id: \.self) { Badge(text: $0, color: .purple) }
                if !exercise.available { Badge(text: tr("brak sprzętu", "no equipment"), color: .orange) }
            }
            .frame(maxWidth: .infinity, alignment: .leading)

            Card {
                MetricGrid {
                    Metric(label: tr("Rekord (seria)", "Best set"),
                           value: exercise.best.map { TrainingLabels.set(weight: $0.weight_kg, reps: $0.reps) } ?? Fmt.dash,
                           detail: exercise.best.map { Fmt.shortDate($0.date) })
                    Metric(label: tr("Szacowany maks", "Estimated max"), value: Fmt.dec(exercise.best?.e1rm_kg), unit: "kg")
                    Metric(label: tr("Ostatnio", "Last time"),
                           value: exercise.last.map { TrainingLabels.set(weight: $0.weight_kg, reps: $0.reps) } ?? Fmt.dash,
                           detail: exercise.last.map { Fmt.shortDate($0.date) })
                }
            }

            AsyncContent(id: exercise.key, load: { try await $0.exerciseHistory(key: exercise.key) }) { history, _ in
                progress(history.points)
            }

            TrainingGuideContent(key: exercise.key)
        }
    }

    private func progress(_ points: [ExercisePoint]) -> some View {
        Card(tr("Progres", "Progress"), action: {
            if !points.isEmpty {
                Button(table ? tr("Wykres", "Chart") : tr("Tabela", "Table")) { table.toggle() }
                    .buttonStyle(.borderless)
            }
        }) {
            if points.isEmpty {
                EmptyStateView(icon: "chart.xyaxis.line", text: tr("Wykres pojawi się po pierwszym zapisanym treningu.", "The chart appears after the first logged workout."))
            } else if table {
                Grid(alignment: .trailing, horizontalSpacing: 12, verticalSpacing: 6) {
                    GridRow {
                        Text(tr("Data", "Date")).gridColumnAlignment(.leading)
                        Text(tr("Ciężar", "Weight"))
                        Text(tr("Powt.", "Reps"))
                        Text("e1RM")
                        Text(tr("Objętość", "Volume"))
                    }
                    .font(.caption).foregroundStyle(.secondary)
                    ForEach(points.reversed()) { p in
                        GridRow {
                            Text(Fmt.shortDate(p.date))
                            Text(Fmt.num(p.top_weight_kg))
                            Text(Fmt.int(p.reps))
                            Text(Fmt.dec(p.e1rm_kg))
                            Text(Fmt.int(p.volume_kg))
                        }
                        .monospacedDigit()
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            } else if points.contains(where: { $0.top_weight_kg != nil }) {
                weightChart(points)
            } else {
                Chart(points) { p in
                    if let reps = p.reps, let date = Day.date(p.date) {
                        BarMark(x: .value("date", date, unit: .day), y: .value(tr("Powtórzenia", "Reps"), reps))
                            .foregroundStyle(.purple)
                    }
                }
                .frame(height: 160)
                .accessibilityLabel(tr("Powtórzenia: \(exercise.name)", "Reps: \(exercise.name)"))
            }
        }
    }

    private func weightChart(_ points: [ExercisePoint]) -> some View {
        let max = tr("Szacowany maks (kg)", "Estimated max (kg)")
        let top = tr("Ciężar roboczy (kg)", "Working weight (kg)")
        let series: [(name: String, path: KeyPath<ExercisePoint, Double?>)] = [(max, \.e1rm_kg), (top, \.top_weight_kg)]
        return Chart {
            ForEach(series, id: \.name) { s in
                ForEach(points) { p in
                    if let value = p[keyPath: s.path], let date = Day.date(p.date) {
                        LineMark(x: .value("date", date), y: .value("kg", value), series: .value("series", s.name))
                            .foregroundStyle(by: .value("series", s.name))
                        PointMark(x: .value("date", date), y: .value("kg", value))
                            .foregroundStyle(by: .value("series", s.name))
                    }
                }
            }
        }
        .chartForegroundStyleScale([max: Color.purple, top: Color.blue])
        .chartYScale(domain: .automatic(includesZero: false))
        .frame(height: 200)
        .accessibilityLabel(tr("Progres: \(exercise.name)", "Progress: \(exercise.name)"))
    }
}

// MARK: New exercise

private struct TrainingNewExerciseSheet: View {
    @EnvironmentObject private var session: AppSession
    @Environment(\.dismiss) private var dismiss
    @StateObject private var action = ActionRunner()

    @State private var name = ""
    @State private var pattern = "squat"
    @State private var muscles = ""
    @State private var equipment = ""
    @State private var cue = ""

    var body: some View {
        TrainingSheet(title: tr("Własne ćwiczenie", "Custom exercise")) {
            Form {
                TextField(tr("Nazwa", "Name"), text: $name)
                Picker(tr("Wzorzec ruchu", "Movement pattern"), selection: $pattern) {
                    ForEach(TrainingLabels.patternKeys.filter { $0 != "other" }, id: \.self) { Text(TrainingLabels.pattern($0)).tag($0) }
                }
                Section {
                    TextField(tr("Mięśnie (po przecinku)", "Muscles (comma separated)"), text: $muscles,
                              prompt: Text(tr("np. plecy, biceps", "e.g. back, biceps")))
                    TextField(tr("Sprzęt (po przecinku)", "Equipment (comma separated)"), text: $equipment,
                              prompt: Text(tr("np. hantle, ławka", "e.g. dumbbells, bench")))
                } footer: {
                    Text(tr("Pusty sprzęt = ćwiczenie bez sprzętu.", "No equipment = a bodyweight exercise."))
                }
                TextField(tr("Wskazówka (opcjonalnie)", "Cue (optional)"), text: $cue, axis: .vertical).lineLimit(2...4)
                Button(tr("Dodaj ćwiczenie", "Add exercise"), action: save)
                    .disabled(action.busy || name.trimmingCharacters(in: .whitespaces).isEmpty)
            }
            .trainingForm()
        }
        .actionAlert(action)
    }

    private func save() {
        func split(_ s: String) -> [String] {
            s.split(separator: ",").map { $0.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty }
        }
        let note = cue.trimmingCharacters(in: .whitespacesAndNewlines)
        let body = NewExercise(name: name.trimmingCharacters(in: .whitespaces), pattern: pattern,
                               muscles: split(muscles), equipment: split(equipment), cue: note.isEmpty ? nil : note)
        let api = session.api
        action.run { try await api.addExercise(body) } then: {
            // also reloads the Garmin index, so the new name resolves
            session.reloadData()
            dismiss()
        }
    }
}
