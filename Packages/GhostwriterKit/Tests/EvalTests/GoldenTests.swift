import CoreGraphics
import Foundation
import Inference
import ScreenContext
import Testing
@testable import gw_eval

@Suite struct GoldenChoices {
    @Test func keepsTheBestCandidateOfEachFirstWord() {
        let candidates = [
            Candidate(text: "홍대에서 보자", score: -1),
            Candidate(text: "홍대에서 만나", score: -1.5),
            Candidate(text: "강남에서 보자", score: -2),
            Candidate(text: "Hongdae!", score: -3),
        ]
        #expect(Choices.distinct(candidates, limit: 3).map(\.text) == ["홍대에서 보자", "강남에서 보자", "Hongdae!"])
        #expect(Choices.distinct(candidates, limit: 1).map(\.text) == ["홍대에서 보자"])
    }

    @Test func typingTakesChoicesInRankOrder() {
        #expect(choiceList(["a b", "a c", "d e"], limit: 2) == ["a b", "d e"])
        #expect(choiceList(["a b", "a c"], limit: 1) == ["a b"])
    }
}

@Suite struct GoldenWindowText {
    @Test func rendersTheSnapshotLikeTheApp() {
        let field = CGRect(x: 400, y: 700, width: 600, height: 60)
        let caret = CGRect(x: 420, y: 710, width: 2, height: 18)
        let text = renderWindowText(
            [
                (text: "이번 주 토요일에 홍대에서 볼래?", frame: CGRect(x: 470, y: 600, width: 420, height: 22)),
                (text: "1시에 만나서 점심 먹자", frame: CGRect(x: 470, y: 650, width: 420, height: 22)),
                (text: "좋아 그럼 토요일 1시에", frame: field),
                (text: "민지", frame: CGRect(x: 470, y: 576, width: 120, height: 20)),
            ],
            fieldText: "좋아 그럼 토요일 1시에", titles: ["KakaoTalk"], caret: caret, field: field
        )
        #expect(text == "이번 주 토요일에 홍대에서 볼래?\n1시에 만나서 점심 먹자")
    }

    @Test func goldenRowsDecode() throws {
        let line = #"{"id": "x", "before": "a ", "truth": "b", "ax": {"caret": [1, 2, 3, 4], "field": [0, 0, 10, 10], "fieldPath": [0], "elements": [{"text": "t", "path": [1], "frame": [0, 20, 5, 5]}]}}"#
        let row = try JSONDecoder().decode(Row.self, from: Data(line.utf8))
        #expect(row.ax?.elements.first?.text == "t")
        #expect(rect(row.ax?.caret ?? []) == CGRect(x: 1, y: 2, width: 3, height: 4))
    }
}
