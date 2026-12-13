import Foundation
import GWCore
import Security
import os

public enum ExpansionBackend: String, CaseIterable, Sendable {
    case local, openAI, anthropic

    public var title: String {
        switch self {
        case .local: "Local GGUF"
        case .openAI: "OpenAI Chat Completions"
        case .anthropic: "Anthropic Messages"
        }
    }
}

/// Provider and host identify a keychain item. Settings never loads its value into the editor.
public struct ExpansionCloud: Sendable, Equatable {
    public static let keychainService = "com.mshl.ghostwriter.expansion"
    public let backend: ExpansionBackend
    public let endpoint: URL
    public let model: String
    public let account: String

    /// A provider can echo prompts or credentials in an error. Only recognize fixed codes.
    public enum ProviderCode: String, Sendable {
        case insufficientQuota = "insufficient_quota"
        case rateLimit = "rate_limit_exceeded"
        case invalidKey = "invalid_api_key"
        case modelNotFound = "model_not_found"
        case unsupportedParameter = "unsupported_parameter"
        case unsupportedValue = "unsupported_value"
        case accessDenied = "permission_error"
    }

    public enum Failure: Error, Equatable {
        case configuration
        case keychain(OSStatus)
        case invalidResponse
        case http(Int, code: ProviderCode? = nil)

        public var needsAPIKey: Bool {
            switch self {
            case .keychain(errSecItemNotFound), .keychain(errSecDecode), .http(401, _), .http(_, .invalidKey): true
            default: false
            }
        }

        public var diagnostic: String {
            switch self {
            case .configuration: "configuration"
            case .keychain(let status): "keychain(\(status))"
            case .invalidResponse: "invalid_response"
            case .http(let status, let code): "http(\(status)) \(code?.rawValue ?? "unspecified")"
            }
        }
    }

    public init(backend: ExpansionBackend, endpoint: String, model: String) throws {
        guard backend != .local, let url = URL(string: endpoint), url.scheme == "https",
              let host = url.host(), !host.isEmpty, url.user == nil, url.password == nil,
              url.query == nil, url.fragment == nil, !model.trimmingCharacters(in: .whitespaces).isEmpty
        else { throw Failure.configuration }
        self.backend = backend
        self.endpoint = url
        self.model = model
        account = "\(backend.rawValue)@\(host)"
    }

    private var keychainItem: [String: Any] {
        [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: Self.keychainService,
            kSecAttrAccount as String: account,
        ]
    }

    @concurrent
    public func saveKey(_ key: String) async throws {
        let value = key.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !value.isEmpty else { throw Failure.configuration }
        let data = Data(value.utf8)
        var item = keychainItem
        item[kSecValueData as String] = data
        var status = SecItemAdd(item as CFDictionary, nil)
        if status == errSecDuplicateItem {
            status = SecItemUpdate(keychainItem as CFDictionary, [kSecValueData as String: data] as CFDictionary)
        }
        guard status == errSecSuccess else { throw Failure.keychain(status) }
    }

    private func readKey() throws -> String {
        var query = keychainItem
        query[kSecReturnData as String] = true
        query[kSecMatchLimit as String] = kSecMatchLimitOne
        var result: CFTypeRef?
        let status = SecItemCopyMatching(query as CFDictionary, &result)
        guard status == errSecSuccess else { throw Failure.keychain(status) }
        guard let data = result as? Data, let key = String(data: data, encoding: .utf8), !key.isEmpty else {
            throw Failure.keychain(errSecDecode)
        }
        return key
    }

    func request(for prompt: InstructionPrompt, key: String) throws -> URLRequest {
        var request = URLRequest(url: endpoint, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 15)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        let user = ["role": "user", "content": prompt.user]
        var payload: [String: Any]
        switch backend {
        case .openAI:
            request.setValue("Bearer " + key, forHTTPHeaderField: "Authorization")
            payload = [
                "model": model, "max_completion_tokens": 512, "store": false,
                "messages": [["role": "system", "content": prompt.system], user],
            ]
            if model.hasPrefix("gpt-6") { payload["reasoning_effort"] = "low" }
        case .anthropic:
            request.setValue(key, forHTTPHeaderField: "x-api-key")
            request.setValue("2023-06-01", forHTTPHeaderField: "anthropic-version")
            payload = ["model": model, "max_tokens": 128, "system": prompt.system, "messages": [user]]
        case .local: throw Failure.configuration
        }
        request.httpBody = try JSONSerialization.data(withJSONObject: payload)
        return request
    }

    func decode(_ data: Data, status: Int) throws -> String {
        let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any]
        guard (200...299).contains(status) else {
            let error = object?["error"] as? [String: Any]
            let raw = error?["code"] as? String ?? error?["type"] as? String
            throw Failure.http(status, code: raw.flatMap(ProviderCode.init(rawValue:)))
        }
        guard let object else { throw Failure.invalidResponse }
        switch backend {
        case .openAI:
            guard let choices = object["choices"] as? [[String: Any]], let choice = choices.first,
                  choice["finish_reason"] as? String == "stop",
                  let message = choice["message"] as? [String: Any], let value = message["content"] as? String
            else { throw Failure.invalidResponse }
            return value
        case .anthropic:
            guard object["stop_reason"] as? String == "end_turn", let content = object["content"] as? [[String: Any]],
                  let value = content.first(where: { $0["type"] as? String == "text" })?["text"] as? String
            else { throw Failure.invalidResponse }
            return value
        case .local: throw Failure.configuration
        }
    }

    private static let session: URLSession = {
        let config = URLSessionConfiguration.ephemeral
        config.urlCache = nil
        config.httpCookieStorage = nil
        config.urlCredentialStorage = nil
        return URLSession(configuration: config, delegate: StopRedirects(), delegateQueue: nil)
    }()

    @concurrent
    public func expand(_ prompt: InstructionPrompt) async throws -> String {
        try Task.checkCancellation()
        Logger.expansion.notice("stage=keychain result=lookup provider=\(backend.rawValue, privacy: .public)")
        let request = try request(for: prompt, key: readKey())
        try Task.checkCancellation()
        Logger.expansion.notice("stage=request result=sent provider=\(backend.rawValue, privacy: .public)")
        let (data, response) = try await Self.session.data(for: request)
        guard let http = response as? HTTPURLResponse else { throw Failure.invalidResponse }
        Logger.expansion.notice("stage=http status=\(http.statusCode, privacy: .public)")
        return try decode(data, status: http.statusCode)
    }
}

private final class StopRedirects: NSObject, URLSessionTaskDelegate {
    func urlSession(
        _ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
        newRequest request: URLRequest, completionHandler: @escaping @Sendable (URLRequest?) -> Void
    ) {
        completionHandler(nil)
    }
}
