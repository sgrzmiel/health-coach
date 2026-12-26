import Foundation

public enum MealConfidence: String, TolerantEnum { case low, medium, high, unknown }
public enum MealOrigin: String, TolerantEnum { case chat, manual, favorite, unknown }

public struct Meal: Codable, Hashable, Sendable, Identifiable {
    public var id: Int
    public var date: String
    public var time: String?
    public var name: String
    public var kcal: Double
    public var protein_g: Double
    public var carbs_g: Double?
    public var fat_g: Double?
    public var confidence: MealConfidence
    public var origin: MealOrigin
}
/// POST /meals, and PATCH /meals/{id} (see `APIClient.editMeal` for what nil means there).
public struct MealDraft: Codable, Hashable, Sendable {
    public var date: String?
    public var time: String?
    public var name: String?
    public var kcal: Double?
    public var protein_g: Double?
    public var carbs_g: Double?
    public var fat_g: Double?
    public var confidence: MealConfidence?
    public var origin: MealOrigin?
    public init(date: String? = nil, time: String? = nil, name: String? = nil, kcal: Double? = nil, protein_g: Double? = nil,
                carbs_g: Double? = nil, fat_g: Double? = nil, confidence: MealConfidence? = nil, origin: MealOrigin? = nil) {
        self.date = date; self.time = time; self.name = name; self.kcal = kcal; self.protein_g = protein_g
        self.carbs_g = carbs_g; self.fat_g = fat_g; self.confidence = confidence; self.origin = origin
    }
}
public struct Favorite: Codable, Hashable, Sendable, Identifiable {
    public var time: String?
    public var name: String
    public var kcal: Double
    public var protein_g: Double
    public var carbs_g: Double?
    public var fat_g: Double?
    public var confidence: MealConfidence?
    public var origin: MealOrigin?
    public var id: String { name }
}
public struct MealsDay: Codable, Hashable, Sendable {
    public struct Total: Codable, Hashable, Sendable {
        public var kcal: Double?
        public var protein_g: Double?
        public var carbs_g: Double?
        public var fat_g: Double?
    }
    public var meals: [Meal]
    public var total: Total
}

public struct Message: Codable, Hashable, Sendable, Identifiable {
    public enum Role: String, TolerantEnum { case user, assistant, unknown }
    public var id: Int
    public var role: Role
    public var text: String
    /// ISO 8601 timestamp (UTC)
    public var created_at: String
    public var meals: [Meal]
    public var model: String?
    public var has_image: Bool
}
public struct ChatData: Codable, Hashable, Sendable { public var messages: [Message] }
public struct ChatReply: Codable, Hashable, Sendable {
    public var message: Message
    public var reply: Message
}
public struct ImagePayload: Codable, Hashable, Sendable {
    /// image/jpeg, image/png, image/gif or image/webp; base64 at most 7 000 000 characters.
    public var media_type: String
    public var data_base64: String
    public init(media_type: String, data_base64: String) { self.media_type = media_type; self.data_base64 = data_base64 }
}

public struct MemoryItem: Codable, Hashable, Sendable, Identifiable {
    public var id: Int
    /// profile, goal, health, preference, equipment, decision, event
    public var category: String
    public var text: String
    public var updated_at: String
}
