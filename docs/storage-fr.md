# Surveillance du stockage Docker en lecture seule

Fonctionnalité en développement pour la prochaine version mineure, absente de 2.1.0.

Le collecteur observe Docker et les systèmes de fichiers explicitement désignés.
Il ne supprime rien, ne nettoie rien et n'exécute aucune commande dans les
conteneurs. Un objet inutilisé peut rester nécessaire aux prochains jobs,
aux données conservées ou à un retour arrière.

## Configuration et utilisation

```yaml
storage:
  enabled: true
  docker: true
  host_resources: true
  filesystems:
    data: /var/lib/docker
    staging: /srv/staging
  interval: 300
  timeout: 10
  stale_after: 900
  max_response_bytes: 2097152
  max_records: 1000
  warning_percent: 85
  critical_percent: 95
```

```sh
monit-docker -c config.yml check-config
monit-docker -c config.yml storage --output json
monit-docker -c config.yml storage --output text
monit-docker -c config.yml serve
```

La commande `storage` effectue une mesure ponctuelle explicite. Code de sortie 0 :
toutes les sources demandées sont disponibles ; 115 : résultat incomplet à lire
dans les états JSON ; 110 : configuration invalide. JSON est le format par défaut,
en octets, secondes et pourcentages. La CLI, `serve` et les scénarios `serve`
utilisent le même service. Les commandes historiques et leurs règles restent
compatibles. Le module est désactivé par défaut, y compris dans Compose.

Les chemins autorisés viennent uniquement de la configuration administrateur.
Ils désignent l'espace de montage de l'agent : dans Docker, monter explicitement
les seuls systèmes de fichiers nécessaires en lecture seule, puis utiliser leur
chemin interne. Un client Docker distant ne transforme pas ces chemins locaux
en chemins de l'hôte distant. `statvfs` mesure la capacité du système de fichiers,
sans parcours récursif ni inventaire de fichiers. Deux chemins sur le même
système rapportent la même capacité et ne sont pas additionnés. Éviter les
montages réseau lents. Aucun montage ni droit n'est modifié automatiquement.

`host_resources` lit la vue Linux `/proc` accessible à l'agent. La mémoire utilise
MemAvailable ; le CPU utilise deux mesures successives, sans doubler les temps
invités. La première mesure CPU reste inconnue. Ce sont les ressources de l'hôte,
pas les limites cgroup des conteneurs. Une vue `/proc` incompatible est explicite.
Les seuils s'appliquent aux pourcentages de l'hôte et des systèmes de fichiers.

## Comptabilisation Docker

Le seul nouvel appel est `GET /system/df`, via le client SDK existant. Les champs
réellement fournis déterminent les possibilités, indépendamment de la disposition
du pilote : overlay2 et le magasin containerd peuvent différer. Une valeur
absente, négative ou non prise en charge reste `null`. Une liste connue vide vaut
zéro. Il n'existe pas de total physique additionnant toutes les catégories.

| Catégorie | Mesure et limite |
| --- | --- |
| Images | `LayersSize` contient le total dédupliqué par Docker. Les octets uniques actifs/inutilisés excluent `SharedSize`. L'API ne permet pas de répartir précisément toutes les couches partagées : les totaux actifs/inutilisés et récupérables restent inconnus. Un conteneur arrêté référence encore son image. |
| Conteneurs | Somme des seules couches inscriptibles `SizeRw`, jamais `SizeRootFs`. En cours, en pause ou en redémarrage : actifs. Créés, arrêtés ou morts : inactifs. La date de création n'est pas la date d'arrêt. Le web affiche au plus 50 détails, l'API respecte la limite globale. |
| Volumes | `UsageData.Size` et `RefCount` du pilote local. Pilotes externes ou tailles absentes : inconnus. Les octets locaux non référencés ne sont que potentiellement récupérables. |
| Cache | Tailles des enregistrements Docker, parfois partagées avec les images. Seuls les enregistrements explicitement inutilisés et non partagés sont estimés potentiellement récupérables. Aucun gain d'espace n'est garanti. |

Les identifiants identiques sont dédupliqués ; les doublons contradictoires sont
rejetés. Docker peut évoluer pendant la mesure : ce n'est pas un inventaire
transactionnel ni une autorisation de nettoyage. Les résultats partiels restent
visibles et signalés.

Le proxy filtré fourni refuse cet appel par défaut. Après construction d'un proxy
comprenant la fonctionnalité, activer explicitement `MONIT_PROXY_STORAGE_READ=1`
dans le Compose principal, ou `STORAGE_READ=1` sur le proxy. Seul le GET versionné
sans paramètres est ajouté. Les droits de suppression, prune, archive, exec et
cycle de vie ne changent pas. Aucun accès à `/info` n'est nécessaire.

## Limites, fraîcheur et alertes

