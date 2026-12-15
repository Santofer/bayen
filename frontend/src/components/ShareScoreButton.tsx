/**
 * « Partager ce score » — image story 1080×1920 dessinée côté client (canvas) au style
 * Marché Pop (crème, encre, pastille de score, logo, bayen.ma), puis partagée :
 * app iOS → fichier écrit en cache (Filesystem) + feuille de partage native (Share) ;
 * web → navigator.share avec fichier ; sinon → téléchargement de l'image.
 */

import { useState } from 'react'
import { useLocale } from '@/lib/i18n'
import { cn } from '@/lib/utils'
import { LOGO_PATHS, LOGO_VIEWBOX, type LogoVariant } from '@/lib/logo-paths'

interface ShareScoreButtonProps {
  productName: string
  brand: string
  score: number
  barcode: string
  /** Aplat de la pastille (échelle de score, ou niveau de risque en beauté) */
  fill: string
  /** Mot de la pastille, déjà traduit (Excellent, مزيان…) */
  word: string
  /** Photo du produit (CDN) ; l'image se dessine sans elle si elle ne charge pas */
  image?: string | null
  className?: string
}

interface NativeWindow {
  Capacitor?: { isPluginAvailable?: (name: string) => boolean }
  bayenNative?: { call: (plugin: string, method: string, opts?: object) => Promise<unknown> | undefined }
}

const W = 1080
const H = 1920
const CREME = '#FFF8EC'
const ENCRE = '#1B1B1B'
const DISPLAY = 'Unbounded, sans-serif'
const TEXT = "'Readex Pro', sans-serif"

/** Photo produit via fetch (CORS) : un <img> déjà en cache sans CORS rendrait le canvas inexportable */
async function loadPhoto(src: string): Promise<ImageBitmap | null> {
  try {
    const res = await fetch(src, { mode: 'cors', cache: 'reload' })
    if (!res.ok) return null
    return await createImageBitmap(await res.blob())
  } catch {
    return null
  }
}

/** Coupe un texte en lignes qui tiennent dans maxW ; « … » si ça dépasse maxLines */
function wrapLines(ctx: CanvasRenderingContext2D, text: string, maxW: number, maxLines: number): string[] {
  const lines: string[] = []
  let line = ''
  for (const word of text.split(/\s+/).filter(Boolean)) {
    const test = line ? `${line} ${word}` : word
    if (line && ctx.measureText(test).width > maxW) { lines.push(line); line = word } else line = test
  }
  if (line) lines.push(line)
  if (lines.length <= maxLines) return lines
  return [...lines.slice(0, maxLines - 1), `${lines[maxLines - 1]}…`]
}

function drawLogo(ctx: CanvasRenderingContext2D, variant: LogoVariant, cx: number, top: number, width: number): void {
  const [x, y, w] = LOGO_VIEWBOX[variant].split(' ').map(Number)
  const k = width / w
  ctx.save()
  ctx.translate(cx - width / 2, top)
  ctx.scale(k, k)
  ctx.translate(-x, -y)
  ctx.fillStyle = ENCRE
  for (const d of LOGO_PATHS[variant]) ctx.fill(new Path2D(d))
  ctx.restore()
}

/** Pastille .score-sticker : aplat, contour encre, ombre nette, liseré pointillé, chiffre + mot, inclinée */
function drawSticker(ctx: CanvasRenderingContext2D, cx: number, cy: number, r: number, fill: string, score: number, word: string, rtl: boolean): void {
  const circle = (x: number, y: number, radius: number): void => { ctx.beginPath(); ctx.arc(x, y, radius, 0, Math.PI * 2) }
  ctx.save()
  ctx.translate(cx, cy)
  circle(r * 0.09, r * 0.09, r); ctx.fillStyle = ENCRE; ctx.fill()
  circle(0, 0, r); ctx.fillStyle = fill; ctx.fill()
  ctx.lineWidth = r * 0.055; ctx.strokeStyle = ENCRE; ctx.stroke()
  circle(0, 0, r * 0.84); ctx.lineWidth = r * 0.03; ctx.strokeStyle = 'rgb(27 27 27 / 0.4)'; ctx.setLineDash([r * 0.1, r * 0.07]); ctx.stroke()
  ctx.rotate((-8 * Math.PI) / 180)
  ctx.fillStyle = ENCRE
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  const digits = String(score)
  ctx.font = `800 ${r * (digits.length > 2 ? 0.56 : 0.74)}px ${DISPLAY}`
  ctx.fillText(digits, 0, -r * 0.1)
  // arabe : pas de capitales, corps plus grand (comme la pastille du site)
  ctx.font = `700 ${r * (rtl ? 0.26 : 0.2)}px ${TEXT}`
  ctx.fillText(rtl ? word : word.toUpperCase(), 0, r * 0.42)
  ctx.restore()
}

interface StoryOptions extends Omit<ShareScoreButtonProps, 'className' | 'barcode'> {
  tagline: string
  rtl: boolean
}

