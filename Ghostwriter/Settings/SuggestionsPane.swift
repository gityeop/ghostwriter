import GWCore
import Inference
import IOKit.ps
import SwiftUI

struct SuggestionsPane: View {
    @Environment(Preferences.self) private var preferences
    @Environment(AppState.self) private var appState
    @State private var practiceText = ""

    var body: some View {
        @Bindable var preferences = preferences
        SettingsPaneView(pane: .suggestions) {
            Section {
                SettingRow(SuggestionsSetting.showSuggestions, isOn: $preferences.completionsEnabled)
            }

            ExpansionSettings()

            Section {
                SettingRow(SuggestionsSetting.length) {
                    Picker("Suggestion length", selection: $preferences.completionLength) {
                        ForEach(CompletionLength.allCases) { length in
                            Text("\(length.title) (\(length.wordRange))").tag(length)
                        }
                    }
                    .pickerStyle(.menu)
                    .fixedSize()
                }
                SettingRow(SuggestionsSetting.insideText, isOn: $preferences.midLineEnabled)
                SettingRow(SuggestionsSetting.drafts, isOn: $preferences.draftEnabled)
            }
            .disabled(preferences.expansionEnabled)

            Section {
                SettingRow(SuggestionsSetting.punctuation, isOn: $preferences.includeTrailingPunctuation)
                    .disabled(preferences.expansionEnabled)
                SettingRow(SuggestionsSetting.space, isOn: $preferences.includeTrailingSpace)
                    .disabled(preferences.expansionEnabled)
                SettingRow(SuggestionsSetting.escape) {
                    Picker("When you press Escape", selection: $preferences.escapeBehavior) {
                        ForEach(EscapeBehavior.allCases) { Text($0.title).tag($0) }
                    }
                    .pickerStyle(.menu)
                    .fixedSize()
                }
                .disabled(preferences.expansionEnabled)
            } header: {
                Text("Accepting")
            } footer: {
                Text(preferences.expansionEnabled ? "Tab replaces the whole reaction. Escape dismisses the preview." :
                    "The keys that accept a suggestion are set in Shortcuts.")
            }

            Section {
                SettingRow(SuggestionsSetting.emoji, isOn: $preferences.emojiEnabled)
                    .disabled(preferences.expansionEnabled)
            } header: {
                Text("Emoji")
            }

            Section {
                SettingRow(SuggestionsSetting.opacity) {
                    Slider(value: $preferences.overlayOpacity, in: 0.2...0.8) {
                        Text("Suggestion opacity")
                    }
                    .frame(width: 200)
                }
                SuggestionPreview(opacity: preferences.overlayOpacity, expands: preferences.expansionEnabled)
                SettingRow(SuggestionsSetting.keyHint, isOn: $preferences.showsAcceptKeyHint)
            } header: {
                Text("Appearance")
            }

            BatterySection()

            if !preferences.expansionEnabled {
                Section {
                    PracticeField(text: $practiceText, placeholder: "Type the start of a sentence and pause\u{2026}")
                        .frame(height: 90)
                        .settingsSearchTarget(SuggestionsSetting.tryIt)
                    if let blocker {
                        Label(blocker, systemImage: "info.circle")
                            .foregroundStyle(.secondary)
                    }
                } header: {
                    Text("Try it here")
                } footer: {
                    Text("Changes above apply here at once. What you type here is not saved or counted in Statistics.")
                }
            }
        }
    }

    private var blocker: String? {
        if !appState.accessibilityGranted { return "Suggestions appear here once Accessibility access is allowed in General." }
        switch appState.modelStatus {
        case .ready: return nil
        case .downloading: return "Suggestions start when the model finishes downloading."
        case .loading: return "The model is loading."
        case .unloadedWhileOff: return "Suggestions are off everywhere."
        case .notInstalled: return "Download a model in Model to get suggestions."
        case .failed: return "The model failed to load. See Model."
        }
    }
}

private struct ExpansionSettings: View {
    @Environment(Preferences.self) private var preferences
    @Environment(AppState.self) private var appState

