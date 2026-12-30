import Foundation

/// Serves the synthetic fixtures in Demo/fixtures. No network. Dates are shifted so that the day
/// the fixtures were generated becomes today. Writes succeed; only goals, the AI provider, the push
/// switch, the journal and meals are remembered until the app quits.
public final class DemoDataSource: DataSource, @unchecked Sendable {
    public typealias Loader = @Sendable (_ fileName: String) -> Data?

    private let load: Loader
    private let lock = NSLock()
    private var goals: [String: Any] = [:]
    private var llm: [String: Any] = [:]
    private var push: Bool?
    private var journal: [String: Any] = [:]
    private var addedMeals: [[String: Any]] = []
    private var deletedMeals: Set<Int> = []
    private var editedMeals: [Int: [String: Any]] = [:]
    private var chatLog: [[String: Any]] = []
    private var nextID = 10_000
    /// Saved demo keys: the value of a plain one, empty for a secret one (never kept).
    private var keys: [String: String] = [:]
    private var garmin = "idle"
    private var fitatu = false

    public init(load: @escaping Loader = { name in
        Bundle.main.url(forResource: name, withExtension: nil).flatMap { try? Data(contentsOf: $0) }
    }) {
        self.load = load
    }

    // MARK: Routing

    private static let fixed: [String: String] = [
        "/today": "today", "/weight": "weight", "/energy": "energy", "/health": "health", "/goals": "goals",
        "/settings": "settings", "/chat": "chat", "/meals": "meals", "/meals/favorites": "favorites", "/memory": "memory",
        "/readiness": "readiness", "/activities": "activities", "/training/week": "training_week",
        "/push/settings": "push_settings", "/bp": "bp", "/labs": "labs", "/labs/documents": "lab_documents",
        "/performance": "performance", "/performance/history": "performance_history", "/journal": "journal",
        "/journal/insights": "journal_insights", "/report/weekly": "report_weekly", "/sleep": "sleep",
        "/workouts": "workouts", "/equipment": "equipment", "/program": "program", "/exercises": "exercises",
        "/exercises/garmin": "exercises_garmin", "/plan": "plan", "/plan/settings": "plan_settings",
        "/targets": "targets", "/targets/metrics": "target_metrics",
    ]

    public static func fixtureName(path: String, query: [(String, String)]) -> String? {
        let p = path.hasPrefix("/api/v2") ? String(path.dropFirst(7)) : path
        let q = Dictionary(query, uniquingKeysWith: { a, _ in a })
        if p == "/workout/next" { return q["focus"] == "light" ? "workout_next_light" : "workout_next" }
        if p == "/movement" { return "movement_" + (q["period"] ?? "week") }
        if let name = fixed[p] { return name }
        if p.hasPrefix("/exercises/") && p.hasSuffix("/history") { return "exercise_history" }
        if p.hasPrefix("/exercises/") && p.hasSuffix("/guide") { return "exercise_guide" }
        if p.hasPrefix("/labs/") && !p.hasSuffix("/file") { return "lab_detail" }
        return nil
    }

    public func send(_ request: APIRequest) async throws -> Data {
        try lock.withLock { try respond(request) }
    }

    private func respond(_ r: APIRequest) throws -> Data {
        let lang = AppLanguage.current.rawValue
        if r.path == "/api/auth/status" {
            return try json(["authenticated": true, "mode": "open", "password": false, "providers": [String]()] as [String: Any])
        }
        if r.path.hasPrefix("/api/auth/") { return try json(["ok": true]) }
        if let answer = try connections(r) { return answer }
        if r.path == "/api/v2/report/doctor" {
            if let d = load("demo_report_doctor_\(lang).html") { return d }
            throw missing(r)
        }
        if r.method != "GET" { return try write(r) }
        guard let name = Self.fixtureName(path: r.path, query: r.query) else { throw missing(r) }
        let q = Dictionary(r.query, uniquingKeysWith: { a, _ in a })
        // Weekly data moves by whole weeks, so that weeks still start on Monday.
        let weekly = name == "plan" || name == "training_week"
        var object = try fixture(name, weekStart: weekly ? Self.monday(of: q["start"] ?? Day.today) : nil)
        switch name {
        case "plan": object = planStatuses(object)
        case "training_week": object = pastWeek(object)
        case "goals": object.merge(goals) { $1 }
        case "settings":
            var current = object["llm"] as? [String: Any] ?? [:]
            current.merge(llm) { $1 }
            object["llm"] = current
        case "push_settings": if let push { object["auto"] = push }
        case "journal":
            if let date = q["date"] { object["date"] = date }
            object["items"] = (object["items"] as? [[String: Any]] ?? []).map { item in
                var item = item
                if let key = item["key"] as? String, let v = journal[key] { item["value"] = v }
                return item
            }
        case "meals": object = day(object, date: q["date"] ?? Day.today)
        case "chat": object["messages"] = (object["messages"] as? [[String: Any]] ?? []) + chatLog
        case "movement_week", "movement_month", "movement_year": object["offset"] = Int(q["offset"] ?? "0") ?? 0
        default: break
        }
        return try json(object)
    }

