import Foundation
import Testing
@testable import Inference

@Suite struct ConfidenceCutTests {
    /// "ab cd ef" after a 2-byte prefix, one token per word with its leading space.
    private func path(_ probabilities: [Double]) -> ScoredPath {
        var path = ScoredPath(logprob: 0, ends: [2], logprobs: [log(0.9)])
        for (end, p) in zip([4, 7, 10], probabilities) { path = path.appending(end: end, logprob: log(p)) }
        return path
    }

    @Test func cutsWhereTheRunningProbabilityDrops() {
        let p = path([0.9, 0.8, 0.2])
        #expect(BeamSearch.confidenceCut("ab cd ef", path: p, base: 2, threshold: 0.5) == "ab cd")
        #expect(BeamSearch.confidenceCut("ab cd ef", path: p, base: 2, threshold: 0.1) == "ab cd ef")
    }

    @Test func keepsTheFirstWord() {
        #expect(BeamSearch.confidenceCut("ab cd ef", path: path([0.1, 0.9, 0.9]), base: 2, threshold: 0.5) == "ab")
    }
}
