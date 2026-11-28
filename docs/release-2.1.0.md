# Monit-Docker 2.1.0

The complete web dashboard and journal are available in French and English.
Overview, container details, filters, controls, confirmations, error states and
accessibility labels share the self-hosted i18next engine and locale catalogs
already used by authentication and incident assistance.

Choose a language in the public header before signing in. The initial choice
follows the browser language, with English fallback; an explicit choice persists
across pages and reloads. Dates, numbers and plurals follow the selected language.
Switching languages preserves journal filters and submits no Docker actions.
Container names, technical identifiers, API codes, raw logs and exports keep
their original values. Mobile journal details remain below long translated titles.

Use matching **2.1.0 agent and UI images**. Preserve configuration, account and
session databases, state and audit volumes. No database migration, account change
or new dependency is required. Recreate both services to refresh the proxy's DNS
resolution; retain previous images and configuration for rollback. Existing
authentication modes and API v1 contracts remain unchanged.

The real-model AI quality and physical Android push checks remain separate.
Grafana keeps its own language setting. See the [web guide](ui.md) and
[Compose quickstart](compose-quickstart.md).

## Français

Le tableau de bord et le journal web sont entièrement disponibles en français et
en anglais : vue d’ensemble, détails des conteneurs, filtres, commandes,
confirmations, erreurs et libellés d’accessibilité. Ils utilisent i18next et les
catalogues séparés déjà présents pour la connexion et l’assistance IA.

Le sélecteur public fonctionne avant connexion. Il suit d’abord la langue du
navigateur, avec repli en anglais, puis mémorise votre choix entre les pages et
les rechargements. Les dates, nombres et pluriels suivent cette langue. Changer
de langue conserve les filtres et ne déclenche aucune action Docker. Les noms,
identifiants, codes API, journaux bruts et exports conservent leur contenu original.
Sur mobile, les détails du journal restent sous les longs titres traduits.

Utiliser les images **agent et interface 2.1.0** ensemble. Conserver la
configuration, les comptes, les sessions et les volumes d’état et d’audit.
Aucune migration de base, modification de compte ou nouvelle dépendance n’est
nécessaire. Recréer les deux services pour renouveler la résolution DNS du proxy
et conserver les anciennes images et la configuration pour le retour arrière.
Les modes d’authentification et les contrats de l’API v1 sont inchangés.

Les essais avec de vrais modèles IA et la réception des notifications Android
restent distincts. Grafana conserve son propre réglage de langue. Voir le
[guide web](ui-fr.md) et le [démarrage Compose](compose-quickstart-fr.md).
