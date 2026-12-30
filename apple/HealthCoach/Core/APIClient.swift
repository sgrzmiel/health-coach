import Foundation

/// Typed access to every endpoint the web client uses. Contract: docs/ARCHITECTURE.md, web/src/api.ts.
public struct APIClient: Sendable {
    public let source: DataSource
    /// Called on `.unauthorized`, so the app can show the sign-in screen.
    public var onAuthFailure: @Sendable (APIError) -> Void
    /// Called when a save reports what happened on Garmin's side.
    public var onGarmin: @Sendable (GarminPush) -> Void

    public init(source: DataSource,
                onAuthFailure: @escaping @Sendable (APIError) -> Void = { _ in },
                onGarmin: @escaping @Sendable (GarminPush) -> Void = { _ in }) {
        self.source = source
        self.onAuthFailure = onAuthFailure
        self.onGarmin = onGarmin
    }

    // MARK: Plumbing

    private func data(_ request: APIRequest) async throws -> Data {
        do {
            return try await source.send(request)
        } catch let error as APIError {
            if error == .unauthorized { onAuthFailure(error) }
            throw error
        }
    }

    private func decode<T: Decodable>(_ type: T.Type, _ request: APIRequest) async throws -> T {
        let raw = try await data(request)
        do {
            return try JSONDecoder().decode(T.self, from: raw)
        } catch {
            throw APIError.decoding("\(request.path): \(Self.describe(error))")
        }
    }

    static func describe(_ error: Error) -> String {
        guard let e = error as? DecodingError else { return "\(error)" }
        func path(_ c: DecodingError.Context) -> String { c.codingPath.map(\.stringValue).joined(separator: ".") }
        switch e {
        case .keyNotFound(let k, let c): return "missing \(path(c)).\(k.stringValue)"
        case .typeMismatch(_, let c), .valueNotFound(_, let c): return "wrong type at \(path(c))"
        case .dataCorrupted(let c): return "bad data at \(path(c))"
        @unknown default: return "\(e)"
        }
    }

    private func get<T: Decodable>(_ path: String, _ query: [(String, String)] = []) async throws -> T {
        try await decode(T.self, APIRequest("GET", "/api/v2" + path, query: query))
    }
    private func write<B: Encodable, T: Decodable>(_ method: String, _ path: String, _ body: B, timeout: TimeInterval = 30) async throws -> T {
        try await decode(T.self, APIRequest(method, "/api/v2" + path, body: try JSONEncoder().encode(body), timeout: timeout))
    }
    private func run<B: Encodable>(_ method: String, _ path: String, _ body: B) async throws {
        _ = try await data(APIRequest(method, "/api/v2" + path, body: try JSONEncoder().encode(body)))
    }
    private func run(_ method: String, _ path: String, _ query: [(String, String)] = []) async throws {
        _ = try await data(APIRequest(method, "/api/v2" + path, query: query))
    }
    private func saved<B: Encodable>(_ path: String, _ body: B) async throws -> SaveResult {
        let result: SaveResult = try await write("POST", path, body, timeout: 90)
        if let g = result.garmin, !g.message.isEmpty { onGarmin(g) }
        return result
    }
    private static func segment(_ s: String) -> String {
        var allowed = CharacterSet.alphanumerics
        allowed.insert(charactersIn: "-_.~")
        return s.addingPercentEncoding(withAllowedCharacters: allowed) ?? s
    }
    private func dated(_ key: String, _ value: String?) -> [(String, String)] { value.map { [(key, $0)] } ?? [] }

    // MARK: Auth

    public func authStatus() async throws -> AuthStatus { try await decode(AuthStatus.self, APIRequest("GET", "/api/auth/status")) }
    /// A wrong password throws `.server(status: 401, ...)`.
    public func login(password: String) async throws {
        _ = try await data(APIRequest("POST", "/api/auth/login", body: try JSONEncoder().encode(["password": password])))
    }
    public func logout() async throws { _ = try await data(APIRequest("POST", "/api/auth/logout")) }
    /// Turns the one-time code of an OAuth sign-in into the session cookie.
    public func exchange(code: String, verifier: String) async throws {
        _ = try await data(APIRequest("POST", "/api/auth/exchange", body: try JSONEncoder().encode(["code": code, "verifier": verifier])))
    }

