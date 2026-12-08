/**
 * Endpoint POST /bayen-api/delete-account
 *
 * Suppression du compte par l'utilisateur lui-même (exigence App Store 5.1.1(v)
 * et RGPD / loi 09-08). Supprime la ligne directus_users : les clés étrangères
 * de la base font le reste (journal repas, contributions, sessions : CASCADE ;
 * scans, prix, fiches créées, retours repas : SET NULL — les données
 * communautaires restent, anonymisées).
 *
 * Quelques colonnes système de Directus (fichiers envoyés, commentaires…) n'ont
 * aucune règle ON DELETE : elles sont d'abord remises à NULL, sinon la
 * suppression échouerait. On les lit dans information_schema pour suivre le
 * schéma sans liste à tenir à jour.
 *
 * Les comptes administrateurs sont refusés (pas de suppression accidentelle
 * de l'équipe depuis l'app).
 */

import type { Router, Request } from 'express'

interface Accountability {
  user?: string | null
  admin?: boolean
}

interface FkRow {
  table_name: string
  column_name: string
}

type Knex = {
  raw(sql: string, bindings?: unknown[]): Promise<{ rows: unknown[] }>
  transaction<T>(fn: (trx: Knex) => Promise<T>): Promise<T>
}

export function registerDeleteAccountEndpoint(
  router: Router,
  context: { database: unknown }
): void {
  router.post('/delete-account', async (req: Request, res) => {
    const acc = (req as unknown as { accountability?: Accountability }).accountability
    const userId = acc?.user
    if (!userId) {
      res.status(401).json({ error: 'Authentification requise.' })
      return
    }
    if (acc?.admin) {
      res.status(403).json({ error: 'Un compte administrateur se supprime depuis Directus.' })
      return
    }

    const knex = context.database as Knex
    try {
      await knex.transaction(async (trx) => {
        // Colonnes qui pointent vers directus_users sans règle de suppression
        const fks = await trx.raw(
          `SELECT kcu.table_name, kcu.column_name
             FROM information_schema.referential_constraints rc
             JOIN information_schema.key_column_usage kcu
               ON kcu.constraint_name = rc.constraint_name AND kcu.constraint_schema = rc.constraint_schema
             JOIN information_schema.constraint_column_usage ccu
               ON ccu.constraint_name = rc.constraint_name AND ccu.constraint_schema = rc.constraint_schema
            WHERE ccu.table_name = 'directus_users'
              AND rc.delete_rule IN ('NO ACTION', 'RESTRICT')`
        )
        for (const fk of fks.rows as FkRow[]) {
          await trx.raw(`UPDATE ?? SET ?? = NULL WHERE ?? = ?`, [fk.table_name, fk.column_name, fk.column_name, userId])
        }
        await trx.raw(`DELETE FROM directus_users WHERE id = ?`, [userId])
      })
      res.json({ ok: true })
    } catch (err) {
      console.error('[bayen-api] delete-account:', err)
      res.status(500).json({ error: 'La suppression a échoué. Écris-nous à contact@n0.ma.' })
    }
  })
}