    // MARK: Keys and connections

    private static let keyList: [(key: String, group: String, secret: Bool)] = [
        ("ANTHROPIC_API_KEY", "ai", true), ("DEEPSEEK_API_KEY", "ai", true),
        ("GARMIN_EMAIL", "garmin", false), ("GARMIN_PASSWORD", "garmin", true),
        ("FITATU_EMAIL", "fitatu", false), ("FITATU_PASSWORD", "fitatu", true),
        ("WITHINGS_CLIENT_ID", "withings", false), ("WITHINGS_CLIENT_SECRET", "withings", true),
        ("GOOGLE_CLIENT_ID", "login", false), ("GOOGLE_CLIENT_SECRET", "login", true),
        ("APPLE_CLIENT_ID", "login", false), ("APPLE_TEAM_ID", "login", false), ("APPLE_KEY_ID", "login", false),
        ("APPLE_PRIVATE_KEY", "login", true), ("ALLOWED_EMAILS", "login", false),
    ]

    private func connections(_ r: APIRequest) throws -> Data? {
        let body = r.body.flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] } ?? [:]
        switch (r.method, r.path) {
        case (_, "/api/v2/keys"):
            for (key, value) in body["updates"] as? [String: String] ?? [:] {
                let secret = Self.keyList.first { $0.key == key }?.secret ?? true
                keys[key] = value.isEmpty ? nil : (secret ? "" : value)
            }
            let items = Self.keyList.map { item -> [String: Any] in
                let saved: Any = keys[item.key] ?? NSNull()
                return ["key": item.key, "group": item.group, "secret": item.secret, "set": keys[item.key] != nil,
                        "value": item.secret ? NSNull() : saved, "preview": NSNull()]
            }
            return try json(["owner": true, "items": items] as [String: Any])
        case ("POST", "/api/garmin/login"): garmin = "mfa_pending"
        case ("POST", "/api/garmin/mfa"): garmin = "success"
        case (_, "/api/garmin/status"): break
        case ("POST", "/api/fitatu/login"): fitatu = true
        case ("POST", "/api/fitatu/disconnect"): fitatu = false
        case (_, "/api/fitatu/status"): return try json(["connected": fitatu])
        case (_, "/api/withings/status"), (_, "/api/withings/disconnect"): return try json(["connected": false])
        default: return nil
        }
        return try json(["status": garmin, "logged_in": garmin == "success"] as [String: Any])
    }

    private func day(_ object: [String: Any], date: String) -> [String: Any] {
        var meals = (object["meals"] as? [[String: Any]] ?? []) + addedMeals
        meals = meals.map { meal in meal.merging(editedMeals[meal["id"] as? Int ?? -1] ?? [:]) { $1 } }
        meals = meals.filter { ($0["date"] as? String) == date && !deletedMeals.contains($0["id"] as? Int ?? -1) }
        var total: [String: Any] = [:]
        for key in ["kcal", "protein_g", "carbs_g", "fat_g"] {
            total[key] = meals.reduce(0.0) { $0 + (($1[key] as? NSNumber)?.doubleValue ?? 0) }
        }
        return ["meals": meals, "total": total]
    }

    static func monday(of day: String) -> String {
        guard let date = Day.date(day) else { return day }
        let weekday = Calendar(identifier: .gregorian).component(.weekday, from: date) // 1 = Sunday
        return Day.adding(-(weekday + 5) % 7, to: day)
    }

    /// The fixture's statuses describe the day it was made; make them fit the shown week and today.
    private func planStatuses(_ object: [String: Any]) -> [String: Any] {
        var object = object
        var done = 0, planned = 0
        object["days"] = (object["days"] as? [[String: Any]] ?? []).map { day -> [String: Any] in
            var day = day
            let date = day["date"] as? String ?? ""
            let status = day["status"] as? String ?? ""
            let training = day["kind"] as? String == "strength" || day["kind"] as? String == "cardio"
            if date > Day.today {
                day["status"] = "planned"
                day["actual"] = NSNull()
            } else if date == Day.today {
                if status != "done" { day["status"] = "today" }
            } else if status == "today" || status == "planned" {
                day["status"] = day["actual"] is String ? "done" : "missed"
            }
            if training { planned += 1; if day["status"] as? String == "done" { done += 1 } }
            return day
        }
        var summary = object["summary"] as? [String: Any] ?? [:]
        summary["done"] = done
        summary["planned"] = planned
        object["summary"] = summary
        return object
    }

    /// Nothing has happened yet on the days after today.
    private func pastWeek(_ object: [String: Any]) -> [String: Any] {
        var object = object
        var minutes = 0.0, strength = 0
        object["days"] = (object["days"] as? [[String: Any]] ?? []).map { day -> [String: Any] in
            var day = day
            if (day["date"] as? String ?? "") > Day.today {
                for key in ["activities", "minutes", "load"] { day[key] = 0 }
                day["strength"] = false
            }
            minutes += (day["minutes"] as? NSNumber)?.doubleValue ?? 0
            if day["strength"] as? Bool == true { strength += 1 }
            return day
        }
        object["minutes_total"] = Int(minutes)
        object["strength_sessions"] = strength
        return object
    }

    private func write(_ r: APIRequest) throws -> Data {
        let p = String(r.path.dropFirst(7))
        let body = r.body.flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] } ?? [:]
        let saved: [String: Any] = ["status": "off", "message": "", "skipped": [String]()]
        nextID += 1
        switch (r.method, p) {
        case ("PUT", "/goals"): goals.merge(body) { $1 }
        case ("PUT", "/settings"): llm.merge(body) { $1 }
        case ("PUT", "/push/settings"):
            push = body["auto"] as? Bool
            return try json(body)
        case ("PUT", "/journal"): journal.merge(body["values"] as? [String: Any] ?? [:]) { $1 }
        case ("POST", "/meals"):
            var meal: [String: Any] = ["id": nextID, "date": Day.today, "name": "", "kcal": 0, "protein_g": 0,
                                       "confidence": "medium", "origin": "manual"]
            meal.merge(body) { $1 }
            addedMeals.append(meal)
        case ("PATCH", _) where p.hasPrefix("/meals/"):
            if let id = Int(p.dropFirst("/meals/".count)) { editedMeals[id, default: [:]].merge(body) { $1 } }
        case ("DELETE", _) where p.hasPrefix("/meals/"):
            if let id = Int(p.dropFirst("/meals/".count)) { deletedMeals.insert(id) }
        case ("POST", "/chat"):
            let now = ISO8601DateFormatter().string(from: Date())
            func message(_ id: Int, _ role: String, _ text: String, _ image: Bool) -> [String: Any] {
                ["id": id, "role": role, "text": text, "created_at": now, "meals": [Any](), "model": NSNull(), "has_image": image]
            }
            let mine = message(nextID, "user", body["text"] as? String ?? "", body["image"] != nil)
            nextID += 1
            let reply = message(nextID, "assistant", tr("Tryb demo: coach nie odpowiada na prawdziwe pytania.",
                                                        "Demo mode: the coach does not answer real questions."), false)
            chatLog += [mine, reply]
            return try json(["message": mine, "reply": reply])
        case ("POST", "/sync"):
            return try json(["results": ["garmin", "withings", "fitatu"].map {
                ["source": $0, "ok": true, "message": tr("Tryb demo: nic nie pobrano.", "Demo mode: nothing fetched.")] as [String: Any]
            }])
        case ("POST", "/today/refresh"): return try json(["refreshed": false])
        case ("POST", "/workout/send"):
            return try json(["status": "skipped", "message": tr("Tryb demo: nie wysłano.", "Demo mode: not sent."), "skipped": [String]()] as [String: Any])
        case ("GET", "/reviews"): return try json(["items": [Any]()])
        case ("POST", "/weight"), ("POST", "/bp"), ("POST", "/workouts"): return try json(["garmin": saved])
        default: break
        }
        return try json(["ok": true])
    }

    // MARK: Fixtures

    private func missing(_ r: APIRequest) -> APIError {
        .server(status: 404, message: tr("Brak w trybie demo.", "Not available in demo mode.") + " (\(r.path))")
    }

    private func json(_ object: Any) throws -> Data { try JSONSerialization.data(withJSONObject: object) }

    private func fixture(_ name: String, weekStart: String? = nil) throws -> [String: Any] {
        guard let raw = load("demo_\(name)_\(AppLanguage.current.rawValue).json"),
              let text = String(data: raw, encoding: .utf8),
              let object = try JSONSerialization.jsonObject(with: Data(shifted(text, weekStart: weekStart).utf8)) as? [String: Any]
        else { throw APIError.server(status: 500, message: "demo fixture \(name)") }
        return object
    }

    /// Moves every date by the days passed since the fixtures were made, or, for weekly data,
    /// by the whole weeks between that week and `weekStart`.
    private func shifted(_ text: String, weekStart: String?) -> String {
        guard let meta = load("demo_meta.json"),
              let generated = (try? JSONSerialization.jsonObject(with: meta) as? [String: Any])?["generated_on"] as? String,
              let regex = try? NSRegularExpression(pattern: "\\b20\\d\\d-\\d\\d-\\d\\d(?!\\d)")
        else { return text }
        let offset = weekStart.map { Day.between(Self.monday(of: generated), $0) } ?? Day.between(generated, Day.today)
        guard offset != 0 else { return text }
        let out = NSMutableString(string: text)
        var cache: [String: String] = [:]
        for match in regex.matches(in: text, range: NSRange(location: 0, length: out.length)).reversed() {
            let old = out.substring(with: match.range)
            let new = cache[old] ?? Day.adding(offset, to: old)
            cache[old] = new
            out.replaceCharacters(in: match.range, with: new)
        }
        return out as String
    }
}
