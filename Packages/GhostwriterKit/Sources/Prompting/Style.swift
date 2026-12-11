import Foundation
import GWCore

/// How the prompt around the user's text is worded. The default is the app's English wording; the others are
/// experiments for Korean writing (eval/golden), switched on with gw-eval flags.
public struct PromptStyle: Sendable, Hashable {
    public enum Preamble: String, Sendable, CaseIterable { case english, korean, none }
    /// `english` labels every section; `korean` uses Korean labels when the text before the caret is Korean;
    /// `natural` keeps only a light Korean or English label before the user's text.
    public enum Labels: String, Sendable, CaseIterable { case english, korean, natural }
    /// `full` is one line per fact; `short` is one line ("KakaoTalk · 채팅"); `none` drops them.
    public enum Environment: String, Sendable, CaseIterable { case full, short, none }

    public var preamble = Preamble.english
    public var labels = Labels.english
    public var environment = Environment.full
    public var languageLine = true
    /// The text after the caret goes right before the user's text, after the language and date lines.
    public var afterNextToText = false
    /// With text after the caret: show the line with a blank at the caret, then the line again for the model to fill.
    public var midLineCloze = false
    /// The language line when text follows the caret; nil follows `languageLine`.
    public var midLineLanguageLine: Bool?

    public init() {}

    public static let standard = PromptStyle()

    /// Korean by the detected language, or, when the text is too short to tell, by any Hangul in it.
    static func isKorean(language: String?, text: String) -> Bool {
        if let language { return language.hasPrefix("ko") }
        return text.unicodeScalars.contains { (0xAC00...0xD7A3).contains($0.value) || (0x3131...0x318E).contains($0.value) }
    }

    func wording(korean: Bool) -> PromptWording {
        var wording = PromptWording.english
        switch labels {
        case .english: break
        case .korean: if korean { wording = .korean }
        case .natural: wording = korean ? .koreanNatural : .englishNatural
        }
        switch preamble {
        case .english: wording.preamble = PromptText.preamble
        case .korean: wording.preamble = PromptWording.koreanPreamble
        case .none: wording.preamble = ""
        }
        return wording
    }
}

/// Section labels for one prompt.
struct PromptWording {
    var preamble: String
    var instructions: String
    var examples: String
    var clipboard: String
    var screen: String
    var after: String
    var typing: String
    var typingMidLine: String
    var recentWindowStart: String

    static let english = PromptWording(
        preamble: PromptText.preamble, instructions: PromptText.instructionsLabel, examples: PromptText.examplesLabel,
        clipboard: PromptText.clipboardLabel, screen: PromptText.screenLabel, after: PromptText.afterLabel,
        typing: PromptText.typingLabel, typingMidLine: PromptText.typingMidLineLabel, recentWindowStart: PromptText.recentWindowLabelStart
    )

    static let koreanPreamble = "Mac에서 글을 쓰는 중이다. 내 글은 맨 끝에 있고, 그 앞은 참고할 만한 주변 글이다.\n\n"

    static let korean = PromptWording(
        preamble: koreanPreamble, instructions: "나와 내 글투에 대한 메모:\n", examples: "내가 예전에 쓴 글:\n",
        clipboard: "최근에 복사한 글:\n", screen: "화면에 보이는 글:\n", after: "커서 바로 뒤에 오는 글:\n",
        typing: "내가 쓰는 글:\n\n", typingMidLine: "내가 쓰는 글 (커서 앞까지):\n\n", recentWindowStart: "방금 보던 창의 글"
    )

    static let koreanNatural = PromptWording(
        preamble: "", instructions: "메모:\n", examples: "예전 글:\n", clipboard: "복사한 글:\n", screen: "화면:\n",
        after: "뒤에 이어지는 글:\n", typing: "내 글:\n", typingMidLine: "내 글:\n", recentWindowStart: "이전 창"
    )

