import Foundation

public struct APIRequest: Sendable {
    public var method: String
    /// Full path starting with "/api/", segments already percent-encoded.
    public var path: String
    public var query: [(String, String)]
    public var body: Data?
    public var timeout: TimeInterval
    /// false for HTML and PDF endpoints.
    public var expectsJSON: Bool

    public init(_ method: String, _ path: String, query: [(String, String)] = [], body: Data? = nil,
                timeout: TimeInterval = 30, expectsJSON: Bool = true) {
        self.method = method; self.path = path; self.query = query; self.body = body
        self.timeout = timeout; self.expectsJSON = expectsJSON
    }
}

/// Where responses come from: the real server or the synthetic demo data.
public protocol DataSource: Sendable {
    func send(_ request: APIRequest) async throws -> Data
}

public enum APIError: Error, Equatable, LocalizedError {
    case offline
    /// The app's own session is missing or expired (HTTP 401).
    case unauthorized
    /// Cloudflare Access (or another gate) answered instead of the API.
    case accessRequired
    case server(status: Int, message: String)
    case decoding(String)

    public var errorDescription: String? {
        switch self {
        case .offline: return tr("Brak połączenia z serwerem.", "Cannot reach the server.")
        case .unauthorized: return tr("Wymagane logowanie.", "Sign-in required.")
        case .accessRequired: return tr("Wymagane logowanie Cloudflare Access.", "Cloudflare Access sign-in required.")
        case .server(let status, let message): return message.isEmpty ? tr("Błąd serwera (\(status))", "Server error (\(status))") : message
        case .decoding(let what): return tr("Nieoczekiwana odpowiedź serwera. ", "Unexpected server response. ") + what
        }
    }
}
