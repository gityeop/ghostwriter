import CoreGraphics
import Foundation
import GWCore
import Inference
import os

/// Explicit launch diagnostic. Only these five public dev examples from eval/golden/expand.jsonl
/// can be sent. It accepts no file, prompt, credentials or endpoint from the command line.
enum ExpansionAPICheck {
    private static let examples: [(FieldKind, String, String)] = [
        // ex-ai-agent-008
        (.aiPrompt, "진행", "웹은 URLComponents로 쿼리 항목을 읽지만 iOS의 InviteParser는 링크 전체에 먼저 퍼센트 디코딩을 적용합니다. 토큰 안에 인코딩된 앰퍼샌드가 들어 있으면 여기서 새 파라미터로 잘립니다. 인증 서버나 만료 정책은 바꾸지 않아도 됩니다. InviteParser에서 쿼리를 분리한 뒤 토큰 값만 디코딩하고 해당 링크로 검증할까요?"),
        // ex-ai-agent-010
        (.aiPrompt, "X", "대상 기기는 전체의 일부입니다. 현재 토큰 조회 API에서 만료 사유를 내려주지 않아서 실패한 기기를 구분하려면 발송 로그와 조인이 필요합니다. 운영 스크립트는 전체 초기화만 지원하고 있고 개별 재등록 기능은 아직 없습니다. 일단 모든 기기의 푸시 토큰을 초기화한 뒤 다음 실행에서 다시 등록하게 할까요?"),
        // ex-messenger-045
        (.chat, "잠깐만", "그럼 지금 공지 채널에 올릴까요? 올리면 전체 멤버한테 알림이 갑니다."),
        // ex-mail-059
        (.email, "월간도", "요청하신 연간 30석 기준 견적서를 첨부합니다. 필요하시면 월간 요금 기준 견적도 보내 드리겠습니다."),
        // ex-other-076
        (.form, "문 앞에", "부재중에는 택배를 경비실에 맡겨도 될까요?"),
    ]

    static func run(preferences: Preferences, state: AppState) async {
        guard preferences.expansionEnabled, preferences.expansionBackend == .openAI,
              preferences.openAIEndpoint == "https://api.openai.com/v1/chat/completions",
              preferences.openAIModel == "gpt-6-luna" else {
            Logger.expansion.notice("stage=public_check result=configuration_mismatch")
            return
        }
        do {
            let cloud = try preferences.expansionCloud()
            var times = [Int]()
            var previews = 0
            for (kind, draft, message) in examples {
                let field = FieldSnapshot(
                    id: FieldID(pid: 0, elementHash: 0), app: AppIdentity(bundleID: "", name: "", pid: 0),
                    textBefore: draft, textAfter: "", caretRect: .zero, fieldFrame: .zero, kind: kind
                )
                guard let cue = ShortReaction(field) else {
                    Logger.expansion.error("stage=public_check result=invalid_fixture")
                    return
                }
                let prompt = InstructionPrompt(reaction: cue, message: message)
                let start = ContinuousClock.now
                let output = try await cloud.expand(prompt)
                let elapsed = (ContinuousClock.now - start).components
                let ms = Int(elapsed.seconds * 1_000 + elapsed.attoseconds / 1_000_000_000_000_000)
                times.append(ms)
                if InstructionPrompt.preview(output, for: cue) != nil { previews += 1 }
                Logger.expansion.notice("stage=public_check request_ms=\(ms, privacy: .public)")
            }
            let median = times.sorted()[times.count / 2]
            Logger.expansion.notice("stage=public_check result=complete requests=\(times.count, privacy: .public) previews=\(previews, privacy: .public) p50_ms=\(median, privacy: .public)")
        } catch {
            state.expansionIssue = ExpansionDiagnostics.failure(error, backend: .openAI)
            Logger.expansion.error("stage=public_check result=failed")
        }
    }
}
