import Testing
@testable import Inference

@Suite struct CandidateShapingTests {
    @Test func consensusPutsTheAgreedPrefixFirst() {
        let candidates = [
            Candidate(text: "see you tomorrow night", score: -1),
            Candidate(text: "see you tomorrow morning", score: -1.1),
            Candidate(text: "see you soon", score: -3),
        ]
        let shaped = BeamSearch.withConsensus(candidates, share: 0.6, temperature: 1)
        #expect(shaped.map(\.text) == ["see you tomorrow", "see you tomorrow night", "see you tomorrow morning", "see you soon"])
    }

    @Test func consensusKeepsTheBestWhenEvenItsFirstWordLacksSupport() {
        let candidates = [Candidate(text: "alpha beta", score: -1), Candidate(text: "gamma", score: -1), Candidate(text: "delta", score: -1)]
        #expect(BeamSearch.withConsensus(candidates, share: 0.6, temperature: 1) == candidates)
    }

    @Test func consensusLeavesAWellSupportedCandidateWhole() {
        let candidates = [Candidate(text: "thank you", score: -1), Candidate(text: "thank you so much", score: -4)]
        #expect(BeamSearch.withConsensus(candidates, share: 0.6, temperature: 1) == candidates)
    }

    @Test func consensusCutsOnlyAtWholeWords() {
        let candidates = [Candidate(text: "그럼 내일 봐", score: -1), Candidate(text: "그럼요 내일 봐요", score: -1)]
        #expect(BeamSearch.withConsensus(candidates, share: 0.6, temperature: 1) == candidates)
    }

    @Test func voteRanksTheFirstWordWithMoreWeight() {
        let candidates = [
            Candidate(text: "yes please", score: -1),
            Candidate(text: "no thanks", score: -1.2),
            Candidate(text: "no worries", score: -1.3),
        ]
        let voted = BeamSearch.votingFirstWords(candidates, temperature: 1)
        #expect(voted.map(\.text) == ["no thanks", "no worries", "yes please"])
    }
}
