import Foundation
import Testing
@testable import Inference

@Suite struct NarrowedAlternatesTests {
    private func request(_ text: String, alternates: Int) -> CompletionRequest {
        var request = CompletionRequest.toy(text)
        request.tuning.narrowAfterSteps = 1
        request.tuning.narrowedAlternatives = alternates
        return request
    }

    private func firstWords(_ candidates: [Candidate]) -> Set<String> {
        Set(candidates.compactMap { $0.text.split(separator: " ").first.map(String.init) })
    }

    @Test func alternatesKeepOtherFirstWords() async throws {
        let toy = await ToyEngine.make()
        let narrowed = try await toy.engine.complete(request("i saw the", alternates: 0))
        #expect(firstWords(narrowed) == ["quick"])
        // "the" is the word being typed: the narrowed beam goes on with " quick", an alternate ends after " lazy".
        let kept = try await toy.engine.complete(request("i saw the", alternates: 2))
        #expect(kept.map(\.text).contains(" quick brown fox jumps"))
        #expect(kept.map(\.text).contains(" lazy"))
        #expect(firstWords(kept).count == 3)
        #expect(toy.context.busySequences == 0)
    }

    @Test func typingAlongAnAlternateCarriesItOn() async throws {
        let toy = await ToyEngine.make()
        _ = await toy.settle(request("i saw the", alternates: 2))
        let updates = await toy.settle(request("i saw the l", alternates: 2))
        let last = try #require(updates.last { $0.isFinal })
        #expect(last.candidates.first?.text.hasPrefix("azy") == true)
    }
}
