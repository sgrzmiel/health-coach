import SwiftUI

enum TodaySheet: Identifiable, Hashable {
    case food, newMeal, weight, bp, journal
    var id: Self { self }
}

/// "What should I do today and how am I doing" first; everything else one tap away.
struct TodayView: View {
    @EnvironmentObject private var session: AppSession
    @StateObject private var store = TodayStore()
    @StateObject private var sync = ActionRunner()
    @State private var syncResults: [SyncResult]?
    @State private var sheet: TodaySheet?

    var body: some View {
        Screen(AppSection.today.title) {
            if let today = store.today {
                if let error = store.error {
                    ErrorStateView(message: error) { session.reloadData() }
                }
                content(today)
            } else if let error = store.error {
                ErrorStateView(message: error) { session.reloadData() }
            } else {
                LoadingView()
            }
        }
        .toolbar {
            if let today = store.today {
                ToolbarItem(placement: .primaryAction) {
                    Button(action: runSync) {
                        if sync.busy {
                            ProgressView().controlSize(.small)
                        } else {
                            Image(systemName: "arrow.triangle.2.circlepath")
                                .foregroundStyle(TodayFreshness(today.freshness).stale ? Color.orange : Color.accentColor)
                        }
                    }
                    .disabled(sync.busy)
                    .help(TodayFreshness(today.freshness).detail)
                    .accessibilityLabel(tr("Synchronizuj", "Sync") + ". " + TodayFreshness(today.freshness).detail)
                }
            }
        }
        .task(id: session.dataVersion) { await store.load(session.api) }
        .task {
            // Watch data for today goes stale within hours: re-read just today when the screen opens.
            if (try? await session.api.refreshToday())?.refreshed == true { await store.loadCore(session.api) }
        }
        .sheet(item: $sheet, onDismiss: { Task { await store.loadJournal(session.api) } }) { which in
            sheetView(which).environmentObject(session)
        }
        .actionAlert(sync)
    }

    private func runSync() {
        syncResults = nil
        sync.run {
            syncResults = try await session.api.sync().results
        } then: {
            session.reloadData()
        }
    }

    @ViewBuilder private func content(_ today: Today) -> some View {
        Text(Fmt.longDate(today.date))
            .font(.subheadline).foregroundStyle(.secondary)
            .frame(maxWidth: .infinity, alignment: .leading)

        freshnessSection(TodayFreshness(today.freshness))

        if today.mode != .normal {
            SectionLink(.settings) {
                Badge(text: tr("Tryb: \(today.mode.name)", "Mode: \(today.mode.name)"), color: .orange)
            }
            .buttonStyle(.plain)
            .frame(maxWidth: .infinity, alignment: .leading)
        }

        TodayHeroCard(today: today, performance: store.performance, error: store.performanceError)
        if today.insight.tone == .warn { insight(today) }
        monitorAlert
        TodayPlanCard(plan: store.plan, date: today.date)
        if !store.done.isEmpty { TodayDoneCard(activities: store.done) }
        WorkoutReviewsCard(days: 2)
        TodayBurnCard(energy: today.energy) { sheet = .food }
        TodayFoodCard(energy: today.energy) { sheet = .food }
        if let movement = store.movement { TodayWalkCard(data: movement) }
        TodayQuickLog(today: today, bp: store.bp, mealCount: store.meals?.meals.count ?? 0) { sheet = $0 }
        TodayOverviewCard(today: today, store: store) { sheet = .journal }
        if today.insight.tone != .warn { insight(today) }
    }

    private func insight(_ today: Today) -> some View {
        TodayInsightCard(title: today.insight.title, text: today.insight.body, tone: today.insight.tone)
    }

