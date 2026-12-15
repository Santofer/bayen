/**
 * Demande d'avis App Store (SKStoreReviewController, plugin Capacitor InAppReview).
 * Déclenchée au 3e lancement de l'app (compté par Layout.astro) ou après le 2e scan réussi,
 * au plus une fois par version de l'app, et seulement
 * dans l'app iOS quand le plugin existe : la 1.0 publiée ne l'a pas, le site ne doit rien tenter.
 * Apple décide seul d'afficher ou non la fenêtre (3 fois par an au maximum).
 */

const SCANS_KEY = 'bayen_review_scans'
const ASKED_KEY = 'bayen_review_asked'
const OPENS_KEY = 'bayen_app_opens'
const SCANS_MIN = 2
const OPENS_MIN = 3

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
export function shouldAskReview(scans: number, opens: number, version: string | null, askedVersion: string | null): boolean {
  return (scans >= SCANS_MIN || opens >= OPENS_MIN) && version != null && version !== askedVersion
}

/** Demande l'avis si la règle le permet (délai : laisser la page s'afficher). Ne lève jamais d'erreur. */
async function maybeAskReview(delayMs: number): Promise<void> {
  try {
    if (typeof window === 'undefined' || !document.documentElement.hasAttribute('data-app')) return
    const w = window as unknown as NativeWindow
    const scans = Number(localStorage.getItem(SCANS_KEY) ?? 0)
    const opens = Number(localStorage.getItem(OPENS_KEY) ?? 0)
    if ((scans < SCANS_MIN && opens < OPENS_MIN) || !w.bayenNative || !w.Capacitor?.isPluginAvailable?.('InAppReview')) return
    const info = (await w.bayenNative.call('App', 'getInfo')) as { version?: string } | undefined
    const version = info?.version ?? null
    if (!shouldAskReview(scans, opens, version, localStorage.getItem(ASKED_KEY))) return
    localStorage.setItem(ASKED_KEY, version as string)
    setTimeout(() => { void w.bayenNative?.call('InAppReview', 'requestReview') }, delayMs)
  } catch {
    // stockage local indisponible ou pont natif absent : on ne demande rien
  }
}

/** À appeler après chaque scan réussi (produit trouvé). */
export function countScanForReview(): Promise<void> {
  try { localStorage.setItem(SCANS_KEY, String(Number(localStorage.getItem(SCANS_KEY) ?? 0) + 1)) } catch { /* stockage indisponible */ }
  return maybeAskReview(1500)
}

/** À appeler à l'ouverture de l'accueil de l'app (/app). */
export function askReviewOnLaunch(): Promise<void> {
  return maybeAskReview(4000)
}
