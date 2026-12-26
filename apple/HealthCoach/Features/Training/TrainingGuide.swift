import SwiftUI

/// Garmin names of all exercises: one request shared by every row.
@MainActor
final class TrainingGarminStore: ObservableObject {
    static let shared = TrainingGarminStore()
    @Published private(set) var index: GarminIndex?
    private var scope = ""

    func load(api: APIClient, scope: String) async {
        if scope != self.scope { index = nil; self.scope = scope }
        // a failed request is retried the next time the screen loads
        if let loaded = try? await api.garminIndex() { index = loaded }
    }

    /// Library key of an exercise known by key, by name or both.
    func key(_ key: String?, name: String) -> String? {
        guard let index else { return key }
        if let key, index.items[key] != nil || index.names.values.contains(key) { return key }
        return index.names[name.lowercased(with: Locale(identifier: "pl_PL"))]
    }

    func garmin(_ key: String?, name: String) -> GarminName? {
        self.key(key, name: name).flatMap { index?.items[$0] }
    }
}

/// The watch name, in the app language first.
struct TrainingGarminNames: View {
    let garmin: GarminName

    var body: some View {
        let en = AppLanguage.current == .en
        VStack(alignment: .leading, spacing: 0) {
            Text((garmin.approx == nil ? "" : "≈ ") + (en ? garmin.en : garmin.pl))
                .font(.caption)
                .foregroundStyle(.secondary)
            Text(en ? garmin.pl : garmin.en)
                .font(.caption2)
                .foregroundStyle(.tertiary)
        }
    }
}

struct TrainingGarminLabel: View {
    @ObservedObject private var store = TrainingGarminStore.shared
    let key: String?
    let name: String

    var body: some View {
        if let garmin = store.garmin(key, name: name) { TrainingGarminNames(garmin: garmin) }
    }
}

/// Opens the how-to of an exercise; hidden when the exercise is not in the library.
struct TrainingGuideButton: View {
    @ObservedObject private var store = TrainingGarminStore.shared
    let key: String?
    let name: String
    @State private var open = false

    var body: some View {
        if let resolved = store.key(key, name: name) {
            Button { open = true } label: {
                Image(systemName: "info.circle")
                    .font(.title3)
                    .frame(minWidth: 32, minHeight: 32)
                    .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .foregroundStyle(.tint)
            .accessibilityLabel(tr("\(name): jak wykonać", "\(name): how to do it"))
            .sheet(isPresented: $open) {
                TrainingSheet(title: name) {
                    ScrollView { TrainingGuideContent(key: resolved).padding() }
                        .background(Theme.background)
                }
            }
        }
    }
}

/// Photos, watch name, setup, steps and common mistakes.
struct TrainingGuideContent: View {
    let key: String

    var body: some View {
        AsyncContent(id: key, load: { try await $0.exerciseGuide(key: key) }) { guide, _ in
            TrainingGuideBody(guide: guide)
        }
    }
}

private struct TrainingGuideBody: View {
    let guide: ExerciseGuide

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.spacing) {
            if !guide.images.isEmpty { photos }
            Card(tr("W zegarku Garmin", "On your Garmin")) {
                if let garmin = guide.garmin {
                    TrainingGarminNames(garmin: garmin)
                    if garmin.approx != nil {
                        Text(tr("Najbliższe ćwiczenie, brak dokładnego.", "Closest exercise, no exact match."))
                            .font(.caption).foregroundStyle(.secondary)
                    }
                } else {
                    Text(tr("Brak przypisanej nazwy Garmina.", "No Garmin name assigned.")).foregroundStyle(.secondary)
                }
            }
            Card(tr("Jak wykonać", "How to do it")) {
                if let setup = guide.setup, !setup.isEmpty {
                    Text(tr("Ustawienie", "Setup")).font(.subheadline.weight(.semibold))
                    Text(setup)
                }
                if guide.steps.isEmpty {
                    Text(tr("Dla tego ćwiczenia nie ma jeszcze instrukcji.", "No instructions for this exercise yet."))
                        .foregroundStyle(.secondary)
                } else {
                    Text(tr("Wykonanie", "Steps")).font(.subheadline.weight(.semibold))
                    list(guide.steps) { "\($0 + 1)." }
                }
                if !guide.mistakes.isEmpty {
                    Text(tr("Częste błędy", "Common mistakes")).font(.subheadline.weight(.semibold))
                    list(guide.mistakes) { _ in "•" }
                }
                if let cue = guide.cue, !cue.isEmpty {
                    Label(cue, systemImage: "lightbulb").font(.callout).foregroundStyle(.secondary)
                }
            }
            if !guide.muscles.isEmpty {
                TrainingFlow { ForEach(guide.muscles, id: \.self) { Badge(text: $0) } }
            }
        }
    }

    private func list(_ items: [String], mark: @escaping (Int) -> String) -> some View {
        ForEach(Array(items.enumerated()), id: \.offset) { index, text in
            HStack(alignment: .firstTextBaseline, spacing: 8) {
                Text(mark(index)).foregroundStyle(.secondary).monospacedDigit()
                Text(text).fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    private var photos: some View {
        HStack(alignment: .top, spacing: Theme.spacing) {
            ForEach(Array(guide.images.enumerated()), id: \.offset) { index, address in
                AsyncImage(url: URL(string: address)) { phase in
                    switch phase {
                    case .success(let image):
                        image.resizable().scaledToFit()
                    case .failure:
                        Label(tr("Zdjęcie niedostępne", "Photo unavailable"), systemImage: "photo")
                            .font(.caption).foregroundStyle(.secondary).frame(height: 100)
                    default:
                        ProgressView().frame(maxWidth: .infinity, minHeight: 100)
                    }
                }
                .frame(maxWidth: .infinity)
                .clipShape(RoundedRectangle(cornerRadius: 12))
                .accessibilityLabel("\(guide.name): " + (index > 0 ? tr("pozycja końcowa", "end position") : tr("pozycja początkowa", "start position")))
            }
        }
    }
}
