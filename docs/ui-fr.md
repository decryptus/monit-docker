# Interface web : français et anglais

Depuis la 2.1.0, le tableau de bord, les commandes des conteneurs,
le journal, ses filtres, les confirmations et les libellés d’accessibilité partagent
les catalogues i18next de la connexion et de l’assistance IA.

Le sélecteur de l’en-tête reste accessible dans la démo sans compte. La langue du
navigateur détermine le choix initial, avec repli en anglais. Votre choix explicite
est conservé entre les pages et les rechargements. Les nombres et dates suivent
cette langue ; les dates restent dans votre fuseau horaire local.

Changer de langue conserve les filtres du journal et ne déclenche aucune action.
Les noms de conteneurs, identifiants, détails bruts des événements et exports
conservent leur contenu original. Les graphiques historiques restent dans Grafana,
dont la langue se règle séparément.

Pour installer l’interface, suivre le [démarrage Compose](compose-quickstart-fr.md).
Les [options avancées](ui.md) décrivent les contrôles et accès au journal.

## Panneau de stockage facultatif (développement)

La [surveillance du stockage](storage-fr.md) ajoute un panneau FR/EN : pression
disque/inodes, catégories Docker, ressources hôte et détails bornés des couches
inscriptibles. Sa fraîcheur est indépendante des conteneurs. Les inconnues restent
explicites ; les valeurs périmées ou déconnectées sont masquées. Aucune commande
de modification n’est ajoutée.

## Clés API (développement)

Avec les nouveaux agent et interface correspondants et les comptes SQLite,
la barre du compte propose **Clés API** : création en lecture seule, nom,
expiration, affichage unique et révocation individuelle. Voir [MCP](mcp-fr.md).
Cet écran est absent de 2.1.1 et 2.2.0rc1.