    // MARK: Keys and connections

    public func keys() async throws -> KeysData { try await get("/keys") }
    /// An empty value clears the key.
    public func saveKeys(_ updates: [String: String]) async throws -> KeysData {
        try await write("PUT", "/keys", ["updates": updates])
    }
    public func garminStatus() async throws -> GarminStatus { try await decode(GarminStatus.self, APIRequest("GET", "/api/garmin/status")) }
    /// An empty body makes the server use the saved keys.
    public func garminLogin() async throws -> GarminStatus {
        try await decode(GarminStatus.self, APIRequest("POST", "/api/garmin/login", body: Data("{}".utf8), timeout: 60))
    }
    public func garminMFA(code: String) async throws -> GarminStatus {
        try await decode(GarminStatus.self, APIRequest("POST", "/api/garmin/mfa", body: try JSONEncoder().encode(["code": code]), timeout: 60))
    }
    public func fitatuStatus() async throws -> ConnectionStatus { try await decode(ConnectionStatus.self, APIRequest("GET", "/api/fitatu/status")) }
    public func fitatuLogin() async throws {
        _ = try await data(APIRequest("POST", "/api/fitatu/login", body: Data("{}".utf8), timeout: 60))
    }
    public func fitatuDisconnect() async throws { _ = try await data(APIRequest("POST", "/api/fitatu/disconnect")) }
    public func withingsStatus() async throws -> ConnectionStatus { try await decode(ConnectionStatus.self, APIRequest("GET", "/api/withings/status")) }
    public func withingsDisconnect() async throws { _ = try await data(APIRequest("POST", "/api/withings/disconnect")) }

    // MARK: Today, weight, energy, health, sync, settings

    public func today() async throws -> Today { try await get("/today") }
    public func refreshToday() async throws -> Refreshed {
        try await decode(Refreshed.self, APIRequest("POST", "/api/v2/today/refresh", timeout: 90))
    }
    /// Manual burn prediction; nil removes the override.
    public func setBurn(date: String, kcal: Double?) async throws {
        try await run("PUT", "/today/burn", BurnBody(date: date, kcal: kcal))
    }
    public func weight(days: Int = 180) async throws -> WeightData { try await get("/weight", [("days", "\(days)")]) }
    @discardableResult
    public func addWeight(date: String, kg: Double) async throws -> SaveResult { try await saved("/weight", WeightBody(date: date, kg: kg)) }
    public func energy(days: Int = 30) async throws -> EnergyData { try await get("/energy", [("days", "\(days)")]) }
    public func health(days: Int = 90) async throws -> HealthData { try await get("/health", [("days", "\(days)")]) }
    public func goals() async throws -> Goals { try await get("/goals") }
    public func saveGoals(_ patch: GoalsPatch) async throws { try await run("PUT", "/goals", patch) }
    public func sync() async throws -> SyncResponse {
        try await decode(SyncResponse.self, APIRequest("POST", "/api/v2/sync", timeout: 600))
    }
    public func settings() async throws -> Settings { try await get("/settings") }
    public func saveSettings(_ patch: SettingsPatch) async throws { try await run("PUT", "/settings", patch) }
    public func movement(period: MovementPeriod, offset: Int = 0) async throws -> Movement {
        try await get("/movement", [("period", period.rawValue), ("offset", "\(offset)")])
    }

    // MARK: Coach, meals, memory

    public func chat(limit: Int = 50) async throws -> ChatData { try await get("/chat", [("limit", "\(limit)")]) }
    public func send(text: String, image: ImagePayload? = nil) async throws -> ChatReply {
        try await write("POST", "/chat", ChatBody(text: text, image: image), timeout: 180)
    }
    public func meals(date: String) async throws -> MealsDay { try await get("/meals", [("date", date)]) }
    public func addMeal(_ meal: MealDraft) async throws { try await run("POST", "/meals", meal) }
    /// Saves an edited meal. A nil time, carbs or fat is sent as an explicit null (now unknown);
    /// the server reads a missing key as "unchanged", which is what happens to the other nil fields.
    public func editMeal(id: Int, _ meal: MealDraft) async throws { try await run("PATCH", "/meals/\(id)", MealEditBody(meal: meal)) }
    public func deleteMeal(id: Int) async throws { try await run("DELETE", "/meals/\(id)") }
    public func favorites() async throws -> [Favorite] { let r: Items<Favorite> = try await get("/meals/favorites"); return r.items }
    public func memory() async throws -> [MemoryItem] { let r: Items<MemoryItem> = try await get("/memory"); return r.items }
    public func addMemory(category: String, text: String) async throws {
        try await run("POST", "/memory", MemoryBody(category: category, text: text))
    }
    public func editMemory(id: Int, category: String, text: String) async throws {
        try await run("PATCH", "/memory/\(id)", MemoryBody(category: category, text: text))
    }
    public func deleteMemory(id: Int) async throws { try await run("DELETE", "/memory/\(id)") }

