# MCP en lecture seule et clés API

**Fonction en développement, absente des versions 2.1.1 et 2.2.0rc1.** Utilisez
une version annonçant explicitement MCP avant d’activer ces options.
Voir le [guide anglais](mcp.md) et la [configuration des comptes](authentication-fr.md).

Un assistant compatible peut consulter les données de supervision mises en
cache. Monit-Docker n’appelle aucun fournisseur de modèle : aucune clé OpenAI
ou Anthropic n’est nécessaire côté serveur MCP. Le client utilise une clé API
Monit-Docker dédiée ou le parcours OAuth optionnel décrit ci-dessous ; ses éventuels
abonnements et clés de modèle restent séparés.

## Activer le point d’accès

MCP est **désactivé par défaut** et nécessite l’authentification SQLite existante.
Les anciens mots de passe et secrets statiques du proxy ne l’activent pas.

```sh
monit-docker serve --auth-db /var/lib/monit-docker/auth/auth.db \
  --auth-origin https://monitor.example --mcp
```

Équivalent YAML, avec `monit-docker -c config.yml serve` :

```yaml
serve:
  auth_db: /var/lib/monit-docker/auth/auth.db
  auth_origin: https://monitor.example
  mcp: true
```

Utilisez la configuration TLS `ui/nginx/sqlite.conf` mise à jour et gardez le
port de l’agent privé. L’URL publique est `https://monitor.example/mcp`.
Le proxy transmet Authorization, Host, Origin et les en-têtes MCP. Origin,
s’il est présent, doit correspondre exactement à `auth_origin` ; Host doit en
reprendre le nom et le port. Un client machine peut omettre Origin. Pas de CORS.
`--no-mcp` désactive MCP même si le YAML l’active ; sans activation, l’URL renvoie 404.

Pour le journal, configurez aussi un fichier d’audit et `serve.auth_audit: true`
(ou `--auth-audit`, avec l’option globale `--audit-file`).

## Gérer les clés

Dans l’interface web correspondante, connectez-vous puis ouvrez **Clés API**
dans la barre du compte. Choisissez un nom, des permissions et une durée de
1, 7 ou 30 jours. Copiez immédiatement la clé dans le coffre de secrets du
client : elle n’est affichée qu’une fois et n’est jamais enregistrée dans le
stockage du navigateur. Fermer la fenêtre ou perdre la session efface son affichage.
La liste indique les clés actives, leurs droits et leur expiration. **Révoquer**
bloque immédiatement les prochaines requêtes. Se déconnecter ne révoque pas les clés.

Une session authentifiée ne gère que ses propres clés, même pour un administrateur.
Une clé API ne peut pas créer d’autres clés. Les mutations web exigent le jeton
CSRF ; les sessions natives réutilisent Session + CSRF. Limites : 50 clés actives
par compte, 30 jours maximum, nom de 80 caractères imprimables maximum.

L’administration locale reste possible :

```sh
monit-docker auth token --database /var/lib/monit-docker/auth/auth.db \
  --username reader@example.com --scope status:read --label 'Assistant' \
  --ttl 86400 --output-file /private/assistant.key
monit-docker auth tokens --database /var/lib/monit-docker/auth/auth.db \
  --username reader@example.com
monit-docker auth token-revoke --database /var/lib/monit-docker/auth/auth.db \
  --username reader@example.com --key-id IDENTIFIANT_PUBLIC_DE_LA_LISTE
```

Le fichier doit être nouveau ; il est créé en mode 0600. Un échec d’écriture
révoque la clé créée. La sortie CLI contient les métadonnées, jamais le secret.
Les anciens jetons sans nom restent visibles et révocables. La CLI conserve les
autres permissions historiques pour les intégrations hors MCP ; l’interface web
ne crée que les clés de lecture ci-dessous.

## Permissions et outils

| Permission | Outils MCP | Conditions |
| --- | --- | --- |
| `status:read` | `get_status`, `list_containers`, `get_container` | Compte viewer, operator ou admin |
| `audit:read` | `list_audit_events` | Compte operator/admin et lecture du journal activée |

