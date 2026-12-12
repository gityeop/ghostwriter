import Foundation
import Testing
@testable import Inference

@Suite struct VerifierTests {
    private static let candidates = [
        Candidate(text: " a red car", score: 0), Candidate(text: " the quick brown", score: -1),
        Candidate(text: " the lazy dog", score: -2),
    ]

    private func verifier() -> (Session, FakeContext) {
        let language = ToyLanguage()
        let context = FakeContext(language: language)
        let session = Session(
            vocabulary: language.vocabulary(), context: context, maxBeams: CompletionEngine.maxBeams,
            sequences: CompletionEngine.sequenceCount, rowSlots: 0
        )
        return (session, context)
    }

    @Test func ranksCandidatesInOneDecodeWithSharedPrefixesOnce() throws {
        let (session, context) = verifier()
        var stats = GenerationStats()
        let prompt = session.prepare(prompt: "i saw", partialWord: "", stats: &stats)
        let ranked = try session.rescore(
            Self.candidates, paths: [nil, nil, nil], prompt: prompt, lengthPenalty: 0.7, tokenBudget: nil, abort: AbortSignal(),
            stats: &stats
        )
        #expect(ranked.map(\.text) == [" the quick brown", " the lazy dog", " a red car"])
        #expect(context.decodeCalls == 1)
        // Three prompt tokens, then " a", " the", " a red", " the quick", " the lazy".
        #expect(context.decodedTokens == 8)
        #expect(stats.verifyTokens == 8)
        #expect(context.busySequences == 0)
        #expect(session.isPrefilled(prompt.tokens))

        // The prompt is cached now: the same candidates cost only their own tokens.
        _ = try session.rescore(
            Self.candidates, paths: [nil, nil, nil], prompt: prompt, lengthPenalty: 0.7, tokenBudget: nil, abort: AbortSignal(),
            stats: &stats
        )
        #expect(context.decodeSizes == [8, 5])
    }

    @Test func tokensOverTheBudgetKeepTheDraftProbability() throws {
        let (session, context) = verifier()
        var stats = GenerationStats()
        let prompt = session.prepare(prompt: "i saw", partialWord: "", stats: &stats)
        let paths: [ScoredPath?] = [
            ScoredPath(logprob: -0.3, ends: [2, 6, 10], logprobs: [-0.1, -0.1, -0.1]),
            ScoredPath(logprob: -9, ends: [4, 10, 16], logprobs: [-3, -3, -3]),
            nil,
        ]
        // Room for the prompt and the two first tokens: the third candidate has a token nobody scored.
        let ranked = try session.rescore(
            Self.candidates, paths: paths, prompt: prompt, lengthPenalty: 0.7, tokenBudget: 5, abort: AbortSignal(), stats: &stats
        )
        #expect(context.decodeSizes == [5])
        #expect(ranked.map(\.text) == [" a red car", " the quick brown", " the lazy dog"])
        #expect(ranked[2].score == -2)
        #expect(context.busySequences == 0)
    }
}
