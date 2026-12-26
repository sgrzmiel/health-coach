import SwiftUI

private func healthPair(_ a: BpAverage?) -> String {
    guard let a else { return Fmt.dash }
    return "\(Fmt.int(a.sys))/\(Fmt.int(a.dia))"
}

private extension BpReading {
    var healthStamp: String { "\(date) \(time ?? "")" }
    var healthSource: String {
        switch source {
        case "manual": return tr("ręcznie", "manual")
        case "withings": return "Withings"
        default: return source
        }
    }
}

/// 7-day average and its category, shared by the overview and the pressure screen.
struct HealthBpSummary: View {
    let data: BpData

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(alignment: .firstTextBaseline, spacing: 4) {
                Text(healthPair(data.avg_7d)).font(.largeTitle.weight(.semibold)).monospacedDigit()
                Text("mmHg").foregroundStyle(.secondary)
            }
            HStack(spacing: 8) {
                Text(tr("średnia z 7 dni", "7-day average")).foregroundStyle(.secondary)
                if let c = data.category {
                    Label(c.label, systemImage: c.tone == .good ? "checkmark" : c.tone == .warn ? "exclamationmark.triangle" : "info.circle")
                        .font(.caption.weight(.semibold))
                        .foregroundStyle(c.tone.color)
                }
            }
            Text(lastText).font(.subheadline).foregroundStyle(.secondary)
            if let advice = data.advice, !advice.isEmpty {
                Text(advice).font(.subheadline).foregroundStyle(.secondary)
            }
        }
    }

    private var lastText: String {
        guard let last = data.readings.max(by: { $0.healthStamp < $1.healthStamp }) else {
            return tr("Brak pomiarów.", "No readings.")
        }
        var text = tr("Ostatni: ", "Latest: ") + "\(last.sys)/\(last.dia)"
        if let p = last.pulse { text += tr(", puls \(p)", ", pulse \(p)") }
        return text + " · " + Fmt.shortDate(last.date)
    }
}

/// Fields and save button for a new reading taken now.
struct HealthBpEntry: View {
    let onSaved: () -> Void

    @EnvironmentObject private var session: AppSession
    @StateObject private var action = ActionRunner()
    @State private var sys = ""
    @State private var dia = ""
    @State private var pulse = ""
    @State private var problem: String?
    @State private var saved = false

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 8) {
                field(tr("Skurczowe", "Systolic"), "120", $sys)
                field(tr("Rozkurczowe", "Diastolic"), "80", $dia)
                field(tr("Puls", "Pulse"), "60", $pulse)
            }
            if let problem { Text(problem).font(.subheadline).foregroundStyle(.orange) }
            Button(action: submit) {
                Text(action.busy ? tr("Zapisuję…", "Saving…") : saved ? tr("Zapisane ✓", "Saved ✓") : tr("Zapisz pomiar", "Save reading"))
                    .frame(maxWidth: .infinity)
            }
            .buttonStyle(.borderedProminent)
            .controlSize(.large)
            .disabled(action.busy || sys.isEmpty || dia.isEmpty)
        }
        .actionAlert(action)
    }

    private func field(_ label: String, _ placeholder: String, _ text: Binding<String>) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(label).font(.caption).foregroundStyle(.secondary).lineLimit(1).minimumScaleFactor(0.8)
            TextField(label, text: text, prompt: Text(placeholder))
                .labelsHidden()
                .textFieldStyle(.roundedBorder)
                .decimalInput()
                .onChange(of: text.wrappedValue) { _, new in if !new.isEmpty { saved = false } }
                .onSubmit(submit)
        }
    }

    private func submit() {
        let p = Fmt.parse(pulse)
        guard let s = Fmt.parse(sys), let d = Fmt.parse(dia), s >= 50, s <= 300, d >= 30, d <= 200, s > d,
              pulse.isEmpty || p.map({ $0 >= 20 && $0 <= 300 }) == true else {
            problem = tr("Sprawdź wartości: skurczowe 50–300, rozkurczowe 30–200.",
                         "Check the values: systolic 50–300, diastolic 30–200.")
            return
        }
        problem = nil
        let now = Calendar.current.dateComponents([.hour, .minute], from: Date())
        let input = BpInput(date: Day.today, time: String(format: "%02d:%02d", now.hour ?? 0, now.minute ?? 0),
                            sys: Int(s.rounded()), dia: Int(d.rounded()), pulse: p.map { Int($0.rounded()) })
        let api = session.api
        action.run {
            try await api.addBp(input)
        } then: {
            sys = ""; dia = ""; pulse = ""; saved = true
            session.reloadData()
            onSaved()
        }
    }
}

private let healthBpHint = (pl: "Po 5 minutach spokojnego siedzenia, mankiet na wysokości serca.",
                            en: "After 5 minutes of sitting quietly, cuff at heart level.")

