import AppIntents
import Capacitor

struct ScanIntent: AppIntent {
    static var title: LocalizedStringResource = "Scanner un produit"
    static var openAppWhenRun: Bool = true

    @MainActor
    func perform() async throws -> some IntentResult {
        SceneDelegateProxy.shared.handle(openURL: ScanRoute.newScan())
        return .result()
    }
}

struct BayenShortcuts: AppShortcutsProvider {
    static var appShortcuts: [AppShortcut] {
        AppShortcut(
            intent: ScanIntent(),
            phrases: [
                "Scanner avec \(.applicationName)",
                "Scanner un produit avec \(.applicationName)"
            ],
            shortTitle: "Scanner",
            systemImageName: "barcode.viewfinder"
        )
    }
}
