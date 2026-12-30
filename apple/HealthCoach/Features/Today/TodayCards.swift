import Charts
import SwiftUI

// MARK: Readiness

/// 270-degree gauge; `band` marks a target range on the same scale.
private struct TodayGauge<Center: View>: View {
    let value: Double
    let max: Double
    let color: Color
    let size: CGFloat
    var band: (Double, Double)? = nil
    @ViewBuilder let center: Center

    private func part(_ v: Double) -> CGFloat { CGFloat(min(1, Swift.max(0, v / max))) * 0.75 }

    var body: some View {
        let width = size * 0.085
        ZStack {
            Group {
                Circle().trim(from: 0, to: 0.75)
                    .stroke(color.opacity(0.18), style: StrokeStyle(lineWidth: width, lineCap: .round))
                Circle().trim(from: 0, to: Swift.max(0.003, part(value)))
                    .stroke(color.gradient, style: StrokeStyle(lineWidth: width, lineCap: .round))
                if let band {
                    Circle().trim(from: part(band.0), to: part(band.1))
                        .stroke(Color.primary.opacity(0.7), lineWidth: 2)
                        .padding(-width / 2 - 3)
                }
            }
            .rotationEffect(.degrees(135))
            center
        }
        .padding(width / 2 + 4)
        .frame(width: size, height: size)
    }
}

private struct TodayDial<Center: View>: View {
    let title: String
    let detail: String
    let gauge: TodayGauge<Center>
    var body: some View {
        VStack(spacing: 2) {
            gauge
            HStack(spacing: 3) { Text(title).font(.subheadline.weight(.semibold)); TodayChevron() }
            Text(detail).font(.caption).foregroundStyle(.secondary)
        }
        .frame(maxWidth: .infinity)
        .contentShape(Rectangle())
        .accessibilityElement(children: .combine)
    }
}

/// The verdict first, then the scores that are actually known.
struct TodayHeroCard: View {
    let today: Today
    let performance: Performance?
    let error: String?

    private var known: Bool {
        performance?.recovery.score != nil || performance?.strain.score != nil || performance?.sleep.performance_pct != nil
    }

