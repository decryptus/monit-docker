# Interface web : français et anglais

Dans la version de développement, le tableau de bord, les commandes des conteneurs,
le journal, ses filtres, les confirmations et les libellés d’accessibilité partagent
les catalogues i18next de la connexion et de l’assistance IA. La version publiée
2.0.3 traduit uniquement la connexion et l’assistance IA.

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