    // MARK: Training

    public func readiness() async throws -> Readiness { try await get("/readiness") }
    public func activities(days: Int = 30) async throws -> [Activity] {
        let r: Items<Activity> = try await get("/activities", [("days", "\(days)")]); return r.items
    }
    public func reviews(days: Int) async throws -> [WorkoutReview] {
        let r: Items<WorkoutReview> = try await get("/reviews", [("days", "\(days)")]); return r.items
    }
    /// Asks the model again: the only way a stored assessment changes.
    public func refreshReview(key: String) async throws -> WorkoutReview {
        try await write("POST", "/reviews", ["key": key], timeout: 180)
    }
    public func trainingWeek() async throws -> TrainingWeek { try await get("/training/week") }
    public func nextWorkout(dayId: String? = nil, focus: Focus = .full) async throws -> NextWorkout {
        try await get("/workout/next", dated("day_id", dayId) + (focus == .full ? [] : [("focus", focus.rawValue)]))
    }
    /// Sends the planned session to Garmin as a strength workout.
    public func sendToWatch(dayId: String? = nil, focus: Focus = .full) async throws -> GarminPush {
        let r: GarminPush = try await write("POST", "/workout/send", WatchBody(day_id: dayId, focus: focus), timeout: 90)
        if !r.message.isEmpty { onGarmin(r) }
        return r
    }
    public func pushSettings() async throws -> PushSettings { try await get("/push/settings") }
    @discardableResult
    public func savePushSettings(auto: Bool) async throws -> PushSettings { try await write("PUT", "/push/settings", PushSettings(auto: auto)) }
    public func workouts(limit: Int = 20) async throws -> [Workout] {
        let r: Items<Workout> = try await get("/workouts", [("limit", "\(limit)")]); return r.items
    }
    @discardableResult
    public func addWorkout(_ workout: WorkoutDraft) async throws -> SaveResult { try await saved("/workouts", workout) }
    public func deleteWorkout(id: Int) async throws { try await run("DELETE", "/workouts/\(id)") }

    // MARK: Gym library and plan

    public func equipment() async throws -> [EquipmentItem] { let r: Items<EquipmentItem> = try await get("/equipment"); return r.items }
    public func addEquipment(_ item: EquipmentDraft) async throws { try await run("POST", "/equipment", item) }
    public func editEquipment(id: Int, _ patch: EquipmentDraft) async throws { try await run("PATCH", "/equipment/\(id)", patch) }
    public func deleteEquipment(id: Int) async throws { try await run("DELETE", "/equipment/\(id)") }
    public func program() async throws -> Program { try await get("/program") }
    public func saveProgram(_ program: Program) async throws { try await run("PUT", "/program", program) }
    public func exercises() async throws -> [LibraryExercise] { let r: Items<LibraryExercise> = try await get("/exercises"); return r.items }
    public func addExercise(_ exercise: NewExercise) async throws { try await run("POST", "/exercises", exercise) }
    public func exerciseHistory(key: String) async throws -> ExerciseHistory { try await get("/exercises/\(Self.segment(key))/history") }
    public func garminIndex() async throws -> GarminIndex { try await get("/exercises/garmin") }
    public func exerciseGuide(key: String) async throws -> ExerciseGuide { try await get("/exercises/\(Self.segment(key))/guide") }
    public func plan(start: String? = nil) async throws -> Plan { try await get("/plan", dated("start", start)) }
    public func overrideDay(_ day: PlanOverride) async throws { try await run("PUT", "/plan/day", day) }
    public func resetDay(date: String) async throws { try await run("DELETE", "/plan/day", [("date", date)]) }
    public func planSettings() async throws -> PlanSettings { try await get("/plan/settings") }
    public func savePlanSettings(_ settings: PlanSettings) async throws { try await run("PUT", "/plan/settings", settings) }

