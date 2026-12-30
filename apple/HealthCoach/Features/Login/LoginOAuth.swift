import CryptoKit
import Foundation

/// The proof that the app exchanging the one-time code is the one that started the sign-in.
struct PKCE {
    static let scheme = "healthcoach"
    let verifier: String
    var challenge: String { Self.base64url(Data(SHA256.hash(data: Data(verifier.utf8)))) }

    init() {
        var random = SystemRandomNumberGenerator() // cryptographically secure on Apple platforms
        verifier = Self.base64url(Data((0..<32).map { _ in UInt8.random(in: .min ... .max, using: &random) }))
    }

    static func base64url(_ data: Data) -> String {
        data.base64EncodedString()
            .replacingOccurrences(of: "+", with: "-")
            .replacingOccurrences(of: "/", with: "_")
            .replacingOccurrences(of: "=", with: "")
    }

    /// healthcoach://auth?code=... or ?error=not_allowed|failed
    static func code(from callback: URL) throws -> String {
        let items = URLComponents(url: callback, resolvingAgainstBaseURL: false)?.queryItems ?? []
        if items.contains(where: { $0.name == "error" && $0.value == "not_allowed" }) { throw AuthCallbackError.notAllowed }
        guard callback.scheme == scheme, let code = items.first(where: { $0.name == "code" })?.value, !code.isEmpty
        else { throw AuthCallbackError.failed }
        return code
    }
}

enum AuthCallbackError: LocalizedError {
    case notAllowed, failed
    var errorDescription: String? {
        switch self {
        case .notAllowed: return tr("To konto nie ma dostępu.", "This account has no access.")
        case .failed: return tr("Logowanie nie powiodło się. Spróbuj ponownie.", "Sign-in failed. Try again.")
        }
    }
}