    var body: some View {
        @Bindable var preferences = preferences
        Section {
            SettingRow(SuggestionsSetting.expand, isOn: $preferences.expansionEnabled)
            if preferences.expansionEnabled {
                Picker("Model provider", selection: $preferences.expansionBackend) {
                    ForEach(ExpansionBackend.allCases, id: \.self) { Text($0.title).tag($0) }
                }
                if preferences.expansionBackend == .local {
                    LabeledContent("Instruction model") {
                        Text(preferences.expansionGGUF.isEmpty ? "None selected" : URL(filePath: preferences.expansionGGUF).lastPathComponent)
                            .lineLimit(1).truncationMode(.middle).help(preferences.expansionGGUF)
                        Button("Choose GGUF…") { chooseModel() }
                    }
                    Text("Choose a ChatML, Llama 3 or EXAONE 4 instruction model. Screen text stays on this Mac.")
                        .foregroundStyle(.secondary)
                } else {
                    Label("Tab을 누르기 전에 짧은 입력과 화면의 직전 메시지 영역이 이 Mac 밖의 아래 API로 전송됩니다.\nCloud mode sends your draft and on-screen message text to this endpoint before you press Tab.",
                          systemImage: "exclamationmark.triangle.fill")
                        .foregroundStyle(.orange)
                        .fixedSize(horizontal: false, vertical: true)
                    let openAI = preferences.expansionBackend == .openAI
                    TextField("HTTPS endpoint", text: openAI ? $preferences.openAIEndpoint : $preferences.anthropicEndpoint)
                    TextField("Model", text: openAI ? $preferences.openAIModel : $preferences.anthropicModel)
                    if let cloud = try? preferences.expansionCloud() {
                        ExpansionKeyEditor(cloud: cloud).id(cloud.account)
                    } else {
                        Text("Enter a model and an HTTPS endpoint without credentials or query parameters.")
                    }
                }
                if !preferences.screenContextEnabled {
                    Text("Enable window text in Context to expand reactions.").foregroundStyle(.secondary)
                }
                if let issue = appState.expansionIssue {
                    Label(issue, systemImage: "info.circle").foregroundStyle(.secondary)
                }
            }
        } footer: {
            Text("Pause after a short draft such as “동의”, “X” or “테스트 먼저” (up to 16 characters). Tab replaces it with one Korean instruction or reply. Keep typing or press Escape to dismiss.")
        }
    }

    private func chooseModel() {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = false
        panel.allowsMultipleSelection = false
        guard panel.runModal() == .OK, let url = panel.url else { return }
        guard url.pathExtension.lowercased() == "gguf" else {
            appState.expansionIssue = "Choose a GGUF model file."
            return
        }
        preferences.expansionGGUF = url.path
    }
}

private struct ExpansionKeyEditor: View {
    let cloud: ExpansionCloud
    @Environment(AppState.self) private var appState
    @State private var draft = ""
    @State private var saving = false
    @State private var saved = false

    var body: some View {
        LabeledContent("API 키") {
            SecureField("API 키", text: $draft, prompt: Text("새 키 입력"))
                .labelsHidden()
                .textFieldStyle(.roundedBorder)
                .frame(minWidth: 140, maxWidth: 260)
                .onChange(of: draft) { if !draft.isEmpty { saved = false } }
                .onDisappear { draft = "" }
            Button("키체인에 저장") { save() }
                .disabled(draft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
        }
        .disabled(saving)
        if saved {
            Label("API 키를 이 Mac의 키체인에 저장했습니다.", systemImage: "checkmark.circle")
        } else {
            Text("클라우드 풀어쓰기에는 API 키가 필요합니다. 저장된 키는 표시하지 않습니다.")
                .foregroundStyle(.secondary)
        }
    }

    private func save() {
        let key = draft
        saving = true
        Task {
            defer { saving = false }
            do {
                try await cloud.saveKey(key)
                draft = ""
                saved = true
                appState.expansionIssue = nil
            } catch {
                appState.expansionIssue = "API 키를 저장하지 못했습니다. 키체인 접근을 확인해 주세요."
            }
        }
    }
}

private struct SuggestionPreview: View {
    let opacity: Double
    let expands: Bool

    var body: some View {
        let typed = expands ? "테스트 먼저" : "Thanks for the update, I\u{2019}ll "
        let suggested = expands ? " → 로그인 오류를 재현하는 테스트부터 작성해 줘." : "send the revised draft tomorrow."
        Text("\(typed)\(Text(suggested).foregroundStyle(.primary.opacity(opacity)))")
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(10)
            .background(.background, in: .rect(cornerRadius: 8))
            .overlay(RoundedRectangle(cornerRadius: 8).strokeBorder(.separator))
            .accessibilityLabel("Preview of a suggestion at the chosen opacity")
    }
}

private struct BatterySection: View {
    @Environment(Preferences.self) private var preferences
    @State private var onBattery = PowerSource.isOnBattery

