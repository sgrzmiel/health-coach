import SwiftUI

/// Sheet chrome: its own navigation stack with a close button.
private struct TodaySheetFrame<Content: View>: View {
    @Environment(\.dismiss) private var dismiss
    let title: String
    @ViewBuilder let content: Content

    var body: some View {
        NavigationStack {
            content
                .navigationTitle(title)
                #if os(iOS)
                .navigationBarTitleDisplayMode(.inline)
                #endif
                .toolbar {
                    ToolbarItem(placement: .cancellationAction) {
                        Button(tr("Zamknij", "Close")) { dismiss() }
                    }
                }
        }
        #if os(macOS)
        .frame(minWidth: 460, minHeight: 460)
        #endif
    }
}

// MARK: Day balance

private struct TodayBudgetBar: View {
    let energy: Today.Energy

    var body: some View {
        let e = energy
        let top = max(e.burn_high ?? e.predicted_burn_kcal ?? 0, e.budget_kcal ?? 0, e.eaten_kcal ?? 0, 2000) * 1.06
        GeometryReader { g in
            let x = { (v: Double) in g.size.width * CGFloat(min(1, max(0, v / top))) }
            ZStack(alignment: .leading) {
                Capsule().fill(Theme.fill).frame(height: 14)
                if let eaten = e.eaten_kcal, eaten > 0 {
                    Capsule().fill(TodayPalette.eaten).frame(width: max(8, x(eaten)), height: 14)
                }
                if let low = e.burn_low, let high = e.burn_high {
                    Capsule().fill(Color.secondary.opacity(0.35)).frame(width: max(2, x(high) - x(low)), height: 6)
                        .offset(x: x(low), y: 13)
                }
                if let burn = e.predicted_burn_kcal {
                    Rectangle().fill(Color.secondary).frame(width: 2, height: 22).offset(x: x(burn) - 1)
                }
                if let budget = e.budget_kcal {
                    Rectangle().fill(Color.primary).frame(width: 3, height: 26).offset(x: x(budget) - 1.5)
                }
            }
            .frame(maxHeight: .infinity, alignment: .center)
        }
        .frame(height: 34)
        .accessibilityElement()
        .accessibilityLabel(tr("Zjedzone \(Fmt.int(e.eaten_kcal)) z budżetu \(Fmt.int(e.budget_kcal)) kcal",
                               "Eaten \(Fmt.int(e.eaten_kcal)) of a \(Fmt.int(e.budget_kcal)) kcal budget"))
    }
}

/// Behind the food card: the forecast, the budget and today's meals.
struct TodayFoodSheet: View {
    @EnvironmentObject private var session: AppSession
    @ObservedObject var store: TodayStore
    @State private var editing: Meal?
    @State private var adding = false
    @State private var forecast = false

    var body: some View {
        TodaySheetFrame(title: tr("Bilans dnia", "Today's balance")) {
            List {
                if let today = store.today {
                    balance(today)
                    meals(today.energy)
                }
            }
        }
        .sheet(item: $editing) { MealEditor(meal: $0).environmentObject(session) }
        .sheet(isPresented: $adding) { MealEditor(meal: nil).environmentObject(session) }
        .sheet(isPresented: $forecast) {
            if let today = store.today {
                TodayNumberSheet(title: tr("Prognoza wydatku", "Burn forecast"),
                                 label: tr("Całkowity wydatek dziś (kcal)", "Total burn today (kcal)"), unit: "kcal",
                                 initial: today.energy.burn_override_kcal ?? today.energy.predicted_burn_kcal,
                                 clearTitle: today.energy.burn_override_kcal != nil ? tr("Wróć do prognozy automatycznej", "Back to automatic forecast") : nil) { [session] v in
                    try await session.api.setBurn(date: today.date, kcal: v)
                }
                .environmentObject(session)
            }
        }
    }

