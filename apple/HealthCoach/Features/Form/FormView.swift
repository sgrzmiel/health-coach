import SwiftUI

/// Recovery, strain and sleep of the day, health monitor, journal and what it shows.
struct FormView: View {
    var body: some View {
        Screen(AppSection.form.title) {
            AsyncContent(load: { try await $0.performance() }) { perf, _ in
                Card { FormDials(performance: perf) }
                FormSleepCoachCard(sleep: perf.sleep)
                FormMonitorCard(items: perf.monitor)
            }
            FormJournalCard()
            FormInsightsCard()
            NavigationLink {
                FormReportScreen()
            } label: {
                Card {
                    HStack {
                        Label {
                            VStack(alignment: .leading, spacing: 2) {
                                Text(tr("Raport tygodnia", "Weekly report")).font(.headline)
                                Text(tr("Sukcesy i jeden cel na dalej", "Wins and one focus to carry on"))
                                    .font(.caption).foregroundStyle(.secondary)
                            }
                        } icon: {
                            Image(systemName: "list.bullet.rectangle")
                        }
                        Spacer()
                        Image(systemName: "chevron.right").font(.caption).foregroundStyle(.tertiary)
                    }
                    .contentShape(Rectangle())
                }
            }
            .buttonStyle(.plain)
        }
    }
}
