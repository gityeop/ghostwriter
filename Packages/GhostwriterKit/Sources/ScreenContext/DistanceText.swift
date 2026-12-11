import CoreGraphics
import Foundation

/// How window text is picked and ordered for the prompt. `.reading` is the app's: the nearest text by screen
/// distance, in reading order. The others order the window's elements by their distance from the field.
public enum WindowTextOrder: String, Sendable, Hashable, CaseIterable {
    case reading
    /// Edges between the element and the field in the Accessibility tree, ties by document order.
    case tree
    /// Place in document order relative to the field.
    case order
    /// The screen score (`ScreenText.score`).
    case screen
    /// The sum of the three ranks.
    case mixed
}

public struct DistanceTextOptions: Sendable, Hashable {
    public var order: WindowTextOrder = .reading
    /// Elements kept, nearest first; nil keeps all that fit.
    public var maxElements: Int?
    /// Nearest element last, next to the typed text; otherwise nearest first.
    public var nearestLast = true
    /// Keep short pieces of text (names, labels) that `ScreenText.cleaned` drops.
    public var keepShort = false
    /// Join a short element to the sibling text after it ("name: text"), the way chat threads and forms pair a
    /// speaker or label with its text.
    public var pairLabels = false
    /// Drop elements whose tree distance exceeds the nearest kept element's by more than this.
    public var treeSlack: Int?
    /// Keep only elements whose common ancestor with the field is at most this many levels above the deepest
    /// such ancestor of any element: the field's own pane, without sidebars.
    public var paneSlack: Int?
    /// Keep the elements in document order once picked, instead of distance order.
    public var documentOrder = false
    /// Prefix each element with a short tag: the window title, a heading, a message.
    public var tags = false

    public init() {}
}

public struct WindowElement: Sendable, Hashable {
    public var text: String
    public var frame: CGRect
    public var path: [Int]

    public init(text: String, frame: CGRect, path: [Int]) {
        self.text = text
        self.frame = frame
        self.path = path
    }
}

/// The window text ordered by distance from the field, for gw-eval's golden-set snapshots, which carry each
/// element's tree path.
public func renderWindowText(
    _ elements: [WindowElement], fieldPath: [Int], fieldText: String, titles: [String], caret: CGRect, field: CGRect,
    options: ScreenContextOptions = ScreenContextOptions()
) -> String? {
    guard options.distance.order != .reading else {
        return renderWindowText(
            elements.map { (text: $0.text, frame: $0.frame) }, fieldText: fieldText, titles: titles, caret: caret,
            field: field, options: options
        )
    }
    return DistanceText.render(
        elements, fieldPath: fieldPath, fieldText: fieldText, titles: titles, caret: caret, field: field,
        maxCharacters: options.maxCharacters, options: options.distance
    )
}

enum DistanceText {
    struct Item {
        var element: WindowElement
        var text: String
        var tree: Int
        var order: Int
        var screen: CGFloat
        var key: Double = 0
    }

    static func treeDistance(_ a: [Int], _ b: [Int]) -> Int {
        let common = zip(a, b).prefix { $0 == $1 }.count
        return a.count + b.count - 2 * common
    }