    var body: some View {
        let verdict = today.readiness.verdict
        Card {
            NavigationLink { FormScoreScreen(kind: .recovery) } label: {
                VStack(alignment: .leading, spacing: 8) {
                    if verdict != .unknown {
                        Label(verdict.word, systemImage: verdict.icon)
                            .font(.subheadline.weight(.semibold))
                            .padding(.horizontal, 10).padding(.vertical, 5)
                            .foregroundStyle(verdict.color)
                            .background(verdict.color.opacity(0.15), in: Capsule())
                    }
                    Text(today.readiness.title).font(.title2.weight(.bold)).multilineTextAlignment(.leading)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)

            if known, let performance {
                dials(performance)
            } else {
                Text(error ?? performance?.recovery.summary ?? today.readiness.reasons.joined(separator: " · "))
                    .font(.subheadline).foregroundStyle(.secondary)
            }
            if let date = performance?.data_date, date != today.date {
                Text(tr("Dane z zegarka z \(Fmt.shortDate(date))", "Watch data from \(Fmt.shortDate(date))"))
                    .font(.caption).foregroundStyle(.secondary)
            }
        }
    }

    @ViewBuilder private func dials(_ p: Performance) -> some View {
        HStack(alignment: .bottom, spacing: 4) {
            if let pct = p.sleep.performance_pct {
                NavigationLink { TodaySleepScreen() } label: {
                    TodayDial(title: tr("Sen", "Sleep"), detail: p.sleep.slept_h == nil ? " " : TodayText.hours(p.sleep.slept_h),
                              gauge: TodayGauge(value: pct, max: 100, color: TodayPalette.sleep, size: 92) {
                        Text("\(Fmt.int(pct))%").font(.system(.title3, design: .rounded).weight(.bold))
                    })
                }
                .buttonStyle(.plain)
            }
            if let score = p.recovery.score {
                let band = p.recovery.band
                NavigationLink { FormScoreScreen(kind: .recovery) } label: {
                    TodayDial(title: tr("Regeneracja", "Recovery"),
                              detail: p.recovery.parts.contains { $0.score == nil } ? tr("ocena niepełna", "partial score") : tr("z nocy", "overnight"),
                              gauge: TodayGauge(value: score, max: 100, color: band?.color ?? .gray, size: 120) {
                        VStack(spacing: 0) {
                            Text(Fmt.int(score)).font(.system(.largeTitle, design: .rounded).weight(.bold))
                            if let band, band != .unknown {
                                Text(band == .green ? tr("Wysoka", "High") : band == .yellow ? tr("Średnia", "Medium") : tr("Niska", "Low"))
                                    .font(.caption2.weight(.semibold)).foregroundStyle(.secondary)
                            }
                        }
                    })
                }
                .buttonStyle(.plain)
            }
            if let score = p.strain.score {
                let target: (Double, Double)? = p.strain.target_low.flatMap { low in p.strain.target_high.map { (low, $0) } }
                NavigationLink { FormScoreScreen(kind: .strain) } label: {
                    TodayDial(title: tr("Obciążenie", "Strain"),
                              detail: target.map { tr("cel", "target") + " \(Fmt.num($0.0))–\(Fmt.num($0.1))" } ?? tr("bez celu", "no target"),
                              gauge: TodayGauge(value: score, max: 21, color: TodayPalette.strain, size: 92, band: target) {
                        Text(Fmt.dec(score)).font(.system(.title3, design: .rounded).weight(.bold))
                    })
                }
                .buttonStyle(.plain)
            }
        }
    }
}

// MARK: Plan, energy, food, steps

/// What the weekly plan says for today; the session itself is one tap away.
/// Everything recorded today, not only what was planned: training first, walks in one line.
struct TodayDoneCard: View {
    let activities: [Activity]

    var body: some View {
        let training = activities.filter { !$0.trainingIsWalk }
            .sorted { ($0.trainingRank, $0.start_time ?? "") < ($1.trainingRank, $1.start_time ?? "") }
        let walks = activities.filter(\.trainingIsWalk)
        let minutes = training.compactMap(\.duration_min).reduce(0, +)
        SectionLink(.training, onSwitch: { UserDefaults.standard.set("history", forKey: "trainingSection") }) {
            Card {
                VStack(alignment: .leading, spacing: 10) {
                    HStack {
                        Text(tr("Zrobione dziś", "Done today")).font(.headline)
                        Spacer()
                        if minutes > 0 { Text("\(Int(minutes.rounded())) min").font(.subheadline).foregroundStyle(.secondary) }
                        TodayChevron()
                    }
                    ForEach(training) { a in
                        HStack(spacing: 10) {
                            Image(systemName: symbol(a.sport)).frame(width: 24).foregroundStyle(.green)
                            VStack(alignment: .leading, spacing: 1) {
                                Text(a.name ?? a.sport).font(.subheadline)
                                Text(detail(a)).font(.caption).foregroundStyle(.secondary)
                            }
                            Spacer(minLength: 0)
                        }
                    }
                    if !walks.isEmpty {
                        HStack(spacing: 10) {
                            Image(systemName: "figure.walk").frame(width: 24)
                            Text(trainingWalkSummary(walks))
                            Spacer(minLength: 0)
                        }
                        .font(.caption).foregroundStyle(.secondary)
                    }
                }
            }
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
    }

    private func symbol(_ sport: String) -> String {
        if sport.contains("strength") { return "dumbbell" }
        if sport.contains("walk") || sport.contains("hik") { return "figure.walk" }
        if sport.contains("run") { return "figure.run" }
        if sport.contains("cycl") || sport.contains("bik") { return "bicycle" }
        return "figure.mixed.cardio"
    }

    private func detail(_ a: Activity) -> String {
        [a.start_time.map { String($0.suffix($0.count > 10 ? $0.count - 11 : $0.count).prefix(5)) },
         a.duration_min.map { "\(Int($0.rounded())) min" },
         a.distance_km.flatMap { $0 > 0 ? String(format: "%.1f km", locale: Locale.current, $0) : nil },
         a.calories.flatMap { $0 > 0 ? "\(Int($0)) kcal" : nil }]
            .compactMap { $0 }.joined(separator: " · ")
    }
}

struct TodayPlanCard: View {
    let plan: Plan?
    let date: String
    @AppStorage(TrainingFocusStore.key) private var storedFocus = ""

