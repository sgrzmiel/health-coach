import SwiftUI

/// The composer's state. It outlives the view, so a reply that takes a minute is not lost
/// when the user switches sections.
@MainActor
final class CoachOutbox: ObservableObject {
    static let shared = CoachOutbox()

    /// The unsent text. Demo and real drafts are kept apart.
    @Published var draft = "" {
        didSet {
            if draft.isEmpty { UserDefaults.standard.removeObject(forKey: draftKey) }
            else { UserDefaults.standard.set(draft, forKey: draftKey) }
        }
    }
    private var draftKey = "coachChatDraft"

    @Published var photo: CoachPhoto?
    /// Text of the message being sent.
    @Published private(set) var pending: String?
    @Published var error: String?
    /// Messages confirmed by the server, shown until the next chat load contains them.
    @Published private(set) var sent: [Message] = []
    private var owner: AnyObject?

    private init() { draft = UserDefaults.standard.string(forKey: draftKey) ?? "" }

    func activate(demo: Bool) {
        let key = demo ? "coachChatDraft.demo" : "coachChatDraft"
        guard key != draftKey else { return }
        draftKey = key
        draft = UserDefaults.standard.string(forKey: key) ?? ""
    }

    /// Forget everything when the data source changes (another server, demo, sign out).
    func attach(_ source: DataSource) {
        let new = source as AnyObject
        if owner !== new {
            reset()
            owner = new
        }
    }

    func reset() {
        photo = nil
        pending = nil
        error = nil
        sent = []
        owner = nil
    }

    func send(_ value: String, session: AppSession) {
        let text = value.trimmingCharacters(in: .whitespacesAndNewlines)
        guard pending == nil, !text.isEmpty || photo != nil else { return }
        attach(session.api.source)
        let api = session.api
        let source = owner
        let attached = photo
        pending = text.isEmpty ? tr("Zdjęcie", "Photo") : text
        error = nil
        photo = nil
        draft = ""
        Task {
            do {
                let reply = try await api.send(text: text, image: attached?.payload)
                guard source === owner else { return }
                sent += [reply.message, reply.reply]
                pending = nil
                session.reloadData() // meals change the numbers on other screens
            } catch {
                guard source === owner else { return }
                pending = nil
                self.error = error.localizedDescription
                draft = text
                photo = attached
            }
        }
    }
}
