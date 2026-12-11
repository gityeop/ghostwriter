import Foundation
import Inference

/// Candidates as distinct choices, for the golden set's hit@k and diversity: candidates that start with the same
/// word are one choice, its most probable candidate.
enum Choices {
    /// The best candidate of each first word, most probable first, at most `limit`.
    static func distinct(_ candidates: [Candidate], limit: Int) -> [Candidate] {
        guard limit > 0 else { return [] }
        var seen = Set<String>()
        var result: [Candidate] = []
        for candidate in candidates.sorted(by: { $0.score > $1.score }) {
            guard seen.insert(firstWord(candidate.text) ?? candidate.text).inserted else { continue }
            result.append(candidate)
            if result.count == limit { break }
        }
        return result
    }

    /// The first word of `text`, lowercased and without punctuation around it; nil when `text` holds no
    /// whole word yet (its first word may still grow).
    static func firstWord(_ text: String, complete: Bool = false) -> String? {
        let trimmed = text.drop { $0.isWhitespace }
        guard let end = trimmed.firstIndex(where: { $0.isWhitespace }) else {
            return complete || trimmed.isEmpty ? nil : key(trimmed)
        }
        return key(trimmed[..<end])
    }

    private static func key(_ word: Substring) -> String? {
        let stripped = word.trimmingCharacters(in: .punctuationCharacters.union(.symbols)).lowercased()
        return stripped.isEmpty ? nil : stripped
    }
}
