import SwiftUI

let formStrainMax: Double = 21

func formBand(_ score: Double?) -> Band? {
    guard let score else { return nil }
    return score >= 67 ? .green : score >= 34 ? .yellow : .red
}
func formBandColor(_ band: Band?) -> Color { band?.color ?? .gray }
func formBandWord(_ band: Band) -> String {
    switch band {
    case .green: return tr("Wysoka", "High")
    case .yellow: return tr("Średnia", "Medium")
    case .red: return tr("Niska", "Low")
    case .unknown: return tr("Brak danych", "No data")
    }
}
func formBandIcon(_ band: Band) -> String {
    switch band {
    case .green: return "arrow.up"
    case .yellow: return "minus"
    case .red: return "arrow.down"
    case .unknown: return "info.circle"
    }
}
func formHours(_ hours: Double?) -> String { Fmt.duration(minutes: hours.map { $0 * 60 }) }
/// "Stress (1–5)" without the scale.
private func formPlainLabel(_ label: String) -> String {
    label.replacingOccurrences(of: #"\s*\(1.5\)"#, with: "", options: .regularExpression)
}

/// 270-degree gauge. `target` marks a range on the same scale; unknown is a dotted track.
struct FormDial<Center: View>: View {
    let label: String
    let value: Double?
    let max: Double
    let color: Color
    var size: CGFloat = 104
    var stroke: CGFloat = 9
    var target: (low: Double, high: Double)? = nil
    @ViewBuilder let center: Center

    private func clamp(_ v: Double) -> Double { Swift.max(0, Swift.min(1, v)) }

    var body: some View {
        ZStack {
            ring(from: 0, to: 0.75)
                .stroke(color.opacity(value == nil ? 0.55 : 0.18),
                        style: StrokeStyle(lineWidth: value == nil ? 2 : stroke, lineCap: .round,
                                           dash: value == nil ? [0.1, 6] : []))
                .padding(stroke / 2 + 4)
            if let value, value > 0 {
                ring(from: 0, to: Swift.max(0.003, clamp(value / max) * 0.75))
                    .stroke(color.gradient, style: StrokeStyle(lineWidth: stroke, lineCap: .round))
                    .padding(stroke / 2 + 4)
            }
            if let target {
                ring(from: clamp(target.low / max) * 0.75, to: clamp(target.high / max) * 0.75)
                    .stroke(Color.primary.opacity(0.7), style: StrokeStyle(lineWidth: 2.5))
                    .padding(1.5)
            }
            VStack(spacing: 0) { center }
        }
        .frame(width: size, height: size)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("\(label): \(value.map { Fmt.num($0) } ?? tr("brak danych", "no data"))")
    }

    private func ring(from: Double, to: Double) -> some Shape {
        Circle().trim(from: from, to: to).rotation(.degrees(135))
    }
}

/// The three scores of the day, recovery in the middle. A score without data is left out.
struct FormDials: View {
    let performance: Performance

    var body: some View {
        let rec = performance.recovery, strain = performance.strain, sleep = performance.sleep
        let target = formTarget(strain)
        if sleep.performance_pct == nil && rec.score == nil && strain.score == nil {
            EmptyStateView(icon: AppSection.form.icon, text: rec.summary)
        }
        HStack(alignment: .bottom, spacing: 8) {
            if let pct = sleep.performance_pct {
                NavigationLink {
                    TodaySleepScreen()
                } label: {
                    column(tr("Sen", "Sleep"), note: sleep.slept_h.map { formHours($0) } ?? "", link: true) {
                        FormDial(label: tr("Sen, procent potrzeby", "Sleep, percent of need"), value: pct, max: 100, color: .indigo, size: 92) {
                            Text("\(Fmt.int(pct))%").font(.title3.weight(.semibold))
                        }
                    }
                }
                .buttonStyle(.plain)
            }
            if let score = rec.score {
                NavigationLink {
                    FormScoreScreen(kind: .recovery)
                } label: {
                    column(tr("Regeneracja", "Recovery"),
                           note: rec.parts.contains { $0.score == nil } ? tr("ocena niepełna", "partial score") : tr("na 100", "out of 100"),
                           link: true) {
                        FormDial(label: tr("Regeneracja", "Recovery"), value: score, max: 100, color: formBandColor(rec.band), size: 126, stroke: 10) {
                            Text(Fmt.int(score)).font(.largeTitle.weight(.bold))
                            if let band = rec.band {
                                Label(formBandWord(band), systemImage: formBandIcon(band))
                                    .font(.caption2.weight(.semibold))
                                    .foregroundStyle(.secondary)
                            }
                        }
                    }
                }
                .buttonStyle(.plain)
            }
            if let score = strain.score {
                NavigationLink {
                    FormScoreScreen(kind: .strain)
                } label: {
                    column(tr("Obciążenie", "Strain"),
                           note: target.map { tr("cel ", "target ") + "\(Fmt.num($0.low))–\(Fmt.num($0.high))" } ?? tr("bez celu", "no target"),
                           link: true) {
                        FormDial(label: tr("Obciążenie", "Strain"), value: score, max: formStrainMax, color: .blue, size: 92, target: target) {
                            Text(Fmt.dec(score)).font(.title3.weight(.semibold))
                        }
                    }
                }
                .buttonStyle(.plain)
            }
        }
        .frame(maxWidth: .infinity)
    }

    private func column<Dial: View>(_ title: String, note: String, link: Bool = false, @ViewBuilder dial: () -> Dial) -> some View {
        VStack(spacing: 2) {
            dial()
            HStack(spacing: 2) {
                Text(title).font(.subheadline.weight(.semibold))
                if link { Image(systemName: "chevron.right").font(.caption2).foregroundStyle(.tertiary) }
            }
            Text(note).font(.caption).foregroundStyle(.secondary)
        }
        .lineLimit(1)
        .minimumScaleFactor(0.7)
        .frame(maxWidth: .infinity)
        .contentShape(Rectangle())
    }
}

func formTarget(_ s: Performance.Strain) -> (low: Double, high: Double)? {
    guard let low = s.target_low, let high = s.target_high else { return nil }
    return (low, high)
}

/// Tonight: how much sleep is needed, why, and when to be in bed.
struct FormSleepCoachCard: View {
    let sleep: Performance.SleepCoach

    var body: some View {
        if sleep.need_h != nil || sleep.recommended_bedtime != nil {
            Card(tr("Plan na dzisiejszą noc", "Plan for tonight")) {
                HStack {
                    time(tr("W łóżku o", "In bed by"), sleep.recommended_bedtime)
                    Image(systemName: "arrow.right").foregroundStyle(.secondary)
                    time(tr("Pobudka", "Wake up"), sleep.wake_time)
                }
                ForEach(sleep.need_parts.indices, id: \.self) { i in
                    HStack {
                        Text(sleep.need_parts[i].label).foregroundStyle(.secondary)
                        Spacer()
                        Text(formHours(sleep.need_parts[i].hours)).monospacedDigit()
                    }
                    .font(.subheadline)
                }
                Divider()
                HStack {
                    Text(tr("Potrzeba snu", "Sleep need")).fontWeight(.semibold)
                    Spacer()
                    Text(formHours(sleep.need_h)).fontWeight(.semibold).monospacedDigit()
                }
                if let pct = sleep.performance_pct {
                    Text(tr("Ostatnia noc: \(formHours(sleep.slept_h)), czyli \(Fmt.int(pct))% potrzeby.",
                            "Last night: \(formHours(sleep.slept_h)), \(Fmt.int(pct))% of need."))
                        .font(.caption).foregroundStyle(.secondary)
                }
            }
        }
    }

    private func time(_ label: String, _ value: String?) -> some View {
        VStack(spacing: 2) {
            Text(label).font(.caption).foregroundStyle(.secondary)
            Text(value ?? Fmt.dash).font(.title.weight(.semibold)).monospacedDigit()
        }
        .frame(maxWidth: .infinity)
        .accessibilityElement(children: .combine)
    }
}

/// Vital signs against the owner's own usual range.
struct FormMonitorCard: View {
    let items: [Performance.Monitor]

    var body: some View {
        let judged = items.filter { $0.state != .unknown }
        let within = judged.filter { $0.state == .in }.count
        let known = items.filter { $0.value != nil }
        let missing = items.filter { $0.value == nil }
        Card(tr("Monitor zdrowia", "Health monitor"), action: {
            if !judged.isEmpty {
                Badge(text: tr("\(within)/\(judged.count) w normie", "\(within)/\(judged.count) in range"),
                      color: within == judged.count ? .green : .orange)
            }
        }) {
            if known.isEmpty {
                EmptyStateView(icon: "info.circle", text: tr("Brak pomiarów do porównania.", "No readings to compare."))
            } else {
                LazyVGrid(columns: [GridItem(.adaptive(minimum: 130), spacing: Theme.spacing, alignment: .topLeading)],
                          alignment: .leading, spacing: Theme.spacing) {
                    ForEach(known) { tile($0) }
                }
                if !missing.isEmpty {
                    let names = missing.map(\.label).joined(separator: ", ")
                    Text(tr("Bez nowego pomiaru: \(names).", "No new reading: \(names)."))
                        .font(.caption).foregroundStyle(.secondary)
                }
            }
            Text(tr("Normy z Twoich własnych pomiarów. To nie jest diagnoza lekarska.",
                    "Ranges come from your own readings. This is not a medical diagnosis."))
                .font(.caption2).foregroundStyle(.secondary)
        }
    }

    private func tile(_ m: Performance.Monitor) -> some View {
        let out = m.state == .above || m.state == .below
        let state: (word: String, icon: String)
        switch m.state {
        case .in: state = (tr("w normie", "in range"), "checkmark")
        case .above: state = (tr("powyżej", "above"), "arrow.up")
        case .below: state = (tr("poniżej", "below"), "arrow.down")
        case .unknown: state = (tr("bez normy", "no range yet"), "minus")
        }
        return VStack(alignment: .leading, spacing: 2) {
            Text(m.label).font(.caption).foregroundStyle(.secondary).lineLimit(1)
            HStack(alignment: .firstTextBaseline, spacing: 3) {
                Text(Fmt.num(m.value)).font(.title3.weight(.semibold)).monospacedDigit()
                Text(m.unit).font(.caption).foregroundStyle(.secondary)
            }
            Label(state.word, systemImage: state.icon)
                .font(.caption.weight(.semibold))
                .foregroundStyle(out ? Color.orange : m.state == .in ? Color.green : Color.secondary)
            if let low = m.low, let high = m.high {
                Text(tr("norma \(Fmt.num(low)) do \(Fmt.num(high))", "range \(Fmt.num(low)) to \(Fmt.num(high))"))
                    .font(.caption2).foregroundStyle(.secondary)
            } else {
                Text(tr("norma w budowie", "range being built")).font(.caption2).foregroundStyle(.secondary)
            }
        }
        .padding(10)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(out ? Color.orange.opacity(0.1) : Theme.fill, in: RoundedRectangle(cornerRadius: 10))
        .accessibilityElement(children: .combine)
    }
}

/// Quick daily journal: a chip cycles yes, no, unanswered.
struct FormJournalCard: View {
    private enum When: Hashable { case yesterday, today }
    @State private var when = When.today

    private var date: String { when == .today ? Day.today : Day.adding(-1, to: Day.today) }

    var body: some View {
        Card(tr("Dziennik", "Journal")) {
            Picker(tr("Dzień dziennika", "Journal day"), selection: $when) {
                Text(tr("Wczoraj", "Yesterday")).tag(When.yesterday)
                Text(tr("Dziś", "Today")).tag(When.today)
            }
            .pickerStyle(.segmented)
            .labelsHidden()
            let day = date
            AsyncContent(id: day, load: { try await $0.journal(date: day) }) { journal, reload in
                FormJournalDay(journal: journal, reload: reload)
                    .id(journal.date)
            }
            .id(day)
        }
    }
}

private struct FormJournalDay: View {
    let journal: Journal
    let reload: () -> Void

    @EnvironmentObject private var session: AppSession
    /// Answers given here; a stored nil means "cleared".
    @State private var local: [String: Double?] = [:]
    @State private var error: String?
    @State private var saving: Task<Void, Never>?

    private func value(_ item: JournalItem) -> Double? {
        if let v = local[item.key] { return v }
        return item.value
    }

    var body: some View {
        let bools = journal.items.filter { $0.kind == "bool" }
        let scales = journal.items.filter { $0.kind == "scale" }
        let open = bools.filter { value($0) == nil }
        VStack(alignment: .leading, spacing: 10) {
            FormFlow(spacing: 8) {
                ForEach(bools) { chip($0) }
            }
            ForEach(scales) { scale($0) }
            HStack {
                Text(tr("Stuknij: tak, drugi raz: nie.", "Tap for yes, tap again for no."))
                    .font(.caption).foregroundStyle(.secondary)
                Spacer()
                if !open.isEmpty && open.count < bools.count {
                    Button(tr("Pozostałe na nie", "Rest as no")) {
                        save(open.reduce(into: [:]) { $0.updateValue(0, forKey: $1.key) })
                    }
                    .buttonStyle(.borderless)
                    .font(.subheadline)
                }
            }
            if let error { Text(error).font(.subheadline).foregroundStyle(.orange) }
        }
        .onChange(of: session.dataVersion) { local = [:] }
    }

    private func chip(_ item: JournalItem) -> some View {
        let v = value(item)
        let yes = v == 1, no = v == 0
        return Button {
            let next: Double? = v == nil ? 1 : v == 1 ? 0 : nil
            var values: [String: Double?] = [:]
            values.updateValue(next, forKey: item.key)
            save(values)
        } label: {
            HStack(spacing: 4) {
                if v != nil { Image(systemName: yes ? "checkmark" : "xmark").font(.caption.weight(.bold)) }
                Text(item.label)
            }
            .font(.subheadline)
            .padding(.horizontal, 12)
            .padding(.vertical, 8)
            .foregroundStyle(yes ? Color.white : no ? Color.secondary : Color.primary)
            .background(yes ? Color.accentColor : Theme.fill, in: Capsule())
            .overlay(Capsule().strokeBorder(no ? Color.secondary.opacity(0.5) : .clear))
        }
        .buttonStyle(.plain)
        .accessibilityLabel("\(item.label): \(yes ? tr("tak", "yes") : no ? tr("nie", "no") : tr("bez odpowiedzi", "no answer"))")
    }

    private func scale(_ item: JournalItem) -> some View {
        let v = value(item)
        return HStack(spacing: 6) {
            Text(formPlainLabel(item.label)).font(.subheadline)
            Spacer(minLength: 4)
            ForEach(1...5, id: \.self) { n in
                let on = v == Double(n)
                Button {
                    var values: [String: Double?] = [:]
                    values.updateValue(on ? nil : Double(n), forKey: item.key)
                    save(values)
                } label: {
                    Text("\(n)")
                        .font(.subheadline.weight(.semibold))
                        .frame(width: 32, height: 32)
                        .foregroundStyle(on ? Color.white : Color.primary)
                        .background(on ? Color.accentColor : Theme.fill, in: Circle())
                }
                .buttonStyle(.plain)
                .accessibilityLabel("\(formPlainLabel(item.label)) \(n)")
                .accessibilityAddTraits(on ? .isSelected : [])
            }
        }
    }

    /// Shows the answer at once; saves go out one after another so the last tap wins.
    private func save(_ values: [String: Double?]) {
        error = nil
        for (key, v) in values { local.updateValue(v, forKey: key) }
        let previous = saving
        let api = session.api
        let date = journal.date
        saving = Task {
            await previous?.value
            do {
                try await api.saveJournal(date: date, values: values)
            } catch {
                self.error = error.localizedDescription
                local = [:]
                reload()
            }
        }
    }
}

/// Chips wrapping onto as many lines as needed.
private struct FormFlow: Layout {
    var spacing: CGFloat

    private func arrange(width: CGFloat, subviews: Subviews) -> (frames: [CGRect], size: CGSize) {
        var frames: [CGRect] = []
        var x: CGFloat = 0, y: CGFloat = 0, line: CGFloat = 0, used: CGFloat = 0
        for view in subviews {
            var size = view.sizeThatFits(.unspecified)
            size.width = min(size.width, width)
            if x > 0 && x + size.width > width {
                x = 0
                y += line + spacing
                line = 0
            }
            frames.append(CGRect(origin: CGPoint(x: x, y: y), size: size))
            x += size.width + spacing
            used = max(used, x - spacing)
            line = max(line, size.height)
        }
        return (frames, CGSize(width: width.isFinite ? width : used, height: y + line))
    }

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        arrange(width: proposal.width ?? .infinity, subviews: subviews).size
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        for (view, frame) in zip(subviews, arrange(width: bounds.width, subviews: subviews).frames) {
            view.place(at: CGPoint(x: bounds.minX + frame.minX, y: bounds.minY + frame.minY),
                       proposal: ProposedViewSize(frame.size))
        }
    }
}

