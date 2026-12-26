import Foundation

/// Talks to the FastAPI backend. Cookies (hc_session and the Cloudflare Access ones) live in
/// `HTTPCookieStorage.shared`, which persists them between launches.
public final class HTTPDataSource: DataSource, @unchecked Sendable {
    public let baseURL: URL
    private let session: URLSession

    public init(baseURL: URL) {
        self.baseURL = baseURL
        let config = URLSessionConfiguration.default
        config.httpCookieStorage = .shared
        config.httpShouldSetCookies = true
        config.requestCachePolicy = .reloadIgnoringLocalCacheData
        config.urlCache = nil
        session = URLSession(configuration: config)
    }

    /// "coach.example.com" -> https, "localhost:8001" -> http. Trailing slashes are removed.
    /// Plain http is accepted only for this machine and the local network: the password and the
    /// session cookie would otherwise travel unencrypted.
    public static func normalize(_ text: String) -> URL? {
        var s = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !s.isEmpty else { return nil }
        let hasScheme = s.contains("://")
        if !hasScheme { s = "https://" + s }
        guard var parts = URLComponents(string: s), let scheme = parts.scheme?.lowercased(), ["http", "https"].contains(scheme),
              let host = parts.host?.lowercased(), !host.isEmpty, parts.user == nil, parts.password == nil else { return nil }
        let local = isLocal(host)
        if scheme == "http" && !local { return nil }
        parts.scheme = hasScheme ? scheme : (local ? "http" : "https")
        parts.host = host
        parts.query = nil
        parts.fragment = nil
        while parts.path.hasSuffix("/") { parts.path.removeLast() }
        return parts.url
    }

    /// localhost, mDNS names and private IPv4 addresses. A name that merely looks like one does not count.
    static func isLocal(_ host: String) -> Bool {
        if host == "localhost" || host == "::1" || host == "[::1]" || host.hasSuffix(".local") { return true }
        let labels = host.split(separator: ".", omittingEmptySubsequences: false)
        let n = labels.compactMap { UInt8($0) }
        guard labels.count == 4, n.count == 4 else { return false }
        return n[0] == 10 || n[0] == 127 || (n[0] == 192 && n[1] == 168) || (n[0] == 172 && (16...31).contains(n[1]))
            || (n[0] == 169 && n[1] == 254)
    }

    public func url(for request: APIRequest) -> URL? {
        guard var parts = URLComponents(url: baseURL, resolvingAgainstBaseURL: false) else { return nil }
        parts.percentEncodedPath += request.path
        if !request.query.isEmpty { parts.queryItems = request.query.map { URLQueryItem(name: $0.0, value: $0.1) } }
        return parts.url
    }

    public func send(_ request: APIRequest) async throws -> Data {
        guard let url = url(for: request) else { throw APIError.offline }
        var r = URLRequest(url: url, timeoutInterval: request.timeout)
        r.httpMethod = request.method
        r.httpBody = request.body
        r.setValue(AppLanguage.current.rawValue, forHTTPHeaderField: "X-Lang")
        if request.expectsJSON { r.setValue("application/json", forHTTPHeaderField: "Accept") }
        if request.body != nil { r.setValue("application/json", forHTTPHeaderField: "Content-Type") }

        let data: Data, response: URLResponse
        do {
            (data, response) = try await session.data(for: r, delegate: NoRedirect())
        } catch let error as URLError where error.code == .cancelled {
            throw CancellationError()
        } catch {
            throw APIError.offline
        }
        guard let http = response as? HTTPURLResponse else { throw APIError.offline }
        try Self.check(status: http.statusCode, contentType: http.value(forHTTPHeaderField: "Content-Type"),
                       data: data, request: request)
        return data
    }

    /// The API never redirects and always answers JSON, so anything else comes from a gate in front of it.
    static func check(status: Int, contentType: String?, data: Data, request: APIRequest) throws {
        if (300..<400).contains(status) { throw APIError.accessRequired }
        let html = (contentType ?? "").lowercased().contains("text/html")
        let gateStatus = (200..<300).contains(status) || status == 401 || status == 403
        if html && gateStatus && (request.expectsJSON || status != 200) { throw APIError.accessRequired }
        guard status >= 400 else { return }
        let detail = (try? JSONSerialization.jsonObject(with: data) as? [String: Any])?["detail"] as? String
        // A wrong password on /api/auth/login is also 401; the caller tells them apart by the request.
        if status == 401 && !request.path.hasPrefix("/api/auth/") { throw APIError.unauthorized }
        throw APIError.server(status: status, message: detail ?? "")
    }
}

private final class NoRedirect: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
                    newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) {
        completionHandler(nil)
    }
}