struct HealthBpSheet: View {
    let onSaved: () -> Void
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 12) {
                    Text(tr(healthBpHint.pl, healthBpHint.en)).foregroundStyle(.secondary)
                    HealthBpEntry(onSaved: onSaved)
                }
                .padding()
            }
            .navigationTitle(tr("Nowy pomiar", "New reading"))
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(tr("Zamknij", "Close")) { dismiss() }
                }
            }
        }
        #if os(macOS)
        .frame(width: 420, height: 260)
        #else
        .presentationDetents([.medium])
        #endif
    }
}

struct HealthBloodPressure: View {
    @EnvironmentObject private var session: AppSession
    @StateObject private var action = ActionRunner()
    @State private var days = 30
    @State private var pendingDelete: BpReading?

    var body: some View {
        AsyncContent(id: days, load: { try await $0.bp(days: days) }) { data, _ in
            let ordered = data.readings.sorted { $0.healthStamp < $1.healthStamp }

            Card(tr("Ciśnienie", "Blood pressure")) {
                HealthBpSummary(data: data)
                MetricGrid {
                    Metric(label: tr("Śr. 30 dni", "30-day avg"), value: healthPair(data.avg_30d))
                    Metric(label: tr("Puls 7 dni", "7-day pulse"), value: Fmt.int(data.avg_7d?.pulse))
                    Metric(label: tr("Pomiarów", "Readings"), value: "\(data.readings.count)")
                }
            }

            Card(tr("Nowy pomiar", "New reading")) {
                Text(tr(healthBpHint.pl, healthBpHint.en)).font(.subheadline).foregroundStyle(.secondary)
                HealthBpEntry {}
            }

            Card(tr("Historia", "History")) {
                Picker(tr("Okres w dniach", "Period in days"), selection: $days) {
                    Text("30").tag(30)
                    Text("90").tag(90)
                    Text(tr("Rok", "Year")).tag(365)
                }
                .pickerStyle(.segmented)
                .labelsHidden()

                if ordered.isEmpty {
                    EmptyStateView(icon: "heart", text: tr("Brak pomiarów w tym okresie.", "No readings in this period."))
                } else {
                    HealthTimeChart(
                        label: tr("Ciśnienie skurczowe i rozkurczowe", "Systolic and diastolic pressure"),
                        dates: ordered.map(\.date),
                        series: [
                            HealthSeries(name: tr("Skurczowe", "Systolic"), color: .indigo, kind: .line,
                                         values: ordered.map { Double($0.sys) }, marks: true, format: { "\(Fmt.int($0)) mmHg" }),
                            HealthSeries(name: tr("Rozkurczowe", "Diastolic"), color: .teal, kind: .line,
                                         values: ordered.map { Double($0.dia) }, marks: true, format: { "\(Fmt.int($0)) mmHg" }),
                        ],
                        refLines: [HealthRefLine(value: 135, label: "135"), HealthRefLine(value: 85, label: "85")],
                        height: 210, legend: true)
                    Text(tr("Linie 135/85: próg dla pomiarów domowych (ESC).", "Lines at 135/85: threshold for home readings (ESC)."))
                        .font(.caption).foregroundStyle(.secondary)

                    ForEach(ordered.reversed().prefix(12)) { r in
                        Divider()
                        row(r)
                    }
                }
            }
        }
        .confirmationDialog(tr("Usunąć ten pomiar?", "Delete this reading?"),
                            isPresented: Binding(get: { pendingDelete != nil }, set: { if !$0 { pendingDelete = nil } }),
                            titleVisibility: .visible, presenting: pendingDelete) { r in
            Button(tr("Usuń", "Delete"), role: .destructive) { remove(r.id) }
            Button(tr("Anuluj", "Cancel"), role: .cancel) {}
        } message: { r in
            Text("\(r.sys)/\(r.dia) · \(Fmt.shortDate(r.date))")
        }
        .actionAlert(action)
    }

    private func row(_ r: BpReading) -> some View {
        HStack {
            VStack(alignment: .leading, spacing: 2) {
                HStack(spacing: 6) {
                    Text("\(r.sys)/\(r.dia)").fontWeight(.semibold).monospacedDigit()
                    if let p = r.pulse { Text(tr("puls \(p)", "pulse \(p)")).foregroundStyle(.secondary) }
                }
                Text(detail(r)).font(.caption).foregroundStyle(.secondary)
            }
            Spacer()
            Button {
                pendingDelete = r
            } label: {
                Image(systemName: "trash")
            }
            .buttonStyle(.borderless)
            .foregroundStyle(.secondary)
            .disabled(action.busy)
            .accessibilityLabel(tr("Usuń pomiar", "Delete reading"))
        }
    }

    private func detail(_ r: BpReading) -> String {
        var parts = [Fmt.shortDate(r.date) + (r.time.map { ", \($0)" } ?? ""), r.healthSource]
        if let note = r.note, !note.isEmpty { parts.append(note) }
        return parts.joined(separator: " · ")
    }

    private func remove(_ id: Int) {
        let api = session.api
        action.run { try await api.deleteBp(id: id) } then: { session.reloadData() }
    }
}
