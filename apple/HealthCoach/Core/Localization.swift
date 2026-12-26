import Foundation

/// UI language. Strings are written inline in both languages: `tr("Dziś", "Today")`.
/// No shared string tables, so features never edit a common file.
public enum AppLanguage: String, CaseIterable, Sendable, Identifiable {
    case pl, en
    public var id: String { rawValue }
    public var locale: Locale { Locale(identifier: self == .en ? "en_GB" : "pl_PL") }

    static let defaultsKey = "lang"
    public static var current: AppLanguage {
        get {
            if let saved = UserDefaults.standard.string(forKey: defaultsKey), let lang = AppLanguage(rawValue: saved) { return lang }
            return (Locale.preferredLanguages.first ?? "pl").hasPrefix("en") ? .en : .pl
        }
        set { UserDefaults.standard.set(newValue.rawValue, forKey: defaultsKey) }
    }
}

public func tr(_ pl: String, _ en: String) -> String { AppLanguage.current == .en ? en : pl }

/// Plural with the count inside the forms as `{n}`.
/// `plural(n, pl: ("{n} dzień", "{n} dni", "{n} dni"), en: ("{n} day", "{n} days"))`
public func plural(_ n: Int, pl: (one: String, few: String, many: String), en: (one: String, other: String)) -> String {
    let form: String
    if AppLanguage.current == .en {
        form = n == 1 ? en.one : en.other
    } else {
        let d = abs(n) % 10, h = abs(n) % 100
        form = abs(n) == 1 ? pl.one : ((2...4).contains(d) && !(12...14).contains(h) ? pl.few : pl.many)
    }
    return form.replacingOccurrences(of: "{n}", with: String(n))
}
