// Alternate entry point for an unsigned, isolated measurement build. It never starts AppDelegate,
// a key monitor, an updater, an AX scan or an overlay window. No system event is posted.
import AppKit
import GWCore
import Inference
import Overlay

@main
struct ExpansionProbe {
    static func main() async throws {
        let input = CommandLine.arguments[1]
        let engine = CompletionEngine()
        let overlay = GhostOverlay()
        let state = AppState()
        let defaults = UserDefaults(suiteName: "expansion-probe-\(UUID())")!
        let settings = Preferences(defaults: defaults)
        precondition(!settings.expansionEnabled && settings.expansionBackend == .local)
        let field = FieldSnapshot(
            id: FieldID(pid: 42, elementHash: 1), app: AppIdentity(bundleID: "probe", name: "Agent", pid: 42),
            textBefore: "테스트 먼저", textAfter: "", caretRect: .zero, fieldFrame: .zero, kind: .aiPrompt
        )
        let cue = ShortReaction(field)!
        let prompt = InstructionPrompt(reaction: cue, message: "정렬 순서가 잘못된 목록을 수정할까요?")
        let isCloud = input == "--cloud-client"
        let preview: String
        if isCloud {
            // No request or credential lookup. This measures the client's idle cost, excluding the network stack.
            let cloud = try ExpansionCloud(backend: .openAI, endpoint: settings.openAIEndpoint, model: settings.openAIModel)
            state.modelStatus = .ready(name: cloud.model)
            preview = "목록 정렬 테스트부터 작성해 줘."
        } else {
            let info = try await engine.load(modelAt: URL(filePath: input), config: .expansion)
            state.modelStatus = .ready(name: info.name)
            preview = try await engine.expand(prompt)
        }
        let shown = ActiveSuggestion(fieldID: field.id, anchor: cue.anchor, candidates: [preview], kind: .expansion)
        let edit = shown.insertion(of: "ignored partial word")
        precondition(edit.text == preview && edit.replacing == field.textBefore.count)
        precondition(shown.advanced(to: cue.anchor + " 더") == nil && shown.advanced(to: cue.anchor) == shown)
        precondition(!overlay.isVisible)
        try await Task.sleep(for: .milliseconds(250))
        withExtendedLifetime((settings, state, overlay, shown)) {
            var info = mach_task_basic_info()
            var count = mach_msg_type_number_t(MemoryLayout<mach_task_basic_info>.size / MemoryLayout<integer_t>.size)
            let status = withUnsafeMutablePointer(to: &info) {
                $0.withMemoryRebound(to: integer_t.self, capacity: Int(count)) {
                    task_info(mach_task_self_, task_flavor_t(MACH_TASK_BASIC_INFO), $0, &count)
                }
            }
            precondition(status == KERN_SUCCESS)
            print("residentBytes=\(info.resident_size) previewCharacters=\(preview.count)")
        }
        await engine.unload()
    }
}