| Paramètre | Défaut | Bornes |
| --- | --- | --- |
| `interval` | 300 s | 60–86400 s après la fin de chaque collecte |
| `timeout` | 10 s | 1–30 s pour le processus entier, démarrage et toutes sources compris |
| `stale_after` | 900 s | Supérieur à interval + timeout, maximum 259200 s |
| `max_response_bytes` | 2 Mio | 4096 octets–8 Mio pour la réponse Docker |
| `max_records` | 1000 | 1–5000 objets avant déduplication, toutes catégories confondues |
| `filesystems` | vide | 16 noms et chemins absolus bornés au maximum |
| `warning_percent` / `critical_percent` | 85 / 95 | 1–100, avertissement strictement inférieur au critique |

Le collecteur est indépendant de la surveillance et des requêtes HTTP. Un seul
processus est autorisé à la fois, arrêté au dépassement du délai ; l'attente de
sa terminaison est bornée. Une opération noyau non interruptible garde sa place
au lieu de provoquer une accumulation de processus. Docker peut continuer un
calcul coûteux après déconnexion : l'agent ne peut pas imposer un budget de scan
côté démon. Choisir une fréquence prudente. Aucune nouvelle base, aucun inventaire
persistant ni aucune série Prometheus par objet n'est ajouté.

`/v1/status.storage` expose `state`, `age_seconds`, `stale_after`, `collected_at`,
`filesystems`, `host`, `docker`, `alerts` et `trends`. C'est un ajout compatible
à l'API v1, soumis aux mêmes autorisations que le statut. Son activation rend
visibles les agrégats du démon et les identifiants bornés des conteneurs aux
lecteurs du statut, indépendamment des sélecteurs habituels. Les chemins,
étiquettes d'images, noms de volumes et labels ne sont pas exposés.
Le panneau web suit le choix de langue français/anglais mémorisé.

Les états distinguent attente, disponibilité partielle, refus d'accès, pilote ou
fonction non pris en charge, indisponibilité, délai dépassé, réponse trop grande,
réponse invalide et mesure périmée. Une mesure périmée reste identifiée comme telle
dans l'API ; le web masque ses valeurs/alertes et Prometheus omet ses mesures.
La disponibilité des conteneurs est indépendante de celle du stockage.

Les alertes sont dédupliquées par source/ressource/gravité ; un échec ne constitue
pas un rétablissement. Les compteurs repartent à zéro au redémarrage. Le service
mobile facultatif inclut la pression fraîche dans ses notifications génériques :
cela ne valide pas leur réception physique. Les
[règles Prometheus fournies](../examples/monitoring/storage-alerts.yml) réutilisent
Alertmanager, les canaux et le journal existants.

Les métriques `monit_docker_storage_` couvrent états, dates, capacités/inodes,
CPU/RAM hôte, octets/comptages Docker par catégorie et dépassements de seuils.
Les valeurs inconnues sont absentes ; aucun identifiant d'objet n'est un label.
`trends` conserve seulement les différences entre deux mesures fraîches. Pour
l'historique, réutiliser Prometheus/Grafana et leur rétention existante :

```promql
delta(monit_docker_storage_docker_total_bytes{category="build_cache"}[6h])
```

## Hôtes CI/CD persistants

Installer un agent sur l'hôte durable du runner, jamais dans chaque job éphémère.
GitLab Runner et GitHub Actions sont des exemples sans jeton cloud ni API de
plateforme obligatoire. Ajouter les ressources existantes `cpu_percent`,
`mem_percent`, `starts_recent`, `oom_events`. Conserver configuration et état sur
un support durable et utiliser le gestionnaire de services habituel de l'hôte.
Un redémarrage du runner ne doit pas supprimer l'agent.

Comparer croissance des images/caches, couches inscriptibles et pression hôte.
Un conteneur arrêté ne prouve pas qu'un job est abandonné : son identité et sa
légitimité relèvent des métadonnées du runner. Le module ne décide ni de sa
réussite ni de son arrêt. Les répertoires de déploiement et sauvegardes restent
inspectés séparément par les procédures de maintenance ; ici, seule la capacité
du système de fichiers contenant le chemin est observée.

Avant provisionnement, qualifier sur un hôte jetable durable : jobs concurrents
partageant une image, jobs terminés/échoués, redémarrage runner puis agent, panne
et refus du démon suivis d'un rétablissement, saturation disque/inodes simulée.
Vérifier CLI/API, alertes, limites et absence de mutation. Ne jamais remplir un
disque de production. Les modifications réelles de provisionnement passent par
SI/Deploy et leurs autorisations.

## Exemple d'interface

Mesures simulées de la recette navigateur, et non données d'un hôte réel.

![Panneau de stockage en français sur téléphone](images/storage-fr-mobile.png)
