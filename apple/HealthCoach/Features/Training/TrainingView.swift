import SwiftUI

private enum TrainingSection: String, CaseIterable, Identifiable {
    case week, program, exercises, equipment, history
    var id: String { rawValue }
    var title: String {
        switch self {
        case .week: return tr("Tydzień", "Week")
        case .program: return tr("Program", "Program")
        case .exercises: return tr("Ćwiczenia", "Exercises")
        case .equipment: return tr("Sprzęt", "Gear")
        case .history: return tr("Historia", "History")
        }
    }
}

struct TrainingView: View {
    @EnvironmentObject private var session: AppSession
    @ObservedObject private var store = TrainingDraftStore.shared
    @AppStorage("trainingSection") private var sectionRaw = TrainingSection.week.rawValue
    @State private var logging = false
    /// Unsaved program changes survive switching between the segments.
    @State private var programEdits: [ProgramDay]?

    private var section: TrainingSection { TrainingSection(rawValue: sectionRaw) ?? .week }

    var body: some View {
        Screen(AppSection.training.title) {
            Picker(tr("Sekcja treningu", "Training section"), selection: $sectionRaw) {
                ForEach(TrainingSection.allCases) { Text($0.title).tag($0.rawValue) }
            }
            .pickerStyle(.segmented)
            .labelsHidden()

            if let draft = store.draft { resumeCard(draft) }

            switch section {
            case .week: TrainingWeekSection(onStart: start)
            case .program: TrainingProgramSection(edited: $programEdits, onStart: start)
            case .exercises: TrainingExercisesSection()
            case .equipment: TrainingEquipmentSection()
            case .history: TrainingHistorySection()
            }
        }
        .navigationDestination(isPresented: $logging) {
            TrainingLoggerView(isPresented: $logging)
        }
        .onAppear { store.activate(demo: session.isDemo) }
        .task(id: session.dataVersion) {
            await TrainingGarminStore.shared.load(api: session.api, scope: "\(session.isDemo) \(session.serverURL?.absoluteString ?? "")")
        }
    }

    /// Opens the logger; an unfinished workout always wins over a new one.
    private func start(_ workout: NextWorkout?) {
        store.activate(demo: session.isDemo)
        if store.draft == nil { store.draft = TrainingDraft(workout) }
        logging = true
    }

    private func resumeCard(_ draft: TrainingDraft) -> some View {
        Card {
            HStack(spacing: 12) {
                Image(systemName: "stopwatch").font(.title2).foregroundStyle(.tint)
                VStack(alignment: .leading, spacing: 2) {
                    Text(tr("Trening w toku", "Workout in progress")).font(.headline)
                    Text(draft.fullTitle).font(.subheadline).foregroundStyle(.secondary)
                }
                Spacer(minLength: 8)
                Button(tr("Wróć", "Resume")) { logging = true }
                    .buttonStyle(.borderedProminent)
            }
        }
    }
}
