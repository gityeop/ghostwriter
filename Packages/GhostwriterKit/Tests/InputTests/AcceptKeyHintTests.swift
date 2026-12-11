import Testing
@testable import Input

@Suite struct AcceptKeyHintTests {
    private let keyAboveTab = HotKey(keyCode: 50)

    @Test func defaultKeysNameTab() {
        #expect(AcceptKeyHint.key(word: .tab, full: keyAboveTab, tabAllowed: true) == .tab)
    }

    @Test func tabTakingTheWholeSuggestionIsStillNamed() {
        #expect(AcceptKeyHint.key(word: keyAboveTab, full: .tab, tabAllowed: true) == .tab)
    }

    @Test func otherKeysNameTheWordKey() {
        let rightArrow = HotKey(keyCode: 124)
        #expect(AcceptKeyHint.key(word: rightArrow, full: keyAboveTab, tabAllowed: true) == rightArrow)
    }

    @Test func appThatKeepsTabNamesTheOtherKey() {
        #expect(AcceptKeyHint.key(word: .tab, full: keyAboveTab, tabAllowed: false) == keyAboveTab)
        #expect(AcceptKeyHint.key(word: keyAboveTab, full: .tab, tabAllowed: false) == keyAboveTab)
    }
}