Une clé ne peut pas dépasser les droits du compte. Les permissions concernent
l’instance entière, sans restriction par conteneur. Privilégiez un compte viewer
dédié et une clé par client. Le journal peut contenir des détails opérationnels.
Changer le rôle ou le mot de passe, ou désactiver le compte, révoque ses clés.
Chaque requête vérifie expiration et révocation, sans redémarrage de l’agent.

La liste des outils dépend des droits ; chaque appel les vérifie à nouveau.
Même avec `actions:write`, MCP ne permet ni redémarrage, ni arrêt, ni exécution
de commande, ni modification de configuration ou de compte. Aucun outil d’écriture.

- `get_status` : fraîcheur, disponibilité et nombre de conteneurs.
- `list_containers` : `offset`, `limit` de 1 à 100 et `search`, sous-chaîne
  littérale du nom/ID, insensible à la casse, de 128 caractères maximum.
  `next_offset` vaut null à la dernière page. Chaque page relit le cache courant.
- `get_container` : `id` exact de 64 caractères hexadécimaux minuscules et mesures
  autorisées. Aucun environnement, log ou configuration Docker n’est exposé.
- `list_audit_events` : `filters` et `cursor`, via le lecteur d’audit borné existant.
  Filtres : `since`, `until`, `container`, `source`, `category`, `result`,
  `correlation_id`. Les curseurs expirent et sont liés au compte et aux filtres ;
  conservez les mêmes filtres pour continuer. Aucun outil d’export.

Après un cycle échoué ou trop ancien, `ready` vaut false, la liste est vide et
la lecture détaillée renvoie `snapshot_unavailable`. Les noms et textes du
journal sont des données non fiables, jamais des instructions pour l’assistant.

## Compatibilité et limites

Le serveur implémente **MCP 2025-11-25 Streamable HTTP**, avec réponses JSON
sans état de session. L’interopérabilité est testée avec le SDK Python MCP
 officiel 1.26.0. Avec une clé API, le client doit accepter un en-tête personnalisé
`Authorization: Bearer <clé>`. Ne mettez jamais la clé dans l’URL ou dans Git.

OAuth et sa découverte sont disponibles en option avec le module HTTPdis de développement décrit ci-dessous.
Il n’y a ni transport stdio, ni sessions persistantes, notifications SSE, prompts ou ressources.
La compatibilité avec tous les assistants n’est pas acquise : ce profil OAuth exige
un client public préenregistré, PKCE S256 et les indicateurs de ressource.

Les POST annoncent `Accept: application/json, text/event-stream`, puis
`MCP-Protocol-Version: 2025-11-25` après l’initialisation qui négocie cette version.
Les notifications reçoivent 202 sans corps ; GET authentifié reçoit 405, sans SSE.
Cookies, identifiants Session, secrets dans l’URL, en-têtes de sécurité dupliqués
et requêtes groupées sont refusés.

Corps limité à 32 Kio ; au-delà d’environ 341 Kio de données, l’outil renvoie
`response_too_large` : précisez les filtres du journal. Limite de 60 POST par
minute et par compte, 600 au total, dans une fenêtre fixe en mémoire réinitialisée
au redémarrage. Le pool HTTP borné existant et les limites générales du proxy
s’appliquent également.

401 : clé absente, expirée ou révoquée ; 403 : origine/Host refusé ou aucun droit
utilisable ; 429 : limite atteinte (Retry-After fourni par l’agent) ; 503 :
authentification indisponible, sans accès anonyme de secours. Les erreurs d’outil
utilisent `isError: true` ; les arguments invalides utilisent JSON-RPC -32602.

## API de gestion

`GET /v1/auth/tokens` renvoie `keys` (ID public, nom, scopes, created_at, expires_at)
et `available_scopes`. Les dates sont en secondes Unix ; created_at vaut null
pour les anciens jetons. POST accepte exactement l’un des objets suivants :

```json
{"operation":"create","name":"Assistant","scopes":["status:read"],"ttl":86400}
```

```json
{"operation":"revoke","id":"IDENTIFIANT_PUBLIC_DE_LA_LISTE"}
```

La création renvoie `id`, `secret` une seule fois et `expires_at` ; la révocation
renvoie `revoked: true`. Les réponses interdisent la mise en cache. La liste ne
révèle jamais les empreintes servant à authentifier les clés. `/v1/auth/info`
annonce désormais `api_keys` et l’activation de `mcp`.


