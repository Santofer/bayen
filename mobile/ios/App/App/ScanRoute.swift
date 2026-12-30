import Foundation

enum ScanRoute {
    static let widget = URL(string: "bayen://scanner")!

    static func destination(for url: URL) -> URL? {
        guard url.scheme?.lowercased() == "bayen" else { return url }
        return url == widget ? newScan() : nil
    }

    static func newScan() -> URL {
        // Le routeur web ignore la page courante. Une nouvelle requête remonte
        // le scanner même après annulation ou affichage d'un résultat.
        URL(string: "https://bayen.ma/scan?request=\(UUID().uuidString)")!
    }
}