    var body: some View {
        let day = plan?.days.first { $0.date == date }
        let kind = day?.kind ?? .strength
        let meta: String = day.map { d in
            [d.duration_min.flatMap { $0 > 0 ? "\($0) min" : nil },
             d.zone.flatMap { $0 > 0 ? tr("strefa \($0)", "zone \($0)") : nil },
             d.actual ?? d.detail]
                .compactMap { $0 }.filter { !$0.isEmpty }.joined(separator: " · ")
        } ?? ""
        // today's session is on the weekly view, whichever segment was open last
        SectionLink(.training, onSwitch: { UserDefaults.standard.set("week", forKey: "trainingSection") }) {
            Card {
                HStack(spacing: 12) {
                    TodayIcon(name: icon(kind), color: color(kind), size: 44)
                    VStack(alignment: .leading, spacing: 2) {
                        Text(day?.status == .done ? tr("Plan na dziś · zrobione", "Today's plan · done") : tr("Plan na dziś", "Today's plan"))
                            .font(.caption).foregroundStyle(.secondary)
                        Text(day?.title ?? tr("Trening", "Training")).font(.headline)
                        if !meta.isEmpty { Text(meta).font(.subheadline).foregroundStyle(.secondary).lineLimit(2) }
                        if day?.kind == .strength, day?.status != .done, let variant {
                            Text(tr("Wariant na dziś: \(variant)", "Today's variant: \(variant)"))
                                .font(.caption.weight(.semibold)).foregroundStyle(.orange)
                        }
                    }
                    Spacer(minLength: 4)
                    if day?.kind == .strength, day?.status != .done {
                        Text(tr("Otwórz", "Open")).font(.subheadline.weight(.semibold))
                            .padding(.horizontal, 12).padding(.vertical, 6)
                            .foregroundStyle(.white).background(Color.accentColor, in: Capsule())
                    } else {
                        TodayChevron()
                    }
                }
            }
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
    }

    /// The variant picked under Training, if it is not the full session.
    private var variant: String? {
        switch TrainingFocusStore.focus(from: storedFocus) {
        case .full, .unknown: return nil
        case .no_legs: return tr("bez nóg", "no legs")
        case .upper: return tr("góra", "upper body")
        case .legs: return tr("nogi", "legs")
        case .core: return "core"
        case .short: return tr("krótki", "short")
        case .light: return tr("lekki", "light")
        }
    }

    private func icon(_ kind: PlanKind) -> String {
        switch kind {
        case .strength, .unknown: return "dumbbell"
        case .cardio: return "bicycle"
        case .walk: return "figure.walk"
        case .rest: return "moon"
        }
    }
    private func color(_ kind: PlanKind) -> Color {
        switch kind {
        case .strength, .unknown: return TodayPalette.strength
        case .cardio: return TodayPalette.strain
        case .walk: return TodayPalette.move
        case .rest: return TodayPalette.sleep
        }
    }
}

/// Energy out: what the watch has counted and where the day should end.
struct TodayBurnCard: View {
    let energy: Today.Energy
    let open: () -> Void

