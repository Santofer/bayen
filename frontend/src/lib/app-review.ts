/**
 * Demande d'avis App Store (SKStoreReviewController, plugin Capacitor InAppReview).
 * Déclenchée après le 3e scan réussi, au plus une fois par version de l'app, et seulement
 * dans l'app iOS quand le plugin existe : la 1.0 publiée ne l'a pas, le site ne doit rien tenter.
 * Apple décide seul d'afficher ou non la fenêtre (3 fois par an au maximum).
 */

const SCANS_KEY = 'bayen_review_scans'
const ASKED_KEY = 'bayen_review_asked'
const THRESHOLD = 3

interface NativeBridge {
  isPluginAvailable?: (name: string) => boolean
}
interface NativeWindow {
  Capacitor?: NativeBridge
  bayenNative?: { call: (plugin: string, method: string, opts?: object) => Promise<unknown> | undefined }
}

/**
 * Règle pure (testable) : faut-il demander l'avis ?
 * `version` null = version inconnue → on ne demande pas.
 */
export function shouldAskReview(scans: number, version: string | null, askedVersion: string | null): boolean {
  return scans >= THRESHOLD && version != null && version !== askedVersion
}

/** À appeler après chaque scan réussi (produit trouvé). Ne lève jamais d'erreur. */
export async function countScanForReview(): Promise<void> {
  try {
    if (typeof window === 'undefined' || !document.documentElement.hasAttribute('data-app')) return
    const w = window as unknown as NativeWindow
    const scans = Number(localStorage.getItem(SCANS_KEY) ?? 0) + 1
    localStorage.setItem(SCANS_KEY, String(scans))
    if (scans < THRESHOLD || !w.bayenNative || !w.Capacitor?.isPluginAvailable?.('InAppReview')) return
    const info = (await w.bayenNative.call('App', 'getInfo')) as { version?: string } | undefined
    const version = info?.version ?? null
    if (!shouldAskReview(scans, version, localStorage.getItem(ASKED_KEY))) return
    localStorage.setItem(ASKED_KEY, version as string)
    // laisse le résultat du scan s'afficher avant la fenêtre d'Apple
    setTimeout(() => { void w.bayenNative?.call('InAppReview', 'requestReview') }, 1500)
  } catch {
    // stockage local indisponible ou pont natif absent : on ne demande rien
  }
}
