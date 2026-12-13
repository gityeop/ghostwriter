import Foundation
import GWCore
import ScreenContext
import Testing

@Suite struct ExpansionTests {
    private func field(_ text: String, _ kind: FieldKind = .aiPrompt) -> FieldSnapshot {
        FieldSnapshot(
            id: FieldID(pid: 9, elementHash: 43), app: AppIdentity(bundleID: "test", name: "Agent", pid: 9),
            textBefore: text, textAfter: "", caretRect: CGRect(x: 470, y: 722, width: 2, height: 18),
            fieldFrame: CGRect(x: 400, y: 700, width: 680, height: 85), kind: kind
        )
    }

    @Test(arguments: ["O", "X", "동의", "진행 ", "다른 방향", "테스트 먼저", "3번만", "diff만 보여줘"])
    func acceptsShortDraftsIncludingSingleWords(_ text: String) throws {
        let reaction = try #require(ShortReaction(field(text)))
        #expect(reaction.anchor == text)
        #expect(reaction.text == text.trimmingCharacters(in: .whitespaces))
        #expect(reaction.audience == .agent)
    }

    @Test func neverReplacesASelectionOrPartOfALargerDraft() {
        for text in ["", "  ", "테스ㅌ", "예\n진행", String(repeating: "가", count: 17)] {
            #expect(ShortReaction(field(text)) == nil)
        }
        #expect(ShortReaction(field(String(repeating: "나", count: 16))) != nil)
        #expect(ShortReaction(field("O", .code)) == nil)
        #expect(ShortReaction(field("O", .search)) == nil)
        var draft = field("수정")
        draft.textAfter = "뒤쪽"
        #expect(ShortReaction(draft) == nil)
        draft.textAfter = ""
        draft.selectedText = "선택"
        #expect(ShortReaction(draft) == nil)
        draft.selectedText = ""
        draft.textBeforeIsCut = true
        #expect(ShortReaction(draft) == nil)
    }

    @Test func editsAndConversationSwitchesInvalidateAnAnswer() throws {
        let initial = field("동의")
        let cue = try #require(ShortReaction(initial))
        #expect(cue.matches(initial, original: initial))
        #expect(!cue.matches(field("동의하지 않아"), original: initial))
        var read = initial
        read.id.elementHash += 1
        #expect(!cue.matches(read, original: initial))
        read = initial
        read.windowTitle = "다른 대화"
        #expect(!cue.matches(read, original: initial))
        read = initial
        read.url = URL(string: "https://example.org/2")
        #expect(!cue.matches(read, original: initial))
    }

    @Test func isolatesTheLatestVisibleMessageAndClipsItsBeginning() throws {
        let draft = field("O")
        let offer = String(repeating: "먼저 조사했습니다. ", count: 100) + "마지막 파일만 고칠까요?"
        let output = try #require(PreviousMessage.render([
            ("사이드바의 다른 대화", CGRect(x: 35, y: 640, width: 240, height: 40)),
            ("본문 아래의 다른 글", CGRect(x: 460, y: 810, width: 400, height: 40)),
            ("이전 제안은 폐기", CGRect(x: 440, y: 45, width: 340, height: 28)),
            (offer, CGRect(x: 440, y: 130, width: 520, height: 520)),
            ("오후 2:13", CGRect(x: 980, y: 655, width: 64, height: 16)),
            ("필드 내부의 텍스트", draft.fieldFrame),
        ], for: draft))
        #expect(output == String(offer.suffix(ShortReaction.messageLimit)))
        #expect(PreviousMessage.render([], for: draft) == nil)
    }

    @Test func aOneWordKoreanQuestionIsStillACompleteMessage() {
        let bounds = CGRect(x: 450, y: 658, width: 240, height: 20)
        for question in ["진행할까요?", "갈까?"] {
            #expect(PreviousMessage.render([(question, bounds)], for: field("O")) == question)
        }
        for label in ["오후 2:15", "보낸편지함", "닫기"] {
            #expect(PreviousMessage.render([(label, bounds)], for: field("O")) == nil)
        }
    }

    @Test func keepsAdjacentParagraphsInReadingOrder() {
        let lines = [
            ("다시 실행할까요?", CGRect(x: 430, y: 660, width: 360, height: 20)),
            ("이전 대화는 제외합니다.", CGRect(x: 430, y: 480, width: 360, height: 20)),
            ("빌드만 실패했습니다.", CGRect(x: 430, y: 634, width: 360, height: 20)),
        ]
        #expect(PreviousMessage.render(lines, for: field("진행")) == "빌드만 실패했습니다.\n다시 실행할까요?")
    }

    @Test func recognizedAgentTranscriptsOnly() throws {
        var terminal = field("테스트 먼저", .terminal)
        #expect(ShortReaction(terminal) == nil)
        terminal.transcript = "변경할까요?"
        let cue = try #require(ShortReaction(terminal))
        #expect(cue.audience == .agent)
        #expect(PreviousMessage.render([], for: terminal) == "변경할까요?")
        var other = terminal
        other.transcript = "다른 출력"
        #expect(!cue.matches(other, original: terminal))
    }

    @Test func nativeComposersHaveTheSameAudienceAsTheGoldenCases() {
        for bundle in ["com.openai.codex", "com.stablyai.orca"] {
            var input = field("O", .unknown)
            input.app.bundleID = bundle
            #expect(ShortReaction(input)?.audience == .agent)
        }
        var message = field("X", .unknown)
        message.app.bundleID = "com.kakao.KakaoTalkMac"
        #expect(ShortReaction(message)?.audience == .chat)
        message.kind = .search
        #expect(ShortReaction(message) == nil)
    }

    @Test func promptPreservesFreeInputAndSeparatesRecipients() throws {
        let cue = try #require(ShortReaction(field("테스트 먼저")))
        let request = InstructionPrompt(reaction: cue, message: "요청 취소 버그를 수정할까요?")
        #expect(request.user.contains("테스트 먼저"))
        #expect(request.user.contains("요청 취소 버그"))
        #expect(!request.system.contains("요청 취소 버그"))
        #expect(ShortReaction(field("O", .chat))?.audience == .chat)
        #expect(ShortReaction(field("동의", .email))?.audience == .mail)
        #expect(ShortReaction(field("동의", .form))?.audience == .other)
        let rejection = try #require(ShortReaction(field("X")))
        #expect(InstructionPrompt(reaction: rejection, message: "진행할까요?").user.contains("금지"))
        #expect(InstructionPrompt.preview(" X ", for: rejection) == nil)
        #expect(InstructionPrompt.preview("선택지 1\n선택지 2", for: rejection) == nil)
        #expect(InstructionPrompt.preview(" 삭제하지 마.\n", for: rejection) == "삭제하지 마.")
    }
}