    static func render(
        _ elements: [WindowElement], fieldPath: [Int], fieldText: String, titles: [String], caret: CGRect,
        field: CGRect, maxCharacters: Int, options: DistanceTextOptions
    ) -> String? {
        let fieldKey = ScreenText.normalized(fieldText)
        let titleKeys = titles.map(ScreenText.normalized).filter { !$0.isEmpty }
        let documentOrder = (elements.map(\.path) + [fieldPath]).sorted { $0.lexicographicallyPrecedes($1) }
        let fieldRank = documentOrder.firstIndex(of: fieldPath) ?? 0
        let rank = Dictionary(documentOrder.enumerated().map { ($1, $0) }, uniquingKeysWith: { a, _ in a })

        var items: [Item] = elements.compactMap { element in
            guard !ScreenText.isFieldFrame(element.frame, field), element.path != fieldPath else { return nil }
            let loose = options.keepShort || options.pairLabels
            guard let text = loose ? looselyCleaned(element.text) : ScreenText.cleaned(element.text)
            else { return nil }
            return Item(
                element: element, text: text, tree: treeDistance(element.path, fieldPath),
                order: (rank[element.path] ?? 0) - fieldRank,
                screen: ScreenText.score(element.frame, caret: caret, field: field)
            )
        }

        if options.pairLabels {
            items = paired(items)
            if !options.keepShort {
                items = items.compactMap { item in
                    var item = item
                    if !item.text.contains(": ") || item.text.hasPrefix(":") {
                        guard let text = ScreenText.cleaned(item.text) else { return nil }
                        item.text = text
                    }
                    return item
                }
            }
        }

        func ranks(_ value: (Item) -> Double) -> [Double] {
            let sorted = items.indices.sorted { value(items[$0]) < value(items[$1]) }
            var result = Array(repeating: 0.0, count: items.count)
            for (position, index) in sorted.enumerated() { result[index] = Double(position) }
            return result
        }
        let orderKey: (Item) -> Double = { Double($0.order < 0 ? -$0.order : $0.order * 2) }
        switch options.order {
        case .reading: break
        case .tree: for i in items.indices { items[i].key = Double(items[i].tree) * 1000 + orderKey(items[i]) }
        case .order: for i in items.indices { items[i].key = orderKey(items[i]) }
        case .screen: for i in items.indices { items[i].key = Double(items[i].screen) }
        case .mixed:
            let t = ranks { Double($0.tree) * 1000 + orderKey($0) }, o = ranks(orderKey), s = ranks { Double($0.screen) }
            for i in items.indices { items[i].key = t[i] + o[i] + s[i] }
        }
        items.sort { $0.key < $1.key }

        if let slack = options.treeSlack, let nearest = items.map(\.tree).min() {
            items = items.filter { $0.tree <= nearest + slack }
        }
        if let slack = options.paneSlack {
            let depth = { (item: Item) in zip(item.element.path, fieldPath).prefix { $0 == $1 }.count }
            if let deepest = items.map(depth).max() {
                items = items.filter { depth($0) >= deepest - slack }
            }
        }

        var seen: Set<String> = [fieldKey]
        var picked: [Item] = []
        var remaining = maxCharacters
        for item in items where remaining > 0 {
            if let limit = options.maxElements, picked.count >= limit { break }
            let key = ScreenText.normalized(item.text)
            if titleKeys.contains(where: { key.contains($0) && key.count <= $0.count + 6 }) { continue }
            guard seen.insert(key).inserted else { continue }
            var text = ScreenText.fit(item.text, into: remaining, keepEnd: item.order < 0)
            guard !text.isEmpty else { break }
            if options.tags, let tag = tag(item, among: items, fieldPath: fieldPath) { text = tag + text }
            remaining -= text.count + 1
            picked.append(Item(element: item.element, text: text, tree: item.tree, order: item.order, screen: item.screen, key: item.key))
        }
        guard !picked.isEmpty else { return nil }
        if options.documentOrder {
            picked.sort { $0.order < $1.order }
        } else if options.nearestLast {
            picked.reverse()
        }
        return picked.map(\.text).joined(separator: "\n")
    }

    /// Lines with at least one letter or digit, trailing clocks stripped; a line that is only a clock is dropped.
    static func looselyCleaned(_ text: String) -> String? {
        let lines = text.split(whereSeparator: \.isNewline).compactMap { line -> String? in
            let trimmed = line.trimmingCharacters(in: .whitespaces)
            guard trimmed.unicodeScalars.contains(where: CharacterSet.letters.contains) else { return nil }
            if trimmed.wholeMatch(of: clockOnly) != nil { return nil }
            return trimmed
        }
        return lines.isEmpty ? nil : lines.joined(separator: "\n")
    }

    nonisolated(unsafe) static let clockOnly =
        /(?:오전|오후|AM|PM|am|pm)?\s*(?:[01]?\d|2[0-3])[:.][0-5]\d(?:\s?[AaPp]\.?[Mm]\.?)?/

    static func isShort(_ text: String) -> Bool {
        !text.contains("\n") && text.count <= 16 && text.split(whereSeparator: \.isWhitespace).count <= 3
            && !text.contains(where: { ".?!。".contains($0) })
    }

    /// A short element followed by a sibling with longer text becomes "short: text" on the sibling.
    static func paired(_ items: [Item]) -> [Item] {
        let byDocument = items.sorted { $0.order < $1.order }
        var result: [Item] = []
        var skip: Set<Int> = []
        for (i, item) in byDocument.enumerated() where !skip.contains(i) {
            if i + 1 < byDocument.count, isShort(item.text) {
                let next = byDocument[i + 1]
                let sameParent = item.element.path.dropLast() == next.element.path.dropLast()
                if sameParent, !isShort(next.text) {
                    var joined = next
                    joined.text = item.text + ": " + next.text
                    result.append(joined)
                    skip.insert(i + 1)
                    continue
                }
            }
            result.append(item)
        }
        return result
    }

    /// "Side: " on text outside the field's pane (a sidebar, a file list), "Title: " on the first short text of
    /// the pane when it comes before the field; the rest of the pane is left untagged.
    static func tag(_ item: Item, among items: [Item], fieldPath: [Int]) -> String? {
        let depth = { (item: Item) in zip(item.element.path, fieldPath).prefix { $0 == $1 }.count }
        guard let deepest = items.map(depth).max() else { return nil }
        if depth(item) < deepest { return "Side: " }
        let pane = items.filter { depth($0) == deepest }.sorted { $0.order < $1.order }
        if let first = pane.first, first.element == item.element, item.order < 0, isShort(item.text), pane.count > 1 {
            return "Title: "
        }
        return nil
    }
}
