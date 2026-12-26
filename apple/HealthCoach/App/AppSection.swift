import SwiftUI

enum AppSection: String, CaseIterable, Identifiable {
    case today, training, health, coach, goals, form, settings
    var id: String { rawValue }

    var title: String {
        switch self {
        case .today: return tr("Dziś", "Today")
        case .training: return tr("Trening", "Training")
        case .health: return tr("Zdrowie", "Health")
        case .coach: return "Coach"
        case .goals: return tr("Cele", "Goals")
        case .form: return tr("Forma", "Form")
        case .settings: return tr("Ustawienia", "Settings")
        }
    }

    /// Whether the shell can switch to it. On iOS, Form and Settings are pushed screens.
    var isTab: Bool {
        #if os(iOS)
        return self != .form && self != .settings
        #else
        return true
        #endif
    }

    var icon: String {
        switch self {
        case .today: return "sun.max"
        case .training: return "dumbbell"
        case .health: return "heart"
        case .coach: return "bubble.left.and.bubble.right"
        case .goals: return "target"
        case .form: return "waveform.path.ecg"
        case .settings: return "gearshape"
        }
    }

    /// The root view of a section. It is shown inside the shell's NavigationStack.
    @MainActor @ViewBuilder var view: some View {
        switch self {
        case .today: TodayView()
        case .training: TrainingView()
        case .health: HealthView()
        case .coach: CoachView()
        case .goals: GoalsView()
        case .form: FormView()
        case .settings: SettingsView()
        }
    }
}

/// A link to another section: switches the shell to it, or pushes it where it has no tab.
struct SectionLink<Label: View>: View {
    @EnvironmentObject private var session: AppSession
    private let section: AppSection
    private let label: Label
    private let onSwitch: () -> Void

    init(_ section: AppSection, onSwitch: @escaping () -> Void = {}, @ViewBuilder label: () -> Label) {
        self.section = section
        self.onSwitch = onSwitch
        self.label = label()
    }

    var body: some View {
        if section.isTab {
            Button {
                onSwitch()
                session.section = section
            } label: { label }
        } else {
            NavigationLink { section.view } label: { label }
        }
    }
}