    // MARK: Goals

    public func targets() async throws -> [Target] { let r: Items<Target> = try await get("/targets"); return r.items }
    public func targetMetrics() async throws -> [TargetMetric] { let r: Items<TargetMetric> = try await get("/targets/metrics"); return r.items }
    public func addTarget(_ input: TargetInput) async throws { try await run("POST", "/targets", input) }
    public func editTarget(id: Int, _ input: TargetInput) async throws { try await run("PATCH", "/targets/\(id)", input) }
    public func deleteTarget(id: Int) async throws { try await run("DELETE", "/targets/\(id)") }

    // MARK: Health records

    public func bp(days: Int = 180) async throws -> BpData { try await get("/bp", [("days", "\(days)")]) }
    @discardableResult
    public func addBp(_ input: BpInput) async throws -> SaveResult { try await saved("/bp", input) }
    public func deleteBp(id: Int) async throws { try await run("DELETE", "/bp/\(id)") }
    public func labs() async throws -> Labs { try await get("/labs") }
    public func labDetail(code: String) async throws -> LabDetail { try await get("/labs/\(Self.segment(code))") }
    public func labDocuments() async throws -> [LabDocument] { let r: Items<LabDocument> = try await get("/labs/documents"); return r.items }
    /// PDF bytes.
    public func labDocumentFile(id: Int) async throws -> Data {
        try await data(APIRequest("GET", "/api/v2/labs/documents/\(id)/file", expectsJSON: false))
    }
    /// Self-contained, print-ready HTML.
    public func doctorReportHTML() async throws -> Data {
        try await data(APIRequest("GET", "/api/v2/report/doctor", expectsJSON: false))
    }

    // MARK: Performance, sleep, journal

    public func performance(date: String? = nil) async throws -> Performance { try await get("/performance", dated("date", date)) }
    public func performanceHistory(days: Int = 30) async throws -> PerfHistory { try await get("/performance/history", [("days", "\(days)")]) }
    public func journal(date: String) async throws -> Journal { try await get("/journal", [("date", date)]) }
    /// nil removes an entry.
    public func saveJournal(date: String, values: [String: Double?]) async throws {
        try await run("PUT", "/journal", JournalBody(date: date, values: values))
    }
    public func journalInsights() async throws -> JournalInsights { try await get("/journal/insights") }
    public func weeklyReport(end: String? = nil) async throws -> WeeklyReport { try await get("/report/weekly", dated("end", end)) }
    public func sleep(days: Int = 30) async throws -> SleepData { try await get("/sleep", [("days", "\(days)")]) }
}

// MARK: Request bodies (they mirror web/src/api.ts)
private struct BurnBody: Encodable {
    var date: String
    var kcal: Double?
    enum CodingKeys: String, CodingKey { case date, kcal }
    func encode(to encoder: Encoder) throws {
        var c = encoder.container(keyedBy: CodingKeys.self)
        try c.encode(date, forKey: .date)
        try c.encode(kcal, forKey: .kcal) // explicit null clears the override
    }
}
private struct MealEditBody: Encodable {
    var meal: MealDraft
    enum CodingKeys: String, CodingKey { case time, carbs_g, fat_g }
    func encode(to encoder: Encoder) throws {
        try meal.encode(to: encoder)
        var c = encoder.container(keyedBy: CodingKeys.self)
        try c.encode(meal.time, forKey: .time)
        try c.encode(meal.carbs_g, forKey: .carbs_g)
        try c.encode(meal.fat_g, forKey: .fat_g)
    }
}
private struct WeightBody: Encodable { var date: String; var kg: Double }
private struct ChatBody: Encodable { var text: String; var image: ImagePayload? }
private struct MemoryBody: Encodable { var category: String; var text: String }
private struct WatchBody: Encodable { var day_id: String?; var focus: Focus }
private struct JournalBody: Encodable { var date: String; var values: [String: Double?] }