    var body: some View {
        let e = energy
        if e.burn_so_far_kcal != nil || e.predicted_burn_kcal != nil {
            // Same method as the watch; the budget also expects the usual rest-of-day movement.
            let watch = e.burn_override_kcal == nil ? e.burn_resting_kcal : nil
            Button(action: open) {
                Card {
                    HStack(alignment: .top, spacing: 12) {
                        TodayBigNumber(value: Fmt.int(e.burn_so_far_kcal),
                                       caption: e.burn_as_of.map { tr("kcal spalone do \($0)", "kcal burned by \($0)") } ?? tr("kcal spalone", "kcal burned"))
                        TodayBigNumber(value: Fmt.int(watch ?? e.predicted_burn_kcal),
                                       caption: e.burn_override_kcal != nil ? tr("na cały dzień (ręcznie)", "for the day (manual)")
                                        : watch != nil ? tr("do północy, jak na zegarku", "by midnight, as on the watch")
                                        : tr("prognoza na cały dzień", "forecast for the day"))
                        TodayChevron()
                    }
                    if let watch, let predicted = e.predicted_burn_kcal, predicted > watch {
                        Text(tr("Ze zwykłym ruchem do wieczora ok. \(Fmt.int(predicted)) kcal. Z tego liczę budżet.",
                                "With your usual movement until evening about \(Fmt.int(predicted)) kcal. The budget uses that."))
                            .font(.caption).foregroundStyle(.secondary)
                    }
                }
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityHint(tr("Bilans dnia i posiłki", "Daily balance and meals"))
        }
    }
}

/// Energy left and protein.
struct TodayFoodCard: View {
    let energy: Today.Energy
    let open: () -> Void

    var body: some View {
        let e = energy
        let over = (e.remaining_kcal ?? 0) < 0
        Button(action: open) {
            Card {
                HStack(alignment: .center, spacing: 14) {
                    VStack(spacing: 6) {
                        TodayBigNumber(value: Fmt.int(e.remaining_kcal.map { abs($0) } ?? e.eaten_kcal),
                                       caption: e.remaining_kcal == nil ? tr("kcal zjedzone", "kcal eaten")
                                        : over ? tr("kcal ponad budżet", "kcal over budget") : tr("kcal zostało", "kcal left"))
                        TodayMeter(label: tr("Zjedzone", "Eaten"), value: e.eaten_kcal, max: e.budget_kcal ?? e.eaten_kcal,
                                   color: over ? .orange : TodayPalette.eaten)
                    }
                    VStack(spacing: 6) {
                        TodayBigNumber(value: Fmt.int(e.protein_g), unit: "g",
                                       caption: tr("białka z \(Fmt.int(e.protein_target_g)) g", "of \(Fmt.int(e.protein_target_g)) g protein"))
                        TodayMeter(label: tr("Białko", "Protein"), value: e.protein_g, max: e.protein_target_g, color: TodayPalette.protein)
                    }
                    TodayChevron()
                }
            }
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityHint(tr("Bilans dnia i posiłki", "Daily balance and meals"))
    }
}

/// Steps and distance: today, and the week so far.
struct TodayWalkCard: View {
    let data: Movement

    var body: some View {
        TodayLinkCard(destination: { TodayMovementScreen() }) {
            HStack(spacing: 12) {
                TodayBigNumber(value: Fmt.int(data.today.steps),
                               caption: tr("kroków dziś", "steps today") + (data.today.km.map { " · \(Fmt.dec($0)) km" } ?? ""))
                TodayBigNumber(value: Fmt.dec(data.total.km), unit: "km", caption: tr("w tym tygodniu", "this week"))
                TodayChevron()
            }
        }
    }
}

// MARK: Quick add

struct TodayQuickLog: View {
    let today: Today
    let bp: BpData?
    let mealCount: Int
    let open: (TodaySheet) -> Void

