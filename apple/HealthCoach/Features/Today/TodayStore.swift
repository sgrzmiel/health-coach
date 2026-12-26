import SwiftUI

/// Data behind the Today screen. Each part loads on its own; a failed reload keeps what was there.
@MainActor
final class TodayStore: ObservableObject {
    @Published private(set) var today: Today?
    @Published private(set) var error: String?
    @Published private(set) var meals: MealsDay?
    @Published private(set) var mealsError: String?
    @Published private(set) var weight: WeightData?
    @Published private(set) var plan: Plan?
    @Published private(set) var targets: [Target]?
    @Published private(set) var sleep: SleepData?
    @Published private(set) var performance: Performance?
    @Published private(set) var performanceError: String?
    @Published private(set) var bp: BpData?
    @Published private(set) var journal: Journal?
    @Published private(set) var movement: Movement?
    @Published private(set) var done: [Activity] = []

    func load(_ api: APIClient) async {
        async let core: Void = loadCore(api)
        async let food: Void = loadMeals(api)
        async let w = try? await api.weight(days: 60)
        async let p = try? await api.plan()
        async let t = try? await api.targets()
        async let s = try? await api.sleep(days: 14)
        async let perf: Void = loadPerformance(api)
        async let pressure = try? await api.bp(days: 30)
        async let notes: Void = loadJournal(api)

        let (nw, np, nt, ns, nbp) = await (w, p, t, s, pressure)
        _ = await (core, food, perf, notes)
        guard !Task.isCancelled else { return }
        if let nw { weight = nw }
        if let np { plan = np }
        if let nt { targets = nt }
        if let ns { sleep = ns }
        if let nbp { bp = nbp }
    }

    /// Today's numbers and the step counters: the parts that change when the watch data is re-read.
    func loadCore(_ api: APIClient) async {
        async let week = try? await api.movement(period: .week)
        async let recent = try? await api.activities(days: 2)
        do {
            let loaded = try await api.today()
            if !Task.isCancelled { today = loaded; error = nil }
        } catch {
            if !Task.isCancelled { self.error = error.localizedDescription }
        }
        if let week = await week, !Task.isCancelled { movement = week }
        if let recent = await recent, !Task.isCancelled {
            done = recent.filter { $0.date == Day.today }.sorted { ($0.start_time ?? "") < ($1.start_time ?? "") }
        }
    }

    func loadJournal(_ api: APIClient) async {
        if let loaded = try? await api.journal(date: Day.today), !Task.isCancelled { journal = loaded }
    }

    private func loadMeals(_ api: APIClient) async {
        do {
            let loaded = try await api.meals(date: Day.today)
            if !Task.isCancelled { meals = loaded; mealsError = nil }
        } catch {
            if !Task.isCancelled { mealsError = error.localizedDescription }
        }
    }

    private func loadPerformance(_ api: APIClient) async {
        do {
            let loaded = try await api.performance()
            if !Task.isCancelled { performance = loaded; performanceError = nil }
        } catch {
            if !Task.isCancelled { performanceError = error.localizedDescription }
        }
    }
}
