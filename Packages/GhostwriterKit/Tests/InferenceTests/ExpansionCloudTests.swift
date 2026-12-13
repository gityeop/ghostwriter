import Foundation
import GWCore
import Security
import Testing
@testable import Inference

@Suite struct ExpansionCloudTests {
    let endpoint = "https://api.example.org/v1/messages"
    let prompt = InstructionPrompt(system: "One reply", user: "일정을 옮길까요? X")

    @Test func openAIContract() throws {
        let cloud = try ExpansionCloud(backend: .openAI, endpoint: endpoint, model: "gpt-6-luna")
        let key = UUID().uuidString
        let request = try cloud.request(for: prompt, key: key)
        #expect(request.httpMethod == "POST")
        #expect(request.value(forHTTPHeaderField: "Authorization") == "Bearer " + key)
        #expect(request.value(forHTTPHeaderField: "x-api-key") == nil)
        let data = try #require(request.httpBody)
        #expect(!String(decoding: data, as: UTF8.self).contains(key))
        let body = try #require(try JSONSerialization.jsonObject(with: data) as? [String: Any])
        #expect(body["model"] as? String == "gpt-6-luna")
        #expect(body["store"] as? Bool == false)
        #expect(body["reasoning_effort"] as? String == "low")
        #expect((body["messages"] as? [[String: String]])?.map { $0["content"] } == [prompt.system, prompt.user])
        let answer = Data(#"{"choices":[{"message":{"content":"옮기지 말아 주세요."},"finish_reason":"stop"}]}"#.utf8)
        #expect(try cloud.decode(answer, status: 200) == "옮기지 말아 주세요.")
        #expect(throws: ExpansionCloud.Failure.http(401)) { try cloud.decode(answer, status: 401) }
    }

    @Test func missingOrRejectedKeysNeedSetup() {
        #expect(ExpansionCloud.Failure.keychain(errSecItemNotFound).needsAPIKey)
        #expect(ExpansionCloud.Failure.keychain(errSecDecode).needsAPIKey)
        #expect(ExpansionCloud.Failure.http(401).needsAPIKey)
        #expect(!ExpansionCloud.Failure.keychain(errSecInteractionNotAllowed).needsAPIKey)
        #expect(!ExpansionCloud.Failure.http(429).needsAPIKey)
    }

    @Test func onlyAllowlistedErrorCodesCanReachDiagnostics() throws {
        let cloud = try ExpansionCloud(backend: .openAI, endpoint: endpoint, model: "gpt-6-luna")
        let quota = Data(#"{"error":{"code":"insufficient_quota","message":"do not log this"}}"#.utf8)
        #expect(throws: ExpansionCloud.Failure.http(429, code: .insufficientQuota)) {
            try cloud.decode(quota, status: 429)
        }
        let untrusted = Data(#"{"error":{"code":"untrusted server text","message":"do not log this"}}"#.utf8)
        #expect(throws: ExpansionCloud.Failure.http(400)) { try cloud.decode(untrusted, status: 400) }
        #expect(ExpansionCloud.Failure.http(400).diagnostic == "http(400) unspecified")
        #expect(throws: ExpansionCloud.Failure.http(503)) { try cloud.decode(Data(), status: 503) }
        #expect(throws: ExpansionCloud.Failure.invalidResponse) { try cloud.decode(Data(), status: 200) }
    }

    @Test func anthropicContract() throws {
        let cloud = try ExpansionCloud(backend: .anthropic, endpoint: endpoint, model: "two")
        let key = UUID().uuidString
        let request = try cloud.request(for: prompt, key: key)
        #expect(request.value(forHTTPHeaderField: "x-api-key") == key)
        #expect(request.value(forHTTPHeaderField: "anthropic-version") == "2023-06-01")
        #expect(request.value(forHTTPHeaderField: "Authorization") == nil)
        let data = try #require(request.httpBody)
        let json = try #require(try JSONSerialization.jsonObject(with: data) as? [String: Any])
        #expect(json["system"] as? String == prompt.system)
        #expect((json["messages"] as? [[String: String]])?.first?["content"] == prompt.user)
        let answer = Data(#"{"content":[{"type":"text","text":"변경하지 마세요."}],"stop_reason":"end_turn"}"#.utf8)
        #expect(try cloud.decode(answer, status: 200) == "변경하지 마세요.")
        let partial = Data(#"{"content":[{"type":"text","text":"변경"}],"stop_reason":"max_tokens"}"#.utf8)
        #expect(throws: ExpansionCloud.Failure.invalidResponse) { try cloud.decode(partial, status: 200) }
    }

    @Test func endpointAndKeychainAreScopedToProviderAndHost() throws {
        for url in ["http://example.org", "https://user@example.org", "https://example.org?token=x", ""] {
            #expect(throws: ExpansionCloud.Failure.configuration) {
                try ExpansionCloud(backend: .openAI, endpoint: url, model: "one")
            }
        }
        let open = try ExpansionCloud(backend: .openAI, endpoint: endpoint, model: "one")
        let other = try ExpansionCloud(backend: .anthropic, endpoint: endpoint, model: "two")
        #expect(open.account != other.account)
        #expect(open.account.contains("api.example.org"))
    }

    @Test func instructionPrefixesRespectTheModelTemplate() throws {
        let chat = try InstructionFormat(template: "<|im_start|> user <|im_end|> enable_thinking")
        #expect(chat.headers.2.hasSuffix("<think>\n\n</think>\n\n"))
        let plain = try InstructionFormat(template: "<|im_start|> user <|im_end|>")
        #expect(!plain.headers.2.contains("think"))
        let llama = try InstructionFormat(template: "<|start_header_id|> user <|eot_id|>")
        #expect(llama.headers.2.contains("<|start_header_id|>assistant"))
        let exa = try InstructionFormat(template: "[|endofturn|] [|assistant|] enable_thinking")
        #expect(exa.headers.2.contains("[|assistant|]"))
        #expect(throws: InferenceError.self) { try InstructionFormat(template: "plain text") }
    }
}