    /// Fresh data stays silent (the toolbar button says when); only old data takes space.
    @ViewBuilder private func freshnessSection(_ fresh: TodayFreshness) -> some View {
        if fresh.stale {
            Card {
                HStack(spacing: 12) {
                    TodayIcon(name: "exclamationmark.triangle", color: .orange)
                    VStack(alignment: .leading, spacing: 2) {
                        Text(fresh.title).font(.subheadline.weight(.semibold))
                        Text(fresh.detail).font(.caption).foregroundStyle(.secondary)
                    }
                    Spacer(minLength: 4)
                    Button(sync.busy ? tr("Trwa…", "Syncing…") : tr("Synchronizuj", "Sync"), action: runSync)
                        .buttonStyle(.bordered)
                        .disabled(sync.busy)
                }
            }
        }
        if let results = syncResults {
            Card {
                if results.isEmpty {
                    Text(tr("Brak połączonych źródeł.", "No connected sources.")).font(.subheadline)
                }
                ForEach(results) { r in
                    Label {
                        Text("\(TodayText.source(r.source)): \(r.message)").font(.subheadline)
                    } icon: {
                        Image(systemName: r.ok ? "checkmark.circle" : "exclamationmark.circle")
                            .foregroundStyle(r.ok ? Color.green : Color.orange)
                    }
                }
            }
        }
    }

    @ViewBuilder private var monitorAlert: some View {
        let monitor = store.performance?.monitor ?? []
        let out = monitor.filter { $0.state == .above || $0.state == .below }
        if !out.isEmpty {
            let known = monitor.filter { $0.state != .unknown }
            let inRange = known.filter { $0.state == .in }.count
            let items = out.map(\.label).joined(separator: ", ")
            SectionLink(.health) {
                Card {
                    HStack(spacing: 12) {
                        TodayIcon(name: "exclamationmark.triangle", color: .orange)
                        VStack(alignment: .leading, spacing: 2) {
                            Text(tr("Monitor zdrowia: \(inRange)/\(known.count) w normie", "Health monitor: \(inRange)/\(known.count) in range"))
                                .font(.subheadline.weight(.semibold))
                            Text(tr("Poza normą: \(items)", "Out of range: \(items)")).font(.caption).foregroundStyle(.secondary)
                        }
                        Spacer(minLength: 4)
                        TodayChevron()
                    }
                }
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
        }
    }

    @ViewBuilder private func sheetView(_ which: TodaySheet) -> some View {
        switch which {
        case .food: TodayFoodSheet(store: store)
        case .newMeal: MealEditor(meal: nil)
        case .weight:
            if let date = store.today?.date {
                TodayNumberSheet(title: tr("Dzisiejsza waga", "Today's weight"),
                                 label: tr("Waga (kg), najlepiej rano na czczo", "Weight (kg), ideally in the morning before eating"), unit: "kg",
                                 initial: nil) { [session] v in
                    if let v { try await session.api.addWeight(date: date, kg: v) }
                }
            }
        case .bp: TodayBpSheet()
        case .journal: TodayJournalSheet()
        }
    }
}

/// Which sources are old, in words.
private struct TodayFreshness {
    let stale: Bool
    let title: String
    let detail: String

    init(_ items: [Freshness]) {
        let connected = items.filter(\.connected)
        let days = connected.map { $0.days_old ?? 999 }
        stale = connected.isEmpty || days.contains { $0 > 1 }
        let newest = days.min() ?? 999
        let late = connected.filter { ($0.days_old ?? 999) > 1 }.map(\.source.name).joined(separator: ", ")
        if connected.isEmpty {
            title = tr("Źródła niepołączone", "Sources not connected")
        } else if newest > 1 {
            title = newest == 999 ? tr("Brak pobranych danych", "No data fetched")
                : plural(newest, pl: ("Dane sprzed {n} dnia", "Dane sprzed {n} dni", "Dane sprzed {n} dni"),
                         en: ("Data is {n} day old", "Data is {n} days old"))
        } else {
            title = tr("Nieaktualne: \(late)", "Out of date: \(late)")
        }
        detail = items.map { "\($0.source.name) \($0.connected ? Fmt.ago($0.days_old) : tr("niepołączone", "not connected"))" }
            .joined(separator: " · ")
    }
}
