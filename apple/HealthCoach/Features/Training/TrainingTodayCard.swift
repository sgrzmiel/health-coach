import SwiftUI

private struct TrainingTodayKey: Hashable {
    let dayId: String?
    let focus: Focus
    let version: Int
    let attempt: Int
}

/// The session for today: pick a variant, see the exercises, start logging or send it to the watch.
struct TrainingTodayCard: View {
    @EnvironmentObject private var session: AppSession
    @ObservedObject private var store = TrainingDraftStore.shared
    @StateObject private var send = ActionRunner()

    let dayId: String?
    let onStart: (NextWorkout?) -> Void

    @AppStorage(TrainingFocusStore.key) private var storedFocus = ""
    private var focus: Focus { TrainingFocusStore.focus(from: storedFocus) }
    @State private var workout: NextWorkout?
    /// The variant the shown workout was requested for; differs from `focus` while loading.
    @State private var loadedFocus: Focus?
    @State private var error: String?
    @State private var attempt = 0
    @State private var all = false

    private var stale: Bool { loadedFocus != focus }

    var body: some View {
        Card(tr("Dzisiejszy trening", "Today's workout")) {
            if let workout {
                content(workout)
            } else if let error {
                EmptyStateView(icon: "wifi.exclamationmark", text: error,
                               actionTitle: tr("Spróbuj ponownie", "Try again")) { attempt += 1 }
                Button(store.draft == nil ? tr("Zacznij pusty trening", "Start an empty workout") : tr("Wróć do treningu", "Resume workout")) {
                    onStart(nil)
                }
                .buttonStyle(.bordered)
            } else {
                LoadingView()
            }
        }
        .actionAlert(send)
        .task(id: TrainingTodayKey(dayId: dayId, focus: focus, version: session.dataVersion, attempt: attempt)) { await load() }
    }

    private func load() async {
        let wanted = focus
        do {
            let loaded = try await session.api.nextWorkout(dayId: dayId, focus: wanted)
            guard !Task.isCancelled else { return }
            workout = loaded
            loadedFocus = wanted
            error = nil
        } catch is CancellationError {
        } catch {
            if !Task.isCancelled {
                self.error = error.localizedDescription
                // never show one variant under another one's name
                if loadedFocus != wanted { workout = nil }
            }
        }
    }

    @ViewBuilder private func content(_ w: NextWorkout) -> some View {
        if let options = w.focus_options, !options.isEmpty {
            TrainingFlow {
                ForEach(options) { option in
                    TrainingChip(title: option.label, selected: option.key == focus) {
                        TrainingFocusStore.save(option.key)
                    }
                }
            }
            .accessibilityLabel(tr("Wariant treningu na dziś", "Workout variant for today"))
        }
        VStack(alignment: .leading, spacing: 6) {
            Text(w.title).font(.title3.weight(.semibold))
            if let note = w.focus_note, !note.isEmpty {
                Label(note, systemImage: "info.circle").font(.callout).foregroundStyle(.orange)
            }
        }
        .opacity(stale ? 0.5 : 1)

        Button { onStart(w) } label: {
            Label(store.draft == nil ? tr("Zacznij trening", "Start workout") : tr("Wróć do treningu w toku", "Resume workout in progress"),
                  systemImage: "play.fill").frame(maxWidth: .infinity)
        }
        .buttonStyle(.borderedProminent)
        .controlSize(.large)
        .disabled(stale)
        if let draft = store.draft {
            Text(tr("W toku: \(draft.fullTitle). Nowy wariant po zakończeniu lub porzuceniu.",
                    "In progress: \(draft.fullTitle). A new variant applies after you finish or discard it."))
                .font(.caption).foregroundStyle(.secondary)
        }

        VStack(alignment: .leading, spacing: 8) {
            ForEach(Array((all ? w.exercises : Array(w.exercises.prefix(5))).enumerated()), id: \.offset) { index, e in
                HStack(spacing: 10) {
                    Text("\(index + 1)").font(.caption.weight(.bold)).foregroundStyle(.secondary).frame(width: 18)
                    VStack(alignment: .leading, spacing: 1) {
                        Text(e.name).font(.body.weight(.medium))
                        Text(TrainingLabels.prescription(sets: e.sets, reps: e.reps, weight: e.weight_kg, rest: e.rest_s))
                            .font(.caption).foregroundStyle(.secondary)
                        TrainingGarminLabel(key: e.key, name: e.name)
                    }
                    Spacer(minLength: 4)
                    TrainingGuideButton(key: e.key, name: e.name)
                }
            }
            if w.exercises.isEmpty {
                Text(tr("Brak ćwiczeń w tym wariancie.", "No exercises in this variant.")).foregroundStyle(.secondary)
            }
            if w.exercises.count > 5 {
                Button(all ? tr("Zwiń", "Show less") : tr("Pokaż wszystkie (\(w.exercises.count))", "Show all (\(w.exercises.count))")) {
                    withAnimation { all.toggle() }
                }
                .buttonStyle(.borderless)
            }
            if !w.note.isEmpty {
                DisclosureGroup(tr("Dlaczego tak", "Why this")) {
                    Text(w.note).foregroundStyle(.secondary).frame(maxWidth: .infinity, alignment: .leading).padding(.top, 6)
                }
            }
        }
        .opacity(stale ? 0.5 : 1)

        Button {
            let api = session.api
            let dayId = w.day_id, focus = focus
            // the outcome itself is shown by the app's Garmin banner
            send.run { _ = try await api.sendToWatch(dayId: dayId, focus: focus) }
        } label: {
            Label(send.busy ? tr("Wysyłam…", "Sending…") : tr("Wyślij na zegarek", "Send to watch"), systemImage: "applewatch")
                .frame(maxWidth: .infinity)
        }
        .buttonStyle(.bordered)
        .controlSize(.large)
        .disabled(stale || send.busy || w.exercises.isEmpty)
    }
}
