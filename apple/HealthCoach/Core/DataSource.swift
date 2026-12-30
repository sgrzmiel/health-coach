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
    /// Something else than the API answered (a redirect or a web page): wrong address or a gate in front.
    case notAPI
    case server(status: Int, message: String)
    case decoding(String)

    public var errorDescription: String? {
        switch self {
        case .offline: return tr("Brak połączenia z serwerem.", "Cannot reach the server.")
        case .unauthorized: return tr("Wymagane logowanie.", "Sign-in required.")
        case .notAPI: return tr("Pod tym adresem nie odpowiada serwer aplikacji.", "The app server does not answer at this address.")
        case .server(let status, let message): return message.isEmpty ? tr("Błąd serwera (\(status))", "Server error (\(status))") : message
        case .decoding(let what): return tr("Nieoczekiwana odpowiedź serwera. ", "Unexpected server response. ") + what
        }
    }
}
