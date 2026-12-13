import Foundation
import GWCore
import Inference
import os

enum ExpansionDiagnostics {
    /// Only fixed labels, status numbers and recognized provider codes may leave the request.
    static func failure(_ error: Error, backend: ExpansionBackend) -> String {
        if let failure = error as? ExpansionCloud.Failure {
            Logger.expansion.error("stage=request result=failed reason=\(failure.diagnostic, privacy: .public)")
            if failure.needsAPIKey { return "API 키 확인 · Settings → Suggestions" }
            switch failure {
            case .configuration: return "Suggestions에서 API 주소와 모델을 확인하세요."
            case .keychain: return "API 키를 읽지 못했습니다. 키체인 접근을 확인하세요."
            case .invalidResponse: return "API 응답에서 문장을 읽지 못했습니다."
            case .http(_, .insufficientQuota): return "API 잔액과 사용 한도를 확인하세요."
            case .http(403, _): return "이 API를 사용할 권한이 없습니다 (403)."
            case .http(404, _): return "API 주소나 모델 이름을 확인하세요 (404)."
            case .http(429, _): return "API 요청 한도에 도달했습니다 (429)."
            case .http(let status, _): return "풀어쓰기 API 요청 실패 (HTTP \(status))"
            }
        }
        if let network = error as? URLError {
            Logger.expansion.error("stage=request result=network_error code=\(network.errorCode, privacy: .public)")
            return network.code == .timedOut ? "풀어쓰기 응답 시간이 초과됐습니다." : "풀어쓰기 API에 연결할 수 없습니다."
        }
        Logger.expansion.error("stage=request result=failed provider=\(backend.rawValue, privacy: .public)")
        return backend == .local ? "선택한 풀어쓰기 모델을 확인하세요." : "풀어쓰기 요청을 완료하지 못했습니다."
    }
}
