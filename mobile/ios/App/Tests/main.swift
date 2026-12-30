import Foundation

let product = URL(string: "https://bayen.ma/produit/123")!
precondition(ScanRoute.destination(for: product) == product)
let manual = URL(string: "https://bayen.ma/scan")!
precondition(ScanRoute.destination(for: manual) == manual)
precondition(ScanRoute.destination(for: URL(string: "bayen://bayen.ma/autre")!) == nil)
let widget = ScanRoute.destination(for: ScanRoute.widget)!
let siri = ScanRoute.newScan()
for link in [widget, siri] {
    precondition(link.scheme == "https" && link.host == "bayen.ma" && link.path == "/scan")
    precondition(link.query != nil)
}
precondition(widget != ScanRoute.destination(for: ScanRoute.widget))
precondition(siri != ScanRoute.newScan())
print("OK – widget, Siri, relance et liens existants")