    var body: some View {
        let last = bp?.readings.max { "\($0.date)\($0.time ?? "")" < "\($1.date)\($1.time ?? "")" }
        let weighedToday = today.weight.latest_date == today.date
        HStack(spacing: Theme.spacing) {
            tile(.bp, icon: "heart", color: TodayPalette.strength, label: tr("Ciśnienie", "Blood pressure"),
                 done: last?.date == today.date,
                 state: last.map { $0.date == today.date ? "\($0.sys)/\($0.dia)" : TodayText.relative($0.date) } ?? tr("brak pomiarów", "no readings"))
            tile(.weight, icon: "scalemass", color: TodayPalette.weight, label: tr("Waga", "Weight"),
                 done: weighedToday,
                 state: weighedToday ? "\(Fmt.dec(today.weight.latest_kg)) kg" : TodayText.relative(today.weight.latest_date))
            tile(.newMeal, icon: "fork.knife", color: TodayPalette.eaten, label: tr("Posiłek", "Meal"),
                 done: mealCount > 0,
                 state: mealCount > 0 ? tr("\(mealCount) dziś", "\(mealCount) today")
                    : today.energy.source == "fitatu" ? tr("z Fitatu", "from Fitatu") : tr("dodaj", "add"))
        }
        .fixedSize(horizontal: false, vertical: true)
        .accessibilityElement(children: .contain)
        .accessibilityLabel(tr("Szybkie dodawanie", "Quick add"))
    }

    private func tile(_ sheet: TodaySheet, icon: String, color: Color, label: String, done: Bool, state: String) -> some View {
        Button { open(sheet) } label: {
            VStack(alignment: .leading, spacing: 6) {
                HStack {
                    TodayIcon(name: icon, color: color, size: 32)
                    Spacer()
                    Image(systemName: "plus").font(.subheadline.weight(.semibold)).foregroundStyle(.secondary)
                }
                Text(label).font(.subheadline.weight(.semibold)).lineLimit(1).minimumScaleFactor(0.7)
                HStack(spacing: 3) {
                    if done { Image(systemName: "checkmark").foregroundStyle(.green) }
                    Text(state).lineLimit(1).minimumScaleFactor(0.7)
                }
                .font(.caption).foregroundStyle(.secondary)
            }
            .padding(12)
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
            .background(Theme.card, in: RoundedRectangle(cornerRadius: Theme.radius, style: .continuous))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
    }
}

// MARK: Overview rows

private struct TodayRow<Accessory: View>: View {
    let icon: String
    let color: Color
    let title: String
    let subtitle: String
    var value: String? = nil
    var note: String? = nil
    @ViewBuilder var accessory: Accessory

    var body: some View {
        HStack(spacing: 12) {
            TodayIcon(name: icon, color: color)
            VStack(alignment: .leading, spacing: 2) {
                Text(title).font(.body.weight(.medium))
                Text(subtitle).font(.caption).foregroundStyle(.secondary).lineLimit(2)
            }
            Spacer(minLength: 4)
            accessory
            if let value {
                VStack(alignment: .trailing, spacing: 2) {
                    Text(value).font(.body.weight(.semibold)).monospacedDigit()
                    if let note { Text(note).font(.caption2).foregroundStyle(.secondary) }
                }
            }
            TodayChevron()
        }
        .padding(.vertical, 8)
        .contentShape(Rectangle())
        .accessibilityElement(children: .combine)
    }
}

extension TodayRow where Accessory == EmptyView {
    init(icon: String, color: Color, title: String, subtitle: String, value: String? = nil, note: String? = nil) {
        self.init(icon: icon, color: color, title: title, subtitle: subtitle, value: value, note: note) { EmptyView() }
    }
}

private struct TodaySparkline: View {
    let values: [Double]
    var body: some View {
        Chart(Array(values.enumerated()), id: \.offset) { item in
            LineMark(x: .value("i", item.offset), y: .value("kg", item.element))
                .foregroundStyle(TodayPalette.weight)
                .interpolationMethod(.monotone)
        }
        .chartXAxis(.hidden)
        .chartYAxis(.hidden)
        .chartYScale(domain: .automatic(includesZero: false))
        .frame(width: 56, height: 26)
        .accessibilityHidden(true)
    }
}

/// Everything else, one tap away.
struct TodayOverviewCard: View {
    let today: Today
    @ObservedObject var store: TodayStore
    let openJournal: () -> Void

