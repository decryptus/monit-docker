# Monit-Docker 2.2.0rc1 — candidate preparation

**Prepared, not published or operationally qualified.** This candidate introduces
optional, read-only Docker storage and host filesystem monitoring. It reports
capacity/inodes, Docker categories and writable layers, optional Linux host
CPU/RAM pressure, threshold episodes and adjacent-sample growth through the CLI,
API v1, Prometheus and the French/English dashboard.

Storage is disabled by default. Configuration is additive; existing rules,
accounts, sessions, state and audit formats do not change. Preserve all of them
and retain the previous agent/UI images for rollback. Use matching **2.2.0rc1
agent and UI images** only after their pre-release publication. Stable install
examples intentionally retain the current published stable pins.

To enable the feature, follow [the storage guide](storage.md). Mount only the
explicitly intended filesystems read-only. The supplied filtered socket requires
an explicit `STORAGE_READ=1` for the extra GET /system/df; no cleanup, delete,
prune or lifecycle permission is added. Storage reports whole-daemon aggregates
and bounded container IDs under the existing status authorization, independently
of normal container selectors. Unknowns remain unknown, and category totals may
overlap. The collector does not recommend deleting unused objects.

Before stable publication, qualify exact registry digests through the existing
installation/upgrade and published-image gates, plus representative storage
engines and persistent CI runner failure/recovery/load checks. This candidate
does not validate real-model AI quality or physical mobile notification receipt.
No production deployment is part of this preparation.

## Français

**Candidate préparée, non publiée et non qualifiée en exploitation.** Elle ajoute
la surveillance facultative du stockage Docker et des systèmes de fichiers en
lecture seule : capacité/inodes, catégories Docker, couches inscriptibles,
pression CPU/RAM Linux facultative, alertes dédupliquées et évolution entre deux
mesures, via CLI, API v1, Prometheus et tableau de bord français/anglais.

Le module est désactivé par défaut. Les formats des règles, comptes, sessions,
état et journaux ne changent pas : les conserver avec les images précédentes
pour le retour arrière. Après publication de la préversion, utiliser les images
**agent et interface 2.2.0rc1** ensemble. Les exemples stables gardent leurs versions
publiées. Voir le [guide français](storage-fr.md) pour l'activation.

Seuls les systèmes de fichiers explicitement désignés sont montés en lecture
seule. Le proxy exige `STORAGE_READ=1` pour le GET /system/df supplémentaire, sans
nouveau droit de suppression, nettoyage ou cycle de vie. Le statut expose les
agrégats du démon et les identifiants bornés des conteneurs, indépendamment des
sélecteurs habituels. Les inconnues restent explicites ; les catégories peuvent
se recouper. Aucun objet inutilisé n'est déclaré supprimable.

Avant une stable, qualifier les digests publiés exacts, les installations et
retours arrière, les pilotes de stockage représentatifs et les pannes/reprises
sur des hôtes CI persistants. Les essais de vrais modèles IA et la réception
physique mobile restent distincts. Aucun déploiement de production n'est inclus.