    var body: some View {
        @Bindable var preferences = preferences
        Section {
            SettingRow(SuggestionsSetting.onDemand, isOn: $preferences.batteryOnDemandOnly)
            SettingRow(SuggestionsSetting.shorterOnBattery, isOn: $preferences.batteryShorterCompletions)
                .disabled(preferences.expansionEnabled)
            SettingRow(SuggestionsSetting.smallerModel, isOn: $preferences.batterySmallerModel)
                .disabled(preferences.expansionEnabled)
        } header: {
            Text("On battery power")
        } footer: {
            Text(onBattery
                 ? "This Mac is on battery now, so these settings are active."
                 : "This Mac is plugged in. These settings apply when it runs on battery.")
        }
        .onAppear { onBattery = PowerSource.isOnBattery }
    }
}

private enum PowerSource {
    static var isOnBattery: Bool {
        guard let info = IOPSCopyPowerSourcesInfo()?.takeRetainedValue(),
              let type = IOPSGetProvidingPowerSourceType(info)?.takeUnretainedValue()
        else { return false }
        return (type as String) == kIOPMBatteryPowerKey
    }
}

extension CompletionLength {
    var wordRange: String {
        switch self {
        case .short: "1\u{2013}2 words"
        case .medium: "2\u{2013}4 words"
        case .long: "4\u{2013}7 words"
        case .veryLong: "7\u{2013}10 words"
        case .ultraLong: "10\u{2013}15 words"
        }
    }
}

enum SuggestionsSetting: SettingKey {
    case showSuggestions, expand, length, insideText, drafts, punctuation, space, escape
    case emoji, opacity, keyHint, onDemand, shorterOnBattery, smallerModel, tryIt

    var text: SettingText {
        switch self {
        case .showSuggestions: SettingText("Show suggestions", keywords: ["enable", "disable", "completions", "autocomplete"])
        case .expand: SettingText("Expand short reactions · 풀어쓰기", keywords: ["prompt", "reaction", "cloud", "local", "GGUF", "OpenAI", "Anthropic", "API key", "API 키", "키체인", "답장"])
        case .length: SettingText("Suggestion length", subtitle: "Shorter suggestions are right more often. Medium suits most writing.", keywords: ["words", "short", "long", "completions"])
        case .insideText: SettingText("Complete inside existing text", subtitle: "Also suggest when there is text after the cursor on the same line.", keywords: ["mid-line", "middle", "cursor"])
        case .drafts: SettingText("Longer drafts on demand", subtitle: "A shortcut writes a sentence or a paragraph from where you are. Set it in Shortcuts.", keywords: ["paragraph", "sentence", "draft"])
        case .punctuation: SettingText("Take punctuation with the next word", subtitle: "Accepting one word also takes a comma or period attached to it.", keywords: ["accept", "comma", "period"])
        case .space: SettingText("Take the space after the next word", keywords: ["accept"])
        case .escape: SettingText("When you press Escape", keywords: ["esc", "dismiss", "pause", "hide"])
        case .emoji: SettingText("Suggest emoji", subtitle: "Type a colon and a word, for example :smile, to pick an emoji.", keywords: ["colon", "smile"])
        case .opacity: SettingText("Suggestion opacity", keywords: ["transparency", "ghost", "grey", "gray", "appearance"])
        case .keyHint: SettingText("Show the accept key after a suggestion", keywords: ["tab", "hint", "keycap", "hide"])
        case .onDemand: SettingText("Only suggest when asked", subtitle: "Suggestions appear only when you press the Suggest Now shortcut.", keywords: ["battery", "power", "on demand"])
        case .shorterOnBattery: SettingText("Shorter suggestions on battery", subtitle: "Short suggestions finish sooner and use less power.", keywords: ["battery", "power"])
        case .smallerModel: SettingText("Use a smaller model", subtitle: "Switches to the smallest downloaded model. Faster and lighter, with somewhat weaker suggestions.", keywords: ["battery", "power"])
        case .tryIt: SettingText("Try it here")
        }
    }
}