    @ViewBuilder private func balance(_ today: Today) -> some View {
        let e = today.energy
        Section {
            if let remaining = e.remaining_kcal {
                TodayBigNumber(value: Fmt.int(abs(remaining)),
                               caption: remaining < 0 ? tr("kcal ponad budżet", "kcal over budget") : tr("kcal zostało", "kcal left"))
            } else {
                TodayBigNumber(value: Fmt.int(e.eaten_kcal),
                               caption: e.eaten_kcal == nil ? tr("brak wpisów o jedzeniu", "no food logged") : tr("kcal zjedzone", "kcal eaten"))
                Text(tr("Bez prognozy wydatku nie liczę budżetu.", "No budget without a burn forecast."))
                    .font(.caption).foregroundStyle(.secondary)
            }
            TodayBudgetBar(energy: e)
            LabeledContent {
                Text(Fmt.int(e.eaten_kcal)).monospacedDigit()
            } label: {
                Label(tr("Zjedzone", "Eaten"), systemImage: "fork.knife")
                Text(e.source.map(TodayText.source) ?? tr("brak", "none"))
            }
            LabeledContent {
                Text(Fmt.int(e.budget_kcal)).monospacedDigit()
            } label: {
                Label(tr("Budżet", "Budget"), systemImage: "target")
                Text(today.mode == .normal ? tr("z deficytem", "with deficit") : tr("bez deficytu", "no deficit"))
            }
            Button { forecast = true } label: {
                LabeledContent {
                    HStack(spacing: 6) { Text(Fmt.int(e.predicted_burn_kcal)).monospacedDigit(); TodayChevron() }
                } label: {
                    Label(tr("Prognoza", "Forecast"), systemImage: "flame")
                    Text(e.burn_override_kcal != nil ? tr("ręczna · zmień", "manual · change")
                         : e.burn_low != nil ? "\(Fmt.int(e.burn_low))–\(Fmt.int(e.burn_high))" : tr("wpisz ręcznie", "enter manually"))
                }
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
        }
        Section(tr("Białko", "Protein")) {
            LabeledContent(tr("Białko", "Protein"), value: "\(Fmt.int(e.protein_g)) / \(Fmt.int(e.protein_target_g)) g")
            TodayMeter(label: tr("Białko", "Protein"), value: e.protein_g, max: e.protein_target_g, color: TodayPalette.protein)
            Text(e.protein_remaining_g.map { $0 > 0 ? tr("Jeszcze \(Fmt.int($0)) g", "\(Fmt.int($0)) g to go") : tr("Cel zrobiony", "Target hit") }
                 ?? tr("Brak danych o białku", "No protein data"))
                .font(.caption).foregroundStyle(.secondary)
        }
    }

    @ViewBuilder private func meals(_ e: Today.Energy) -> some View {
        Section {
            let list = store.meals?.meals ?? []
            if list.isEmpty {
                Text(store.mealsError ?? (e.source == "fitatu" ? tr("Dzisiejsze posiłki są w Fitatu.", "Today's meals are in Fitatu.")
                     : tr("Nic jeszcze nie zapisane. Dodaj posiłek albo napisz do coacha.", "Nothing logged yet. Add a meal or message the coach.")))
                    .foregroundStyle(.secondary)
            }
            ForEach(list) { meal in
                Button { editing = meal } label: {
                    HStack {
                        VStack(alignment: .leading, spacing: 2) {
                            Text(meal.name)
                            Text("\(meal.time ?? tr("bez godziny", "no time")) · \(tr("B", "P")) \(Fmt.int(meal.protein_g)) g"
                                 + (meal.confidence == .low ? " · " + tr("szacunek", "estimate") : ""))
                                .font(.caption).foregroundStyle(.secondary)
                        }
                        Spacer()
                        Text("\(Fmt.int(meal.kcal)) kcal").monospacedDigit()
                        TodayChevron()
                    }
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
            }
            Button { adding = true } label: { Label(tr("Dodaj posiłek", "Add meal"), systemImage: "plus") }
        }
    }
}

// MARK: One number (weight, burn forecast)

struct TodayNumberSheet: View {
    @EnvironmentObject private var session: AppSession
    @Environment(\.dismiss) private var dismiss
    @StateObject private var action = ActionRunner()
    @FocusState private var focused: Bool
    @State private var text: String
    @State private var invalid = false
    private let title: String
    private let label: String
    private let unit: String
    private let clearTitle: String?
    private let save: (Double?) async throws -> Void

    init(title: String, label: String, unit: String, initial: Double?, clearTitle: String? = nil, save: @escaping (Double?) async throws -> Void) {
        self.title = title
        self.label = label
        self.unit = unit
        self.clearTitle = clearTitle
        self.save = save
        _text = State(initialValue: Fmt.input(initial))
    }

    var body: some View {
        TodaySheetFrame(title: title) {
            Form {
                Section(label) {
                    // The section header already says what this is; the prompt only needs the unit.
                    TextField(label, text: $text, prompt: Text(unit))
                        .labelsHidden()
                        .font(.system(.largeTitle, design: .rounded))
                        .decimalInput()
                        .focused($focused)
                        .onSubmit(submit)
                    if invalid { Text(tr("Wpisz liczbę.", "Enter a number.")).foregroundStyle(.orange) }
                }
                Section {
                    Button(tr("Zapisz", "Save"), action: submit).disabled(action.busy)
                    if let clearTitle { Button(clearTitle) { perform(nil) }.disabled(action.busy) }
                }
            }
            .formStyle(.grouped)
        }
        .actionAlert(action)
        .onAppear { focused = true }
        .presentationDetents([.medium, .large])
    }

    private func submit() {
        guard let v = Fmt.parse(text), v > 0 else { invalid = true; return }
        invalid = false
        perform(v)
    }

    private func perform(_ value: Double?) {
        action.run { try await save(value) } then: {
            session.reloadData()
            dismiss()
        }
    }
}

// MARK: Blood pressure

struct TodayBpSheet: View {
    @EnvironmentObject private var session: AppSession
    @Environment(\.dismiss) private var dismiss
    @StateObject private var action = ActionRunner()
    @State private var sys = ""
    @State private var dia = ""
    @State private var pulse = ""
    @State private var invalid = false

    var body: some View {
        TodaySheetFrame(title: tr("Nowy pomiar", "New reading")) {
            Form {
                Section {
                    field(tr("Skurczowe", "Systolic"), $sys, "120")
                    field(tr("Rozkurczowe", "Diastolic"), $dia, "80")
                    field(tr("Puls", "Pulse"), $pulse, "60")
                } footer: {
                    Text(tr("Po 5 minutach spokojnego siedzenia, mankiet na wysokości serca.", "After 5 minutes of sitting quietly, cuff at heart level."))
                }
                Section {
                    if invalid {
                        Text(tr("Sprawdź wartości: skurczowe 50–300, rozkurczowe 30–200.", "Check the values: systolic 50–300, diastolic 30–200."))
                            .foregroundStyle(.orange)
                    }
                    Button(tr("Zapisz pomiar", "Save reading"), action: save).disabled(action.busy || sys.isEmpty || dia.isEmpty)
                }
            }
            .formStyle(.grouped)
        }
        .actionAlert(action)
    }

    private func field(_ label: String, _ text: Binding<String>, _ prompt: String) -> some View {
        LabeledContent(label) {
            TextField(label, text: text, prompt: Text(prompt))
                .labelsHidden()
                .multilineTextAlignment(.trailing)
                .decimalInput()
        }
    }

    private func save() {
        let p = Fmt.parse(pulse)
        guard let s = Fmt.parse(sys), let d = Fmt.parse(dia), (50...300).contains(s), (30...200).contains(d), s > d else {
            invalid = true
            return
        }
        invalid = false
        let c = Calendar.current.dateComponents([.hour, .minute], from: Date())
        let input = BpInput(date: Day.today, time: String(format: "%02d:%02d", c.hour ?? 0, c.minute ?? 0),
                            sys: Int(s.rounded()), dia: Int(d.rounded()), pulse: p.map { Int($0.rounded()) })
        action.run { [session] in try await session.api.addBp(input) } then: {
            session.reloadData()
            dismiss()
        }
    }
}

// MARK: Journal

/// Quick daily journal: a chip cycles yes, no, unanswered.
struct TodayJournalSheet: View {
    @EnvironmentObject private var session: AppSession
    @State private var yesterday = false
    @State private var data: Journal?
    @State private var error: String?

    private var date: String { yesterday ? Day.adding(-1, to: Day.today) : Day.today }

    var body: some View {
        TodaySheetFrame(title: tr("Dziennik", "Journal")) {
            Form {
                Picker(tr("Dzień dziennika", "Journal day"), selection: $yesterday) {
                    Text(tr("Wczoraj", "Yesterday")).tag(true)
                    Text(tr("Dziś", "Today")).tag(false)
                }
                .pickerStyle(.segmented)
                .labelsHidden()

                if let error { Text(error).foregroundStyle(.orange) }
                if let data, data.date == date {
                    entries(data.items)
                } else if error == nil {
                    LoadingView()
                }
            }
            .formStyle(.grouped)
        }
        .task(id: date) { await load() }
    }

    @ViewBuilder private func entries(_ items: [JournalItem]) -> some View {
        let bools = items.filter { $0.kind == "bool" }
        let open = bools.filter { $0.value == nil }
        Section {
            LazyVGrid(columns: [GridItem(.adaptive(minimum: 130), spacing: 8)], spacing: 8) {
                ForEach(bools) { item in chip(item) }
            }
            if !open.isEmpty, open.count < bools.count {
                Button(tr("Pozostałe na nie", "Mark the rest no")) {
                    save(Dictionary(uniqueKeysWithValues: open.map { ($0.key, Double?.some(0)) }))
                }
                .buttonStyle(.borderless)
            }
        } footer: {
            Text(tr("Stuknij: tak, drugi raz: nie.", "Tap for yes, tap again for no."))
        }
        ForEach(items.filter { $0.kind == "scale" }) { item in
            Section(short(item.label)) {
                HStack {
                    ForEach(1...5, id: \.self) { n in
                        let selected = item.value == Double(n)
                        Button { save([item.key: selected ? nil : Double(n)]) } label: {
                            Text("\(n)").frame(maxWidth: .infinity, minHeight: 32)
                                .background(selected ? Color.accentColor : Theme.fill, in: RoundedRectangle(cornerRadius: 8))
                                .foregroundStyle(selected ? Color.white : Color.primary)
                        }
                        .buttonStyle(.plain)
                        .accessibilityAddTraits(selected ? .isSelected : [])
                    }
                }
            }
        }
    }

    private func chip(_ item: JournalItem) -> some View {
        let v = item.value
        let color: Color = v == 1 ? .green : v == 0 ? .orange : .secondary
        return Button { save([item.key: v == nil ? 1 : v == 1 ? 0 : nil]) } label: {
            HStack(spacing: 4) {
                if let v { Image(systemName: v == 1 ? "checkmark" : "xmark") }
                Text(item.label).lineLimit(2).multilineTextAlignment(.center)
            }
            .font(.subheadline)
            .frame(maxWidth: .infinity, minHeight: 36)
            .padding(.horizontal, 6)
            .foregroundStyle(v == nil ? Color.primary : color)
            .background(v == nil ? Theme.fill : color.opacity(0.18), in: RoundedRectangle(cornerRadius: 10))
        }
        .buttonStyle(.plain)
        .accessibilityValue(v == 1 ? tr("tak", "yes") : v == 0 ? tr("nie", "no") : tr("bez odpowiedzi", "no answer"))
    }

    /// Drops the "(1–5)" suffix: the buttons already show the scale.
    private func short(_ label: String) -> String {
        label.replacingOccurrences(of: #"\s*\(1.5\)"#, with: "", options: .regularExpression)
    }

    private func load() async {
        error = nil
        do {
            let loaded = try await session.api.journal(date: date)
            if !Task.isCancelled { data = loaded }
        } catch {
            if !Task.isCancelled { self.error = error.localizedDescription }
        }
    }

    /// Optimistic: show the answer at once, reload if the server refused it.
    private func save(_ values: [String: Double?]) {
        let day = date
        error = nil
        if var copy = data {
            for i in copy.items.indices {
                if let v = values[copy.items[i].key] { copy.items[i].value = v }
            }
            data = copy
        }
        Task {
            do {
                try await session.api.saveJournal(date: day, values: values)
            } catch {
                await load()
                self.error = error.localizedDescription
            }
        }
    }
}
