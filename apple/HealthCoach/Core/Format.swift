import Foundation

/// The API uses local dates as "YYYY-MM-DD" strings; models keep them as strings.
public enum Day {
    private static func formatter() -> DateFormatter {
        let f = DateFormatter()
        f.calendar = Calendar(identifier: .gregorian)
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "yyyy-MM-dd"
        return f
    }
    public static func date(_ s: String) -> Date? { formatter().date(from: String(s.prefix(10))) }
    public static func string(_ d: Date) -> String { formatter().string(from: d) }
    public static var today: String { string(Date()) }
    /// `day` shifted by a number of days.
    public static func adding(_ days: Int, to day: String) -> String {
        guard let d = date(day), let r = Calendar(identifier: .gregorian).date(byAdding: .day, value: days, to: d) else { return day }
        return string(r)
    }
    public static func between(_ a: String, _ b: String) -> Int {
        guard let x = date(a), let y = date(b) else { return 0 }
        return Calendar(identifier: .gregorian).dateComponents([.day], from: x, to: y).day ?? 0
    }
}

/// Display formatting. Unknown (nil) is always shown as a dash, never as zero.
public enum Fmt {
    public static let dash = "–"

    public static func number(_ v: Double?, decimals: Int = 0, minDecimals: Int? = nil) -> String {
        guard let v else { return dash }
        let f = NumberFormatter()
        f.locale = AppLanguage.current.locale
        f.numberStyle = .decimal
        f.maximumFractionDigits = decimals
        f.minimumFractionDigits = minDecimals ?? decimals
        return f.string(from: NSNumber(value: v)) ?? dash
    }
    public static func int(_ v: Double?) -> String { number(v) }
    public static func int(_ v: Int?) -> String { number(v.map(Double.init)) }
    public static func dec(_ v: Double?) -> String { number(v, decimals: 1) }
    /// Up to two decimals, no trailing zeros.
    public static func num(_ v: Double?) -> String { number(v, decimals: 2, minDecimals: 0) }
    public static func signed(_ v: Double?, decimals: Int = 1) -> String {
        guard let v else { return dash }
        return (v > 0 ? "+" : v < 0 ? "−" : "") + number(abs(v), decimals: decimals)
    }

    private static func date(_ s: String?, template: String) -> String {
        guard let s, let d = Day.date(s) else { return dash }
        let f = DateFormatter()
        f.locale = AppLanguage.current.locale
        f.setLocalizedDateFormatFromTemplate(template)
        return f.string(from: d)
    }
    public static func shortDate(_ s: String?) -> String { date(s, template: "dMMM") }
    public static func longDate(_ s: String?) -> String { date(s, template: "EEEEdMMMM") }
    public static func weekday(_ s: String?) -> String { date(s, template: "EEE") }

    public static func ago(_ days: Int?) -> String {
        guard let days else { return tr("brak danych", "no data") }
        if days <= 0 { return tr("dzisiaj", "today") }
        if days == 1 { return tr("wczoraj", "yesterday") }
        return plural(days, pl: ("{n} dzień temu", "{n} dni temu", "{n} dni temu"), en: ("{n} day ago", "{n} days ago"))
    }

    public static func duration(minutes: Double?) -> String {
        guard let minutes else { return dash }
        let m = Int(minutes.rounded())
        return m < 60 ? "\(m) min" : "\(m / 60) h \(String(format: "%02d", m % 60)) min"
    }

    /// Text typed by the user; accepts a comma as the decimal mark. Invalid is nil (unknown).
    public static func parse(_ s: String) -> Double? {
        let t = s.filter { !$0.isWhitespace }.replacingOccurrences(of: ",", with: ".")
        guard !t.isEmpty, let v = Double(t), v.isFinite else { return nil }
        return v
    }
    /// A number as the initial text of an input field.
    public static func input(_ v: Double?) -> String {
        guard let v else { return "" }
        let s = v == v.rounded() && abs(v) < 1e12 ? String(Int(v)) : String(v)
        return AppLanguage.current == .pl ? s.replacingOccurrences(of: ".", with: ",") : s
    }
}