    static let englishNatural = PromptWording(
        preamble: "", instructions: "Notes:\n", examples: "Earlier writing:\n", clipboard: "Copied:\n", screen: "Screen:\n",
        after: "Continues with:\n", typing: "My text:\n", typingMidLine: "My text:\n", recentWindowStart: "Previous window"
    )

    static let all = [english, korean, koreanNatural, englishNatural]

    static let blank = "____"

    static func cloze(korean: Bool) -> (gapped: String, filled: String) {
        korean
            ? ("내가 쓰는 글 (빈칸 ____ 이 커서 자리):\n\n", "빈칸을 채운 같은 줄:\n\n")
            : ("What I am writing (the blank ____ is my cursor):\n\n", "The same line with the blank filled in:\n\n")
    }

    var labels: [String] { [instructions, examples, clipboard, screen, after, typing, typingMidLine] }

    static var clozeLabels: [String] { [cloze(korean: true), cloze(korean: false)].flatMap { [$0.gapped, $0.filled] } + [blank] }

    func recentWindowLabel(_ window: PromptContext.RecentWindow) -> String {
        let app = EnvironmentLines.singleLine(window.appName)
        let title = EnvironmentLines.singleLine(window.title).flatMap { title in
            title.caseInsensitiveCompare(app ?? "") == .orderedSame ? nil : "\"\(title)\""
        }
        let parts = [app, title, EnvironmentLines.singleLine(window.host)].compactMap { $0 }
        guard !parts.isEmpty else { return recentWindowStart + ":\n" }
        return recentWindowStart + " (" + parts.joined(separator: ", ") + "):\n"
    }
}

extension EnvironmentLines {
    /// The date line in Korean, rounded down to 15 minutes like the English one.
    static func koreanDateLine(_ now: Date, timeZone: TimeZone) -> String {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = timeZone
        let parts = calendar.dateComponents([.year, .month, .day, .weekday, .hour, .minute], from: now)
        let hour = parts.hour ?? 0
        let minute = (parts.minute ?? 0) / 15 * 15
        let weekday = Array("일월화수목금토")[((parts.weekday ?? 1) - 1 + 7) % 7]
        let clockHour = hour % 12 == 0 ? 12 : hour % 12
        let period = hour < 12 ? "오전" : "오후"
        let clock = minute == 0 ? "\(clockHour)시" : "\(clockHour)시 \(minute)분"
        return "지금은 \(parts.year ?? 2000)년 \(parts.month ?? 1)월 \(parts.day ?? 1)일 \(weekday)요일 \(period) \(clock)쯤이다."
    }

    /// One line: the app, the window title or site, and the kind of field, in the text's language.
    static func short(for context: PromptContext, korean: Bool) -> [String] {
        let app = singleLine(context.appName)
        var parts: [String] = []
        if let app { parts.append(app) }
        if let title = singleLine(context.windowTitle), title.caseInsensitiveCompare(app ?? "") != .orderedSame {
            parts.append(title)
        }
        if let domain = singleLine(context.domain) { parts.append(domain) }
        if let kind = shortKind(context.fieldKind, korean: korean) { parts.append(kind) }
        if let label = singleLine(context.fieldLabel) { parts.append(label) }
        return parts.isEmpty ? [] : [parts.joined(separator: " · ")]
    }

    static func shortKind(_ kind: FieldKind, korean: Bool) -> String? {
        switch kind {
        case .email: korean ? "메일" : "email"
        case .chat: korean ? "채팅" : "chat"
        case .document: korean ? "문서" : "document"
        case .search: korean ? "검색" : "search"
        case .terminal: korean ? "AI 에이전트 프롬프트" : "AI agent prompt"
        case .code: korean ? "코드" : "code"
        case .form: korean ? "입력 양식" : "form"
        case .aiPrompt: korean ? "AI 프롬프트" : "AI prompt"
        case .unknown: nil
        }
    }
}
