/// The key named beside a suggestion. Tab is the one people look for, so it is named whenever it takes the
/// suggestion, as the next word or all of it; otherwise the key that takes the next word.
public enum AcceptKeyHint {
    public static func key(word: HotKey, full: HotKey, tabAllowed: Bool) -> HotKey {
        guard tabAllowed else { return word == .tab ? full : word }
        return word == .tab || full == .tab ? .tab : word
    }
}
