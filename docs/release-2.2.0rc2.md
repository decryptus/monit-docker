# Monit-Docker 2.2.0rc2 — HTTPdis OAuth and read-only MCP

**Candidate for qualification, not a stable release.** This candidate keeps the
optional read-only storage module from 2.2.0rc1 and adds read-only MCP, named
API keys and optional OAuth through the published HTTPdis 0.8.0 provider.
The agent now installs `HTTPdis[auth,oauth]>=0.8.0`; qualification exercises
the exact 0.8.0 minimum instead of a development Git revision.

Use matching 2.2.0rc2 agent and UI images. Existing stable installation examples
retain 2.1.1. Accounts, sessions, configuration, state and audit data must be
preserved for upgrade and rollback. No OAuth client or grant is created by
installing the update. MCP requires explicit SQLite authentication and `--mcp`;
OAuth also requires a public-client YAML registry and HTTPS login/consent setup.
See the [MCP guide](mcp.md) and [storage guide](storage.md).

MCP exposes cached monitoring reads only. OAuth uses Authorization Code with
mandatory PKCE S256, opaque access tokens, rotating refresh tokens and revocation.
Dynamic client registration, confidential clients and OpenID Connect are not
supported. Model-provider credentials remain separate.

Candidate packages and images are published on PyPI, Docker Hub and GHCR.
[Publication and exact-image acceptance evidence](https://github.com/decryptus/monit-docker/actions/runs/47921210525)
records the delivery checks. Stable promotion and live deployment remain separate;
earlier candidate evidence does not qualify these new artifacts. Physical mobile
notification receipt and real-model AI quality are not established by this update.

## Français

**Candidate destinée à la qualification, pas une version stable.** Elle conserve
le stockage facultatif en lecture seule de 2.2.0rc1 et ajoute MCP en lecture
seule, les clés API nommées et OAuth optionnel via HTTPdis 0.8.0 publié.
L’agent installe `HTTPdis[auth,oauth]>=0.8.0` ; les essais utilisent exactement
la version minimale 0.8.0 à la place d’une révision Git de développement.

Utiliser l’agent et l’interface 2.2.0rc2 ensemble. Les exemples stables restent
en 2.1.1. Conserver comptes, sessions, configuration, état et journaux pour la
mise à niveau et le retour arrière. L’installation ne crée aucun client ni
accord OAuth. MCP exige SQLite et `--mcp` ; OAuth exige aussi le registre YAML
de clients publics et la configuration HTTPS de connexion et consentement.
Voir les guides [MCP](mcp-fr.md) et [stockage](storage-fr.md).

MCP ne fournit que des lectures des données en cache. OAuth utilise PKCE S256,
des jetons opaques, leur renouvellement avec rotation et leur révocation.
L’enregistrement dynamique, les clients confidentiels et OpenID Connect ne sont
pas pris en charge. Les paquets et images de la candidate sont publiés sur
PyPI, Docker Hub et GHCR. Les [résultats de publication et de qualification des
images exactes](https://github.com/decryptus/monit-docker/actions/runs/47921210525)
sont enregistrés dans la chaîne de livraison ; ils n’établissent ni déploiement
réel, ni réception mobile physique, ni qualité des modèles IA.
