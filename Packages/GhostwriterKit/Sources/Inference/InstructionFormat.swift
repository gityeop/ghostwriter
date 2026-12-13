import Foundation

/// The two-message, non-thinking generation prefixes of the supported GGUF chat templates.
enum InstructionFormat: Equatable {
    case chatML(thinking: Bool)
    case llama3
    case exaone4

    init(template: String) throws {
        if template.contains("<|im_start|>"), template.contains("<|im_end|>") {
            self = .chatML(thinking: template.contains("enable_thinking"))
        } else if template.contains("<|start_header_id|>"), template.contains("<|eot_id|>") {
            self = .llama3
        } else if template.contains("[|endofturn|]"), template.contains("[|assistant|]"), template.contains("enable_thinking") {
            self = .exaone4
        } else {
            throw InferenceError.unsupportedModel("use a ChatML, Llama 3 or EXAONE 4 instruction model")
        }
    }

    var headers: (String, String, String) {
        switch self {
        case .exaone4:
            return ("[|system|]\n", "[|endofturn|]\n[|user|]\n", "[|endofturn|]\n[|assistant|]\n<think>\n\n</think>\n\n")
        case .chatML(let thinking):
            let prefix = thinking ? "<think>\n\n</think>\n\n" : ""
            return ("<|im_start|>system\n", "<|im_end|>\n<|im_start|>user\n", "<|im_end|>\n<|im_start|>assistant\n" + prefix)
        case .llama3:
            return (
                "<|start_header_id|>system<|end_header_id|>\n\n",
                "<|eot_id|><|start_header_id|>user<|end_header_id|>\n\n",
                "<|eot_id|><|start_header_id|>assistant<|end_header_id|>\n\n"
            )
        }
    }
}

extension EngineConfig {
    public static var expansion: Self {
        var config = EngineConfig()
        config.contextSize = 2048
        config.batchSize = 128
        config.cacheType = .q8_0
        return config
    }
}
