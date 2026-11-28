# Monit-Docker 2.1.0rc1

Release candidate for the bilingual web interface. The stable release remains
2.0.3 until candidate qualification and final publication are complete.

The overview, container details, journal, filters, actions, error states and
accessibility labels now share the existing self-hosted i18next engine and
separate English/French catalogs with authentication and incident assistance.
The public language selector follows the browser language initially and preserves
an explicit choice across navigation and reloads. Dates, numbers and plural forms
follow that choice; container names, identifiers, raw logs and API codes remain
unchanged. Mobile journal details no longer overlap long French titles.

For candidate testing, use matching `2.1.0rc1` agent and UI images. Preserve
configuration, account/session databases, audit and state volumes. No database
migration, new dependency or account change is required. Existing 2.0.3 images
remain available for rollback. This candidate does not establish real-model AI
quality, Android push receipt or a live demo upgrade.

## Français

Version candidate de l’interface web bilingue. La version stable reste 2.0.3
jusqu’à la validation de cette candidate et la publication finale.

La vue d’ensemble, les détails des conteneurs, le journal, les filtres, les
actions, les erreurs et les libellés d’accessibilité utilisent désormais les
catalogues FR/EN et le moteur i18next déjà présents pour la connexion et l’IA.
Le sélecteur public suit d’abord la langue du navigateur puis mémorise votre
choix. Les dates, nombres et pluriels suivent cette langue. Les noms des
conteneurs, les identifiants, les journaux bruts et les codes API sont conservés.
Sur mobile, les détails du journal ne chevauchent plus les longs titres français.

Pour les essais, utiliser les images agent et interface `2.1.0rc1` ensemble.
Conserver la configuration, les comptes, les sessions et les volumes de données.
Aucune migration de base ni nouvelle dépendance n’est nécessaire. Les images
2.0.3 restent disponibles pour un retour arrière. La validation des modèles IA,
la réception réelle des notifications Android et la mise à jour de la démo
restent des opérations distinctes.
