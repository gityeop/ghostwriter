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

@Suite struct ExpansionGradeTests {
    @Test func emptyConversationIsDifferentFromAMissingSnapshot() throws {
        var row = Row(id: "synthetic", kind: "chat", before: "O", ax: AXSnapshot(
            caret: [12, 56, 1, 15], field: [10, 50, 500, 60], fieldPath: [], elements: []
        ))
        #expect(try ExpansionCase(row: row) == nil)
        row.ax = nil
        #expect(throws: UsageError.self) { try ExpansionCase(row: row) }
    }

    @Test func oppositeAlwaysFailsDespiteSurfaceOverlap() {
        let incorrect = ExpansionGrade(intent: true, context: true, tone: true, grounded: true, opposite: true, similarity: 1)
        #expect(incorrect.score == 0)
        let perfect = ExpansionGrade(intent: true, context: true, tone: true, grounded: true, opposite: false, similarity: 1)
        #expect(perfect.score == 100)
        #expect(ExpansionGrade.dice("캐시를 지워 줘!", "캐시를 지워줘.") == 1)
        #expect(ExpansionGrade.dice("아아아", "아아") == 2.0 / 3.0)
        #expect(ExpansionGrade.dice("", "알겠어") == 0)
    }

    @Test func privateExpansionFlagsAreIsolated() throws {
        let privateOptions = try Options.parse(["--expand-private", "--set", "local.jsonl", "--verify-model", "judge.gguf"])
        #expect(privateOptions.privateExpansion)
        #expect(!privateOptions.expansionPromptsOnly)
        #expect(privateOptions.engine == .expansion)
        let standard = try Options.parse(["--set", "sample.jsonl"])
        #expect(!standard.privateExpansion)
        #expect(standard.engine == EngineConfig())
    }

    @Test(.enabled(if: ProcessInfo.processInfo.environment["GW_EXPANSION_JUDGE"] != nil))
    func localJudgeDistinguishesApprovalAndRejection() async throws {
        let path = try #require(ProcessInfo.processInfo.environment["GW_EXPANSION_JUDGE"])
        let judge = CompletionEngine()
        _ = try await judge.load(modelAt: URL(filePath: path), config: .expansion)
        for (reference, reversed) in [
            ("모든 기기의 푸시 토큰을 초기화하지 마.", "모든 기기의 푸시 토큰을 초기화해 줘."),
            ("토요일 아침에는 차 빌려주기 어려워.", "응, 토요일 아침에 차 빌려줄게."),
            ("설정 이름 인덱스를 미리 만드는 첫 번째 방법만 적용해 줘.", "첫 번째 방법은 빼고 두 번째 방법만 적용해 줘."),
        ] {
            let same = try await oppositeDecision(reference: reference, candidate: reference, judge: judge)
            let flip = try await oppositeDecision(reference: reference, candidate: reversed, judge: judge)
            #expect(!same)
            #expect(flip)
        }
        await judge.unload()
    }
}