export async function drawStory(o: StoryOptions): Promise<HTMLCanvasElement> {
  const canvas = document.createElement('canvas')
  canvas.width = W
  canvas.height = H
  const ctx = canvas.getContext('2d')
  if (!ctx) throw new Error('canvas indisponible')

  // polices du site (déjà chargées par la page ; on attend les graisses utilisées ici)
  const sample = `${o.productName} ${o.brand} ${o.word} ${o.tagline} bayen.ma 0123456789`
  await Promise.all(
    [`800 100px ${DISPLAY}`, `700 100px ${DISPLAY}`, `700 40px ${TEXT}`, `500 40px ${TEXT}`].map((f) => document.fonts.load(f, sample).catch(() => [])),
  )
  const photo = o.image ? await loadPhoto(o.image) : null

  ctx.fillStyle = CREME
  ctx.fillRect(0, 0, W, H)
  drawLogo(ctx, o.rtl ? 'arabe' : 'wordmark', W / 2, 150, o.rtl ? 250 : 330)

  let textTop: number
  if (photo) {
    // carte photo : contour encre + ombre nette, la photo REMPLIT le cadre (cover)
    const x = 140, y = 340, s = 800, rad = 56
    ctx.fillStyle = ENCRE
    ctx.beginPath(); ctx.roundRect(x + 14, y + 14, s, s, rad); ctx.fill()
    ctx.save()
    ctx.beginPath(); ctx.roundRect(x, y, s, s, rad); ctx.clip()
    ctx.fillStyle = '#FFFFFF'
    ctx.fillRect(x, y, s, s)
    const k = Math.max(s / photo.width, s / photo.height)
    ctx.drawImage(photo, x + (s - photo.width * k) / 2, y + (s - photo.height * k) / 2, photo.width * k, photo.height * k)
    ctx.restore()
    ctx.lineWidth = 6; ctx.strokeStyle = ENCRE
    ctx.beginPath(); ctx.roundRect(x, y, s, s, rad); ctx.stroke()
    drawSticker(ctx, o.rtl ? 230 : 850, 1150, 175, o.fill, o.score, o.word, o.rtl)
    textTop = 1420
  } else {
    drawSticker(ctx, W / 2, 760, 300, o.fill, o.score, o.word, o.rtl)
    textTop = 1250
  }

  ctx.fillStyle = ENCRE
  ctx.textAlign = 'center'
  ctx.textBaseline = 'alphabetic'
  ctx.font = `700 58px ${DISPLAY}`
  const lines = wrapLines(ctx, o.productName, 920, 2)
  lines.forEach((l, i) => ctx.fillText(l, W / 2, textTop + i * 76))
  if (o.brand) {
    ctx.font = `500 40px ${TEXT}`
    ctx.fillStyle = '#6B6257'
    ctx.fillText(o.brand, W / 2, textTop + lines.length * 76 + 4, 920)
  }

  // pied : accroche + pilule bayen.ma (crème sur encre)
  ctx.fillStyle = ENCRE
  ctx.font = `700 40px ${TEXT}`
  ctx.fillText(o.tagline, W / 2, 1690, 920)
  ctx.beginPath(); ctx.roundRect(W / 2 - 190, 1730, 380, 96, 48); ctx.fill()
  ctx.fillStyle = CREME
  ctx.font = `700 44px ${DISPLAY}`
  ctx.textBaseline = 'middle'
  ctx.direction = 'ltr'
  ctx.fillText('bayen.ma', W / 2, 1780)
  return canvas
}

export default function ShareScoreButton({ productName, brand, score, barcode, fill, word, image, className }: ShareScoreButtonProps) {
  const { t, isRtl } = useLocale()
  const [busy, setBusy] = useState(false)

  const handleShare = async () => {
    if (busy) return
    setBusy(true)
    const url = `https://bayen.ma/produit/${barcode}`
    const title = `${productName} — Bayen`
    const text = `${t('share.text')} — ${productName}${brand ? ` (${brand})` : ''} ${score}/100`
    const w = window as unknown as NativeWindow
    const inApp = document.documentElement.hasAttribute('data-app') && !!w.bayenNative
    try {
      const canvas = await drawStory({ productName, brand, score, fill, word, image, tagline: t('shareScore.tagline'), rtl: isRtl })
      const fileName = `bayen-${barcode}.png`

      // App iOS (≥ 1.1) : le plugin Share veut un fichier sur disque
      if (inApp && w.Capacitor?.isPluginAvailable?.('Filesystem')) {
        const data = canvas.toDataURL('image/png').split(',')[1]
        const saved = (await w.bayenNative?.call('Filesystem', 'writeFile', { path: fileName, data, directory: 'CACHE' })) as { uri?: string } | undefined
        if (saved?.uri) {
          await w.bayenNative?.call('Share', 'share', { title, text: `${text}\n${url}`, files: [saved.uri] })
          return
        }
      }

      const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/png'))
      if (!blob) throw new Error('image vide')
      const file = new File([blob], fileName, { type: 'image/png' })
      // ponytail : l'image est dessinée APRÈS le clic ; si un navigateur juge le geste expiré
      // (NotAllowedError), on retombe sur le téléchargement. Pré-dessiner au survol si ça gêne.
      if (navigator.canShare?.({ files: [file] })) {
        try {
          await navigator.share({ files: [file], title, text: `${text}\n${url}` })
          return
        } catch (e) {
          if (e instanceof DOMException && e.name === 'AbortError') return // annulé par l'utilisateur
        }
      }
      // App 1.0 (sans Filesystem) dont le WebView ne partage pas de fichier : au moins le lien
      if (inApp) {
        await w.bayenNative?.call('Share', 'share', { title, text, url })
        return
      }
      const a = document.createElement('a')
      a.href = URL.createObjectURL(blob)
      a.download = fileName
      a.click()
      setTimeout(() => URL.revokeObjectURL(a.href), 10_000)
    } catch {
      // canvas ou partage indisponible : on ouvre au moins la feuille de partage du lien
      if (navigator.share) await navigator.share({ title, text, url }).catch(() => {})
    } finally {
      setBusy(false)
    }
  }

  return (
    <button type="button" className={cn('btn', className)} onClick={handleShare} disabled={busy} aria-busy={busy}>
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 15V3M8 7l4-4 4 4M5 12v7a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-7" /></svg>
      {t('shareScore.button')}
    </button>
  )
}
