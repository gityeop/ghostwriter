import Foundation
import os

extension Logger {
    /// Use the running app's identifier so the fork can be diagnosed independently.
    public static let expansion = Logger(subsystem: Bundle.main.bundleIdentifier ?? AppPaths.bundleID, category: "Expansion")

    public static func gw(_ category: String) -> Logger {
        Logger(subsystem: AppPaths.bundleID, category: category)
    }
}
