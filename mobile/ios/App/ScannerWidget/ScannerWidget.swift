import SwiftUI
import WidgetKit

private struct ScanEntry: TimelineEntry {
    let date = Date()
}

private struct Provider: TimelineProvider {
    func placeholder(in context: Context) -> ScanEntry { ScanEntry() }

    func getSnapshot(in context: Context, completion: @escaping (ScanEntry) -> Void) {
        completion(ScanEntry())
    }

    func getTimeline(in context: Context, completion: @escaping (Timeline<ScanEntry>) -> Void) {
        completion(Timeline(entries: [ScanEntry()], policy: .never))
    }
}

private struct ScanTile: View {
    private let mint = Color(red: 0.098, green: 0.753, blue: 0.545)

    private var label: some View {
        VStack(spacing: 6) {
            Image(systemName: "barcode.viewfinder")
                .font(.system(size: 46, weight: .medium))
                .accessibilityHidden(true)
            Text("Scanner").font(.headline)
        }
        .foregroundStyle(.black)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .accessibilityLabel("Scanner un produit avec Bayen")
    }

    var body: some View {
        if #available(iOS 17.0, *) {
            label.containerBackground(for: .widget) { mint }
        } else {
            label.background(mint)
        }
    }
}

@main
struct ScannerWidget: Widget {
    var body: some WidgetConfiguration {
        StaticConfiguration(kind: "ma.bayen.app.ScannerWidget", provider: Provider()) { _ in
            ScanTile().widgetURL(ScanRoute.widget)
        }
        .configurationDisplayName("Scanner")
        .description("Ouvrir le lecteur de codes-barres de Bayen.")
        .supportedFamilies([.systemSmall])
    }
}