struct FormInsightsCard: View {
    var body: some View {
        Card(tr("Co wpływa na regenerację", "What affects recovery")) {
            AsyncContent(load: { try await $0.journalInsights() }) { data, _ in
                VStack(alignment: .leading, spacing: 10) {
                    if data.items.isEmpty {
                        EmptyStateView(icon: "list.bullet", text: tr("Za mało wpisów w dzienniku. Potrzeba po co najmniej 5 dni z i bez.",
                                                                      "Not enough journal entries. At least 5 days with and 5 without are needed."))
                    }
                    ForEach(data.items) { x in
                        HStack(alignment: .top) {
                            VStack(alignment: .leading, spacing: 2) {
                                Text(formPlainLabel(x.label)).fontWeight(.semibold)
                                Text(x.text).font(.subheadline).foregroundStyle(.secondary)
                                Text(tr("\(x.n_with) dni z · \(x.n_without) bez", "\(x.n_with) days with · \(x.n_without) without"))
                                    .font(.caption).foregroundStyle(.secondary)
                            }
                            Spacer(minLength: 8)
                            VStack(alignment: .trailing) {
                                Text(x.effect_pct.map { Fmt.signed($0, decimals: 0) } ?? Fmt.dash)
                                    .font(.title3.weight(.semibold)).monospacedDigit()
                                    .foregroundStyle((x.effect_pct ?? 0) >= 0 ? Color.green : Color.orange)
                                Text(tr("pkt", "pts")).font(.caption).foregroundStyle(.secondary)
                            }
                        }
                    }
                    if !data.note.isEmpty { Text(data.note).font(.caption2).foregroundStyle(.secondary) }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
        }
    }
}