    var body: some View {
        Card {
            VStack(spacing: 0) {
                NavigationLink {
                    Screen(tr("Trendy", "Trends")) { HealthTrends() }
                } label: { weightRow }
                Divider()
                NavigationLink { TodaySleepScreen() } label: { sleepRow }
                let monitor = store.performance?.monitor ?? []
                let known = monitor.filter { $0.state != .unknown }
                if !known.isEmpty, !monitor.contains(where: { $0.state == .above || $0.state == .below }) {
                    Divider()
                    SectionLink(.health) {
                        TodayRow(icon: "heart", color: .green, title: tr("Monitor zdrowia", "Health monitor"),
                                 subtitle: tr("W Twojej normie", "All within your typical range"),
                                 value: "\(known.filter { $0.state == .in }.count)/\(known.count)")
                    }
                }
                Divider()
                SectionLink(.goals) { goalsRow }
                Divider()
                Button(action: openJournal) { journalRow }
                Divider()
                NavigationLink { FormReportScreen() } label: {
                    TodayRow(icon: "list.bullet", color: TodayPalette.sleep, title: tr("Raport tygodnia", "Weekly report"),
                             subtitle: tr("Sukcesy i jeden cel na dalej", "Wins and one next focus"))
                }
            }
            .buttonStyle(.plain)
        }
    }

    private var weightRow: some View {
        let w = today.weight
        let subtitle = today.goal.eta_date.map { tr("cel ok. \(Fmt.shortDate($0))", "goal around \(Fmt.shortDate($0))") }
            ?? w.change_30d_kg.map { tr("30 dni: \(Fmt.signed($0)) kg", "30 days: \(Fmt.signed($0)) kg") }
            ?? TodayText.relative(w.latest_date)
        let trend = store.weight?.points.compactMap { $0.trend_kg } ?? []
        return TodayRow(icon: "scalemass", color: TodayPalette.weight, title: tr("Waga", "Weight"), subtitle: subtitle,
                        value: w.trend_kg.map { "\(Fmt.dec($0)) kg" }, note: "trend") {
            if trend.count > 1 { TodaySparkline(values: trend) }
        }
    }

    private var sleepRow: some View {
        let last = store.sleep?.last
        let bedtime = store.performance?.sleep.recommended_bedtime
        return TodayRow(icon: "moon", color: TodayPalette.sleep, title: tr("Sen", "Sleep"),
                        subtitle: bedtime.map { tr("Dziś w łóżku o \($0)", "In bed by \($0) tonight") } ?? tr("Fazy i regularność", "Stages and regularity"),
                        value: last?.hours.map { TodayText.hours($0) }, note: last.map { Fmt.shortDate($0.date) })
    }

    private var goalsRow: some View {
        let active = store.targets?.filter { $0.status == .active } ?? []
        let behind = active.filter { $0.pace == .behind }.count
        let subtitle = behind > 0 ? tr("\(behind) poniżej tempa", "\(behind) behind pace")
            : !active.isEmpty ? plural(active.count, pl: ("{n} aktywny", "{n} aktywne", "{n} aktywnych"), en: ("{n} active", "{n} active"))
            : tr("Ustaw pierwszy cel", "Set your first goal")
        return TodayRow(icon: "target", color: TodayPalette.move, title: tr("Cele", "Goals"), subtitle: subtitle)
    }

    private var journalRow: some View {
        let items = store.journal?.items ?? []
        let filled = items.filter { $0.value != nil }.count
        return TodayRow(icon: "square.and.pencil", color: TodayPalette.protein, title: tr("Dziennik", "Journal"),
                        subtitle: filled > 0 ? tr("Uzupełnione: \(filled) z \(items.count)", "Filled in: \(filled) of \(items.count)")
                            : tr("Jak minął dzień?", "How was your day?"))
    }
}
