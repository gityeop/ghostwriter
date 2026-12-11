import Foundation
import GWCore
import Testing
@testable import Prompting

@Suite struct Styles {
    let korean = PromptContext(
        appName: "KakaoTalk", fieldKind: .chat, now: sundayAfternoon, screenText: "오늘 점심 뭐 먹을래요",
        textBefore: "오늘 저녁에 뭐 먹을래? 나는 "
    )

    @Test func koreanStyleUsesKoreanWording() {
        var builder = makeBuilder()
        builder.style.preamble = .korean
        builder.style.labels = .korean
        builder.style.languageLine = false
        let text = builder.build(korean).text
        #expect(text.hasPrefix(PromptWording.koreanPreamble))
        #expect(text.contains(PromptWording.korean.screen))
        #expect(text.hasSuffix(PromptWording.korean.typing + "오늘 저녁에 뭐 먹을래? 나는 "))
        #expect(!text.contains("I am writing in Korean."))
        #expect(text.contains("지금은 2026년"))
    }

    @Test func koreanLabelsKeepEnglishTextInEnglish() {
        var builder = makeBuilder()
        builder.style.labels = .korean
        let english = PromptContext(appName: "Mail", fieldKind: .email, now: sundayAfternoon, textBefore: englishParagraph)
        #expect(builder.build(english).text == makeBuilder().build(english).text)
    }

    @Test func midLineClozeShowsTheLineWithABlank() {
        var builder = makeBuilder()
        builder.style.midLineCloze = true
        let context = PromptContext(appName: "Mail", fieldKind: .email, now: sundayAfternoon, textBefore: "회의는 ", textAfter: " 진행될 예정입니다.")
        let text = builder.build(context).text
        let blanks = PromptWording.cloze(korean: true)
        #expect(text.contains(blanks.gapped + "회의는 ____ 진행될 예정입니다.\n\n"))
        #expect(text.hasSuffix(blanks.filled + "회의는 "))
    }

    @Test func midLineLanguageLineOnlyWithTextAfter() {
        var builder = makeBuilder()
        builder.style.languageLine = false
        builder.style.midLineLanguageLine = true
        let midLine = PromptContext(appName: "Mail", fieldKind: .email, now: sundayAfternoon, textBefore: "다음 주 월요일 오전 회의는 ", textAfter: " 진행될 예정입니다.")
        let endOfLine = PromptContext(appName: "Mail", fieldKind: .email, now: sundayAfternoon, textBefore: "다음 주 월요일 오전 회의는 ")
        #expect(builder.build(midLine).text.contains("I am writing in Korean."))
        #expect(!builder.build(endOfLine).text.contains("I am writing in Korean."))
    }

    @Test func standardStyleKeepsStandardStopStrings() {
        #expect(BuiltPrompt.stopStrings(for: .standard) == BuiltPrompt.stopStrings)
    }
}
