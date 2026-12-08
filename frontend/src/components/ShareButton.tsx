/**
 * Bouton de partage — Web Share API + fallback WhatsApp/Copier/Facebook
 * Optimisé pour le Maroc (WhatsApp = canal #1)
 */

import { useState, useEffect, useRef } from 'react'
import { Button } from '@/components/ui/button'
import { Share2, MessageCircle, Link, Globe, Check, X } from 'lucide-react'
import { useLocale } from '@/lib/i18n'
import { cn } from '@/lib/utils'

interface ShareButtonProps {
  productName: string
  brand: string
  score: number | null
  barcode: string
  className?: string
  /** 'icon' = bouton rond de la barre du haut (maquette FichePop) */
  variant?: 'button' | 'icon'
}

export default function ShareButton({ productName, brand, score, barcode, className, variant = 'button' }: ShareButtonProps) {
  const { t } = useLocale()
  const [open, setOpen] = useState(false)
  const [copied, setCopied] = useState(false)
  const dropdownRef = useRef<HTMLDivElement>(null)

  const shareUrl = `https://bayen.ma/produit/${barcode}`
  const scoreText = score != null ? ` ${score}/100` : ''
  const shareText = `${t('share.text')} — ${productName} (${brand})${scoreText}`

  // Fermer le dropdown au clic extérieur
  useEffect(() => {
    if (!open) return
    const handleClick = (e: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setOpen(false)
      }
    }
    document.addEventListener('mousedown', handleClick)
    return () => document.removeEventListener('mousedown', handleClick)
  }, [open])

  const handleShare = async () => {
    // Menu ouvert : le même bouton (devenu une croix) le referme
    if (open) { setOpen(false); return }
    // App iOS : feuille de partage native (plugin Share) ; annuler ne rouvre rien
    const cap = (window as unknown as { Capacitor?: { isNativePlatform?: () => boolean; nativePromise?: (p: string, m: string, o?: object) => Promise<unknown> } }).Capacitor
    if (cap?.isNativePlatform?.() && cap.nativePromise) {
      await cap.nativePromise('Share', 'share', { title: `${productName} — Bayen`, text: shareText, url: shareUrl }).catch(() => {})
      return
    }
    // Mobile : utiliser le Web Share API natif
    if (typeof navigator !== 'undefined' && navigator.share) {
      try {
        await navigator.share({
          title: `${productName} — Bayen`,
          text: shareText,
          url: shareUrl,
        })
        return
      } catch {
        // Annulé par l'utilisateur ou erreur — fallback au dropdown
      }
    }
    // Desktop / fallback : ouvrir le dropdown
    setOpen(true)
  }

  const handleWhatsApp = () => {
    const url = `https://wa.me/?text=${encodeURIComponent(shareText + '\n' + shareUrl)}`
    window.open(url, '_blank', 'noopener')
    setOpen(false)
  }

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(shareUrl)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch {
      // Fallback pour les navigateurs plus anciens
      const input = document.createElement('input')
      input.value = shareUrl
      document.body.appendChild(input)
      input.select()
      document.execCommand('copy')
      document.body.removeChild(input)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    }
  }

  const handleFacebook = () => {
    const url = `https://www.facebook.com/sharer/sharer.php?u=${encodeURIComponent(shareUrl)}`
    window.open(url, '_blank', 'noopener,width=600,height=400')
    setOpen(false)
  }

  return (
    <div className={cn('relative', className)} ref={dropdownRef}>
      {variant === 'icon' ? (
        <button type="button" className={cn('icon-btn', open && 'bg-citron text-encre')} onClick={handleShare} aria-label={open ? t('common.close') : t('share.title')} aria-expanded={open}>
          {open ? (
            <X strokeWidth={2.5} />
          ) : (
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><circle cx="18" cy="5" r="2.5" /><circle cx="6" cy="12" r="2.5" /><circle cx="18" cy="19" r="2.5" /><path d="M8.2 10.8l7.6-4.4M8.2 13.2l7.6 4.4" /></svg>
          )}
        </button>
      ) : (
        // Bouton Marché Pop par défaut : aplat menthe, texte et contour encre
        <Button onClick={handleShare} className="gap-2" size="sm">
          {open ? <X size={16} /> : <Share2 size={16} />}
          {open ? t('common.close') : t('share.title')}
        </Button>
      )}

      {/* Dropdown fallback */}
      {open && (
        <div className="absolute end-0 top-full z-50 mt-2 min-w-[190px] rounded-2xl border bg-card p-1.5">

          {/* WhatsApp */}
          <button
            onClick={handleWhatsApp}
            className="w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-semibold hover:bg-muted transition-colors"
          >
            <MessageCircle size={18} className="text-[#25D366]" />
            <span>{t('share.whatsapp')}</span>
          </button>

          {/* Copier le lien */}
          <button
            onClick={handleCopy}
            className="w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-semibold hover:bg-muted transition-colors"
          >
            {copied ? (
              <>
                <Check size={18} className="text-brand-ink" />
                <span className="text-brand-ink font-medium">{t('share.copied')}</span>
              </>
            ) : (
              <>
                <Link size={18} className="text-muted-foreground" />
                <span>{t('share.copyLink')}</span>
              </>
            )}
          </button>

          {/* Facebook */}
          <button
            onClick={handleFacebook}
            className="w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-semibold hover:bg-muted transition-colors"
          >
            <Globe size={18} className="text-[#1877F2]" />
            <span>{t('share.facebook')}</span>
          </button>
        </div>
      )}
    </div>
  )
}
