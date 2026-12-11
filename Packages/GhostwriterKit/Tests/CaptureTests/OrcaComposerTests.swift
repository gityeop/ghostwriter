import CoreGraphics
import Foundation
import GWCore
import Testing
@testable import Capture

@Suite struct OrcaComposerTests {
    @Test func tiptapEditorInAVSCodeForkIsAComposer() {
        let classes = ["tiptap", "ProseMirror", "whitespace-pre-wrap", "break-words"]
        #expect(FieldReader.isAgentComposer(domClasses: classes, ancestorTokens: [], ancestorDescriptions: []))
    }

    /// Measured in Orca: the chat input is one line tall and narrow, which only a prompt input may be.
    @Test func oneLineChatInputIsNotTooSmallAsAPrompt() {
        let input = CGRect(x: 1604, y: 969, width: 283, height: 28)
        #expect(FieldReader.isTooSmall(input, length: 0, kind: .unknown, bundleID: AppCatalog.orca))
        #expect(!FieldReader.isTooSmall(input, length: 0, kind: .aiPrompt, bundleID: AppCatalog.orca))
    }

    @Test func monacoInputIsNoComposer() {
        let classes = ["inputarea", "monaco-mouse-cursor-text"]
        #expect(!FieldReader.isAgentComposer(domClasses: classes, ancestorTokens: ["monaco-editor"], ancestorDescriptions: []))
    }

    @Test func knownComposersStillMatch() {
        #expect(FieldReader.isAgentComposer(domClasses: ["aislash-editor-input"], ancestorTokens: [], ancestorDescriptions: []))
        #expect(FieldReader.isAgentComposer(domClasses: [], ancestorTokens: ["workbench.panel.chat.view"], ancestorDescriptions: []))
        #expect(FieldReader.isAgentComposer(domClasses: [], ancestorTokens: [], ancestorDescriptions: ["Codex"]))
    }
}

@Suite struct PlaceholderValueTests {
    private let placeholder = "답장하거나 옵션을 선택하세요"

    private func text(before: String = "", after: String, afterIsCut: Bool = false) -> ExtractedText {
        ExtractedText(
            before: before, selected: "", after: after, totalLength: (before + after).utf16.count, beforeIsCut: false,
            afterIsCut: afterIsCut, path: .value, location: .range(CFRange(location: before.utf16.count, length: 0))
        )
    }

    @Test func emptyEditorShowingItsLabelIsEmpty() {
        #expect(FieldReader.showsPlaceholder(text(after: placeholder + "\n"), hints: [placeholder]))
        #expect(FieldReader.showsPlaceholder(text(after: placeholder), hints: ["  \(placeholder) "]))
    }

    @Test func typedTextIsKept() {
        #expect(!FieldReader.showsPlaceholder(text(before: "안녕", after: ""), hints: [placeholder]))
        #expect(!FieldReader.showsPlaceholder(text(after: "다른 글\n"), hints: [placeholder]))
        #expect(!FieldReader.showsPlaceholder(text(before: "x", after: placeholder), hints: [placeholder]))
    }

    @Test func emptyValueOrNoHintsIsNoPlaceholder() {
        #expect(!FieldReader.showsPlaceholder(text(after: "\n"), hints: [""]))
        #expect(!FieldReader.showsPlaceholder(text(after: placeholder), hints: []))
        #expect(!FieldReader.showsPlaceholder(text(after: placeholder, afterIsCut: true), hints: [placeholder]))
    }
}
