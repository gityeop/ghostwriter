import Foundation
import GWCore

/// Only the conversation column immediately above the draft. Do not send neighbouring chats,
/// the editor, a prior window, the clipboard or OCR text to an expansion backend.
public enum PreviousMessage {
    public static func render(_ elements: [(text: String, frame: CGRect)], for field: FieldSnapshot) -> String? {
        if field.kind == .terminal {
            guard let transcript = field.transcript, !transcript.isEmpty else { return nil }
            return String(transcript.suffix(ShortReaction.messageLimit))
        }
        let box = field.fieldFrame
        guard !box.isEmpty else { return nil }
        let lines = elements.compactMap { item -> TextChunk? in
            let frame = item.frame
            guard !frame.isEmpty, frame.maxY <= box.minY + 2,
                  box.minX < frame.midX, frame.midX < box.maxX,
                  let text = ScreenText.cleaned(item.text, keepShortQuestions: true),
                  text != field.textBefore, text != field.windowTitle, text != field.app.name
            else { return nil }
            return TextChunk(text: text, frame: frame)
        }.sorted { ($0.frame.maxY, $0.frame.minX) > ($1.frame.maxY, $1.frame.minX) }
        guard let last = lines.first else { return nil }
        var parts = [last.text]
        var top = last.frame.minY
        var count = last.text.count
        for line in lines.dropFirst() {
            guard count < ShortReaction.messageLimit, top - line.frame.maxY <= 16 else { break }
            parts.append(line.text)
            count += line.text.count + 1
            top = min(top, line.frame.minY)
        }
        return String(parts.reversed().joined(separator: "\n").suffix(ShortReaction.messageLimit))
    }
}

extension ScreenContextProvider {
    /// Scan after the pause, bypassing the autocomplete cache. The conversation can change in the same field.
    public func previousMessage(for field: FieldSnapshot) async -> String? {
        if field.kind == .terminal { return PreviousMessage.render([], for: field) }
        guard field.app.pid != getpid(), let scan = await AXWindowReader.scan(
            pid: field.app.pid, caret: ScreenText.caretAnchor(field), field: field.fieldFrame, fieldText: field.textBefore
        ) else { return nil }
        return PreviousMessage.render(scan.chunks.map { ($0.text, $0.frame) }, for: field)
    }
}
