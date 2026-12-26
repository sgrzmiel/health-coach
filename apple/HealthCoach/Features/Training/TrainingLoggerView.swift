import SwiftUI
#if os(iOS)
import UIKit
#endif

private func trainingClock(_ seconds: TimeInterval) -> String {
    let s = max(0, Int(seconds.rounded()))
    return "\(s / 60):\(String(format: "%02d", s % 60))"
}

/// Logging the workout in progress. Going back keeps the draft.
struct TrainingLoggerView: View {
    @EnvironmentObject private var session: AppSession
    @ObservedObject private var store = TrainingDraftStore.shared
    @StateObject private var action = ActionRunner()

    @Binding var isPresented: Bool
    @State private var added = ""
    @State private var confirmDiscard = false

    var body: some View {
        ScrollView {
            if let draft = store.draft {
                VStack(spacing: Theme.spacing) {
                    header(draft)
                    ForEach(draft.exercises) { exerciseCard($0) }
                    addRow
                    summary(draft)
                }
                .frame(maxWidth: Theme.contentWidth)
                .padding()
                .frame(maxWidth: .infinity)
            }
        }
        .background(Theme.background)
        .safeAreaInset(edge: .bottom) { TrainingRestBar() }
        .navigationTitle(store.draft?.title ?? tr("Trening", "Workout"))
        #if os(iOS)
        .navigationBarTitleDisplayMode(.inline)
        .toolbar(.hidden, for: .tabBar)
        .scrollDismissesKeyboard(.interactively)
        .toolbar {
            ToolbarItemGroup(placement: .keyboard) {
                Spacer()
                Button(tr("Gotowe", "Done")) {
                    UIApplication.shared.sendAction(#selector(UIResponder.resignFirstResponder), to: nil, from: nil, for: nil)
                }
            }
        }
        // a prefilled weight or rep count is replaced by typing
        .onReceive(NotificationCenter.default.publisher(for: UITextField.textDidBeginEditingNotification)) { note in
            guard let field = note.object as? UITextField, field.keyboardType == .decimalPad else { return }
            DispatchQueue.main.async { field.selectAll(nil) }
        }
        .onAppear { UIApplication.shared.isIdleTimerDisabled = true }
        .onDisappear { UIApplication.shared.isIdleTimerDisabled = false }
        #endif
        .actionAlert(action)
    }

    private func header(_ draft: TrainingDraft) -> some View {
        Card {
            HStack {
                TimelineView(.periodic(from: draft.startedAt, by: 1)) { context in
                    Label(trainingClock(context.date.timeIntervalSince(draft.startedAt)), systemImage: "stopwatch")
                        .font(.title2.weight(.semibold)).monospacedDigit()
                }
                Spacer()
                Text(tr("\(draft.doneSets)/\(draft.totalSets) serii", "\(draft.doneSets)/\(draft.totalSets) sets"))
                    .foregroundStyle(.secondary).monospacedDigit()
            }
            ProgressView(value: Double(draft.doneSets), total: Double(max(1, draft.totalSets)))
            if let label = draft.focusLabel {
                Badge(text: tr("Wariant: \(label)", "Variant: \(label)"), color: .accentColor)
            }
        }
    }

    private func exerciseCard(_ ex: TrainingDraftExercise) -> some View {
        Card {
            HStack(alignment: .top) {
                VStack(alignment: .leading, spacing: 2) {
                    Text(ex.name).font(.title3.weight(.semibold))
                    TrainingGarminLabel(key: ex.key, name: ex.name)
                }
                Spacer(minLength: 4)
                TrainingGuideButton(key: ex.key, name: ex.name)
            }
            Text(facts(ex)).font(.subheadline).foregroundStyle(.secondary)
            if let cue = ex.cue, !cue.isEmpty {
                Label(cue, systemImage: "lightbulb").font(.callout).foregroundStyle(.secondary)
            }
            Grid(horizontalSpacing: 10, verticalSpacing: 8) {
                GridRow {
                    Text("#").frame(width: 24)
                    Text("kg")
                    Text(tr("powt.", "reps"))
                    Color.clear.gridCellUnsizedAxes([.horizontal, .vertical])
                }
                .font(.caption).foregroundStyle(.secondary)
                ForEach(Array(ex.sets.enumerated()), id: \.element.id) { index, set in
                    GridRow {
                        Text("\(index + 1)").monospacedDigit().foregroundStyle(.secondary).frame(width: 24)
                        field(text: binding(ex.id, set, \.kg) { store.draft?.update(exercise: ex.id, set: set.id, kg: $0) },
                              label: tr("\(ex.name), seria \(index + 1), kg", "\(ex.name), set \(index + 1), kg"), done: set.done)
                        field(text: binding(ex.id, set, \.reps) { store.draft?.update(exercise: ex.id, set: set.id, reps: $0) },
                              label: tr("\(ex.name), seria \(index + 1), powtórzenia", "\(ex.name), set \(index + 1), reps"), done: set.done)
                        Button {
                            store.draft?.update(exercise: ex.id, set: set.id, done: !set.done)
                        } label: {
                            Image(systemName: set.done ? "checkmark.circle.fill" : "circle")
                                .font(.title)
                                .foregroundStyle(set.done ? Color.green : Color.secondary)
                                .frame(minWidth: 44, minHeight: 36)
                                .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                        .accessibilityLabel(tr("Seria \(index + 1) zrobiona", "Set \(index + 1) done"))
                        .accessibilityAddTraits(set.done ? .isSelected : [])
                    }
                }
            }
            HStack {
                Button(tr("+ seria", "+ set")) {
                    edit(ex.id) { e in
                        e.sets.append(TrainingDraftSet(kg: e.sets.last?.kg ?? "", reps: e.sets.last?.reps ?? ""))
                    }
                }
                if !ex.sets.isEmpty {
                    Button(tr("− seria", "− set")) { edit(ex.id) { _ = $0.sets.popLast() } }
                }
            }
            .buttonStyle(.borderless)
        }
    }

    private func facts(_ ex: TrainingDraftExercise) -> String {
        var parts = [tr("Cel \(ex.target)", "Target \(ex.target)"),
                     ex.last.map { tr("ostatnio \($0)", "last \($0)") } ?? tr("pierwszy raz", "first time")]
        if let rest = ex.restS, rest > 0 { parts.append(TrainingLabels.rest(rest)) }
        return parts.joined(separator: " · ")
    }

    private func field(text: Binding<String>, label: String, done: Bool) -> some View {
        TextField(Fmt.dash, text: text)
            .textFieldStyle(.plain)
            .multilineTextAlignment(.center)
            .font(.title3.weight(.semibold))
            .monospacedDigit()
            .decimalInput()
            .padding(.vertical, 7)
            .background(done ? Color.green.opacity(0.12) : Theme.fill, in: RoundedRectangle(cornerRadius: 10))
            .accessibilityLabel(label)
    }

    private func binding(_ exercise: UUID, _ set: TrainingDraftSet, _ path: KeyPath<TrainingDraftSet, String>,
                         write: @escaping (String) -> Void) -> Binding<String> {
        Binding(get: {
            store.draft?.exercises.first { $0.id == exercise }?.sets.first { $0.id == set.id }?[keyPath: path] ?? ""
        }, set: write)
    }

    private func edit(_ exercise: UUID, _ change: (inout TrainingDraftExercise) -> Void) {
        guard let i = store.draft?.exercises.firstIndex(where: { $0.id == exercise }) else { return }
        change(&store.draft!.exercises[i])
    }

    private var addRow: some View {
        Card {
            HStack {
                TextField(tr("Dodaj ćwiczenie", "Add exercise"), text: $added)
                    .textFieldStyle(.roundedBorder)
                    .onSubmit(addExercise)
                Button(tr("Dodaj", "Add"), action: addExercise)
                    .buttonStyle(.bordered)
                    .disabled(added.trimmingCharacters(in: .whitespaces).isEmpty)
            }
        }
    }

    private func addExercise() {
        let name = added.trimmingCharacters(in: .whitespaces)
        guard !name.isEmpty else { return }
        store.draft?.exercises.append(TrainingDraftExercise(name: name, target: tr("dowolnie", "any"), sets: [TrainingDraftSet()]))
        added = ""
    }

    private func summary(_ draft: TrainingDraft) -> some View {
        Card(tr("Podsumowanie", "Summary")) {
            Text(tr("Jak ciężko? (RPE)", "How hard? (RPE)")).font(.subheadline).foregroundStyle(.secondary)
            HStack(spacing: 4) {
                ForEach(1...10, id: \.self) { n in
                    Button { store.draft?.rpe = draft.rpe == n ? nil : n } label: {
                        Text("\(n)")
                            .font(.subheadline.weight(.semibold))
                            .frame(maxWidth: .infinity, minHeight: 34)
                            .background(draft.rpe == n ? Color.accentColor : Theme.fill, in: RoundedRectangle(cornerRadius: 8))
                            .foregroundStyle(draft.rpe == n ? Color.white : Color.primary)
                    }
                    .buttonStyle(.plain)
                    .accessibilityAddTraits(draft.rpe == n ? .isSelected : [])
                }
            }
            TextField(tr("Czas (min), puste = ze stopera", "Duration (min), empty = stopwatch"),
                      text: Binding(get: { store.draft?.duration ?? "" }, set: { store.draft?.duration = $0 }))
                .textFieldStyle(.roundedBorder)
                .decimalInput()
            TextField(tr("Notatka", "Note"), text: Binding(get: { store.draft?.notes ?? "" }, set: { store.draft?.notes = $0 }), axis: .vertical)
                .textFieldStyle(.roundedBorder)
                .lineLimit(2...5)
            if draft.doneSets == 0 {
                Text(tr("Odhacz przynajmniej jedną serię.", "Tick off at least one set."))
                    .font(.caption).foregroundStyle(.secondary)
            }
            Button(action: finish) {
                Text(action.busy ? tr("Zapisuję…", "Saving…") : tr("Zakończ i zapisz", "Finish and save")).frame(maxWidth: .infinity)
            }
            .buttonStyle(.borderedProminent)
            .controlSize(.large)
            .disabled(action.busy || draft.doneSets == 0)
            Button(tr("Porzuć trening", "Discard workout"), role: .destructive) { confirmDiscard = true }
                .buttonStyle(.borderless)
                .frame(maxWidth: .infinity)
                .disabled(action.busy)
                .confirmationDialog(tr("Porzucić ten trening?", "Discard this workout?"), isPresented: $confirmDiscard, titleVisibility: .visible) {
                    Button(tr("Porzuć", "Discard"), role: .destructive) {
                        isPresented = false
                        store.draft = nil
                    }
                }
        }
    }

    private func finish() {
        guard let request = store.draft?.request, !request.sets.isEmpty else { return }
        let api = session.api
        action.run { _ = try await api.addWorkout(request) } then: {
            isPresented = false
            store.draft = nil
            session.reloadData()
        }
    }
}

/// Countdown started by ticking a set; buzzes where the device can.
private struct TrainingRestBar: View {
    @ObservedObject private var store = TrainingDraftStore.shared
    @State private var finished = 0
    /// Hidden a while after the countdown ran out.
    @State private var expired: Date?

    var body: some View {
        // a stack that always exists, so the task and the haptics are never detached
        VStack(spacing: 0) {
            if let draft = store.draft, let end = draft.restEnd, expired != end, end.timeIntervalSinceNow > -15 {
                TimelineView(.periodic(from: .now, by: 0.5)) { context in
                    bar(draft, end: end, left: end.timeIntervalSince(context.date))
                }
            }
        }
        .sensoryFeedback(.success, trigger: finished)
        .task(id: store.draft?.restEnd) {
            guard let end = store.draft?.restEnd else { return }
            do {
                if end.timeIntervalSinceNow > 0 {
                    try await Task.sleep(for: .seconds(end.timeIntervalSinceNow))
                    finished += 1
                }
                try await Task.sleep(for: .seconds(max(0, end.timeIntervalSinceNow + 15)))
                expired = end
            } catch {}
        }
    }

    private func bar(_ draft: TrainingDraft, end: Date, left: TimeInterval) -> some View {
        let over = left <= 0
        let total = Double(draft.restTotal ?? TrainingDraft.defaultRest)
        return HStack(spacing: 10) {
            ZStack {
                Circle().stroke(Theme.fill, lineWidth: 5)
                Circle()
                    .trim(from: 0, to: over ? 1 : min(1, left / max(1, total)))
                    .stroke(over ? Color.green : Color.blue, style: StrokeStyle(lineWidth: 5, lineCap: .round))
                    .rotationEffect(.degrees(-90))
                if over {
                    Image(systemName: "checkmark").foregroundStyle(.green)
                } else {
                    Text(trainingClock(left)).font(.caption.weight(.semibold)).monospacedDigit()
                }
            }
            .frame(width: 50, height: 50)
            VStack(alignment: .leading, spacing: 1) {
                Text(over ? tr("Przerwa skończona", "Rest is over") : tr("Przerwa", "Rest")).font(.subheadline.weight(.semibold))
                Text(draft.nextExercise ?? tr("ostatnia seria za Tobą", "that was the last set"))
                    .font(.caption).foregroundStyle(.secondary).lineLimit(1)
            }
            Spacer(minLength: 4)
            if !over {
                Button("−15") { shift(-15) }.fixedSize().accessibilityLabel(tr("Skróć o 15 sekund", "15 seconds less"))
            }
            Button("+15") { shift(15) }.fixedSize().accessibilityLabel(tr("Wydłuż o 15 sekund", "15 seconds more"))
            Button(over ? "OK" : tr("Pomiń", "Skip")) { store.draft?.restEnd = nil }
                .fixedSize()
        }
        .buttonStyle(.bordered)
        .padding(12)
        .frame(maxWidth: Theme.contentWidth)
        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: Theme.radius, style: .continuous))
        .padding(.horizontal)
        .padding(.bottom, 6)
    }

    private func shift(_ seconds: Int) {
        guard let end = store.draft?.restEnd else { return }
        store.draft?.restEnd = max(Date(), end).addingTimeInterval(TimeInterval(seconds))
        store.draft?.restTotal = max(15, (store.draft?.restTotal ?? TrainingDraft.defaultRest) + seconds)
    }
}
