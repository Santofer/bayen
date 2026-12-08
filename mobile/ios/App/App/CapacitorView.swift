import SwiftUI
import Capacitor

public struct CapacitorView: UIViewControllerRepresentable {
    public func makeUIViewController(context: Context) -> CAPBridgeViewController {
        BayenViewController()
    }

    public func updateUIViewController(_ vc: CAPBridgeViewController, context: Context) {}
}

/// Contrôleur de l'app Bayen :
/// - geste iOS « glisser depuis le bord » pour revenir à la page précédente ;
/// - « tirer pour actualiser » natif (roue menthe) ;
/// - pas de flou système sous l'heure (iOS 26) : la page peint elle-même la barre d'état.
final class BayenViewController: CAPBridgeViewController {
    private let refresh = UIRefreshControl()

    override func capacitorDidLoad() {
        super.capacitorDidLoad()
        guard let webView = webView else { return }
        webView.allowsBackForwardNavigationGestures = true
        if #available(iOS 26.0, *) {
            webView.scrollView.topEdgeEffect.isHidden = true
            webView.scrollView.bottomEdgeEffect.isHidden = true
        }
        refresh.tintColor = UIColor(red: 0.098, green: 0.753, blue: 0.545, alpha: 1) // menthe #19C08B
        refresh.addTarget(self, action: #selector(reload), for: .valueChanged)
        webView.scrollView.refreshControl = refresh
    }

    @objc private func reload() {
        webView?.reload()
        // la roue s'efface dès que le rechargement est lancé : la page garde son propre état de chargement
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.6) { [weak self] in
            self?.refresh.endRefreshing()
        }
    }
}
