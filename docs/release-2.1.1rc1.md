# Monit-Docker 2.1.1rc1

Maintenance candidate containing the alternating white/light-blue container
rows, preserved after filtering on desktop and mobile, and blocking checks of
the English/French catalogs. The optional UI now uses Nginx 1.31 Alpine. The
socket-proxy build base is refreshed, dependency update coverage includes the
proxy and Redis webhook example, and stable installation examples consistently
select matching 2.1.0 agent/UI images.

For candidate qualification, explicitly use matching **2.1.1rc1 agent and UI**
images. Stable remains 2.1.0. Preserve configuration, accounts, sessions, state
and audit volumes. This update changes no database format or authentication
contract. No new application capability or shared-library change is required.
Candidate image acceptance and any live deployment are separate outcomes.

## Français

Cette candidate corrective apporte l’alternance blanc/bleu clair des conteneurs,
conservée après filtrage sur ordinateur et mobile, et les contrôles bloquants
des traductions anglais/français. L’interface utilise Nginx 1.31 Alpine. La base
de compilation du proxy Docker est actualisée, le suivi des dépendances couvre
le proxy et l’exemple de réception Redis, et les exemples d’installation stable
utilisent les images agent/interface 2.1.0 ensemble.

Pour la qualification, utiliser explicitement les images **agent et interface
2.1.1rc1** ensemble. La stable reste 2.1.0. Conserver configuration, comptes,
sessions, état et journaux d’audit. Aucun changement de format de base ou de
contrat d’authentification n’est requis. La recette de la candidate et un
éventuel déploiement réel restent des étapes distinctes.