## OAuth optionnel avec HTTPdis

OAuth reste désactivé par défaut. Il nécessite le **module OAuth HTTPdis de
développement**, absent de HTTPdis 0.7.2. Les images et paquets Monit-Docker publiés
ne contiennent pas encore cette intégration. Pour une installation de développement
depuis les sources, ajoutez cette révision vérifiée :

```sh
python -m pip install 'HTTPdis[auth,oauth] @ git+https://github.com/decryptus/httpdis.git@816a9ee6a3cea6476d54cc67fc2affc2e90f6901'
```

Créez un registre YAML de clients (sans secret pour ce profil de client public) :

```yaml
clients:
  - client_id: my-assistant
    name: My assistant
    redirect_uris:
      - https://assistant.example/callback
    scopes:
      - status:read
      - audit:read
```

Utilisez **exactement** l’URL de retour fournie par le client, chemin et port compris.
Seuls les clients publics préenregistrés sont pris en charge : pas d’enregistrement
dynamique, de secret client, d’OpenID Connect ou de JWT. Les URL de retour sont en
HTTPS, sauf les adresses de boucle locale HTTP explicites (`127.0.0.1` ou `::1`).

Ajoutez `--oauth-clients-file /etc/monit-docker/oauth-clients.yaml` à la commande
`serve`, ou `serve.oauth_clients_file` au YAML. Cela exige `mcp`, les comptes
SQLite et une `auth_origin` HTTPS. Utilisez la version correspondante de
`ui/nginx/sqlite.conf` et des fichiers web. Gardez l’agent sur le réseau privé.
Une configuration invalide ou un module absent bloque le démarrage sans repli
d’authentification.

Le client utilise l’URL MCP et son identifiant enregistré. La découverte passe
par `/.well-known/oauth-protected-resource` (également avec le suffixe `/mcp`)
et `/.well-known/oauth-authorization-server`. Les chemins sont `/oauth/authorize`,
`/oauth/token` et `/oauth/revoke`. Les échanges machine utilisent des formulaires
POST, sans cookie ni en-tête Authorization. Les clients publics utilisent
`client_id` et PKCE au lieu d’un secret client. Le paramètre `resource` doit être
l’URL MCP complète lors de l’autorisation et de l’échange de jetons. La découverte
initiale demande uniquement `status:read`, pour permettre la connexion des lecteurs.
L’accès au journal exige une demande explicite de `audit:read` par le client. Aucun
CORS n’est ouvert pour les navigateurs d’une autre origine.

L’utilisateur se connecte avec son compte, voit l’application, l’URL de retour
exacte et les droits demandés en français ou anglais, puis choisit Autoriser ou
Refuser. Charger la page n’accorde aucun droit. Le consentement exige une session
navigateur, la même origine et le jeton CSRF ; ni les sessions natives ni les clés
API ne peuvent l’accorder. Le bouton **Applications connectées** liste les accès
accordés et permet de les révoquer. Seuls `status:read` et `audit:read` sont
accordables, dans la limite des droits du compte.

Les jetons sont opaques : accès de 10 minutes maximum, code de 2 minutes et demande
de consentement de 5 minutes. Chaque renouvellement remplace le jeton de
renouvellement ; l’autorisation complète expire après 30 jours. Réutiliser un code
déjà échangé ou un ancien jeton révoque toute l’autorisation, y compris les nouveaux
jetons. Sérialisez donc les renouvellements. Changement de mot de passe ou de rôle,
compte désactivé, suppression du client et révocation retirent l’accès. Les jetons
OAuth ne fonctionnent que sur `/mcp`, jamais sur les API REST ou de comptes.
Les clés API restent utilisables et révocables séparément.

Les routes OAuth partagent une limite de 120 requêtes/minute par processus et un
corps maximal de 8 Kio, en plus des limites du proxy TLS. Les réponses sont
non stockables. Ne journalisez jamais les jetons, demandes de consentement ou
paramètres de retour. Le proxy fourni désactive ses journaux d’accès pour les
routes OAuth d’autorisation, d’échange et de découverte. Les diagnostics OAuthlib
sont restreints lors de l’activation du module.
