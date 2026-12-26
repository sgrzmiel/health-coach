import Foundation
import Security

/// The remembered app password, one per server. Never stored anywhere else.
public enum PasswordStore {
    private static func query(_ server: String) -> [String: Any] {
        [kSecClass as String: kSecClassGenericPassword,
         kSecAttrService as String: "pl.grzmiel.healthcoach",
         kSecAttrAccount as String: server]
    }
    public static func save(_ password: String, server: String) {
        delete(server: server)
        var q = query(server)
        q[kSecValueData as String] = Data(password.utf8)
        q[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
        SecItemAdd(q as CFDictionary, nil)
    }
    public static func load(server: String) -> String? {
        var q = query(server)
        q[kSecReturnData as String] = true
        q[kSecMatchLimit as String] = kSecMatchLimitOne
        var out: CFTypeRef?
        guard SecItemCopyMatching(q as CFDictionary, &out) == errSecSuccess, let d = out as? Data else { return nil }
        return String(data: d, encoding: .utf8)
    }
    public static func delete(server: String) { SecItemDelete(query(server) as CFDictionary) }
}
