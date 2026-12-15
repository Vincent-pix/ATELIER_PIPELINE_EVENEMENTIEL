# Fiche individuelle — @erahmehdi-ui

## Rôle(s)

Plateforme

## Ce que j'ai livré

| PR | Titre | Issue fermée |
|---|---|---|
| #8 | chore(team): add erahmehdi-ui as plateforme owner | #1 |
| #18 | feat(infra): init AWS idempotente, réseaux et durcissement compose | #12 |
| #24 | feat(infra): add swarm stack with secrets and rolling update | #21 |

## Les reviews que j'ai faites

| PR relue | Ce que j'ai vérifié / proposé |
|---|---|
| #11 | Validation du contrat d'interface (noms des ressources S3/SQS/DLQ/DynamoDB et chemins des Docker secrets) |
| #23 | Vérification du job CI e2e (compose up --wait, tests/e2e.sh, down -v), du scan Trivy bloquant CRITICAL et du push GHCR |

## Une difficulté rencontrée et comment je l'ai résolue

Lors du passage de l'API (`gunicorn`) en système de fichiers racine en lecture seule (`read_only: true`) avec un utilisateur non-root (`10001`), le démarrage échouait car Gunicorn tentait d'écrire dans son répertoire `$HOME` par défaut. J'ai résolu ce blocage en définissant `HOME: /tmp` dans `compose.yml` et `stack.yml` afin d'orienter ces écritures temporaires vers le montage `tmpfs` `/tmp`, tout en conservant le durcissement complet (`cap_drop: [ALL]`, `read_only: true`, `no-new-privileges`).

## Ce que j'ai appris d'un autre rôle

En relisant les PR des rôles **API** et **CI & Ops**, j'ai vu concrètement comment le code applicatif Python bascule de manière transparente entre les variables d'environnement en développement et la lecture des fichiers `/run/secrets/*` montés en mémoire par Docker Swarm, ainsi que la manière dont GitHub Actions enchaîne le scan Trivy bloquant et les tests E2E contre la stack Compose avant toute publication sur GHCR.

## Score `./scripts/check.sh infra` en fin d'atelier

```text
━━ Rôle Plateforme (infra/, compose.yml, stack.yml)
  ✅ Réseaux front et back déclarés
  ✅ api sur front+back, worker sur back seulement, Floci hors de front
  ✅ Named volumes floci-data, prometheus-data, grafana-data
  ✅ api durci (user 10001, cap_drop ALL, read_only, no-new-privileges)
  ✅ worker durci (user 10001, cap_drop ALL, read_only, no-new-privileges)
  ✅ stack.yml valide
  ✅ stack.yml : api et worker consomment les 2 Docker secrets
  ✅ stack.yml : api 2 replicas, update start-first + rollback
  ✅ init-aws.sh est idempotent (2 exécutions sans erreur)
  ✅ Bucket, queue, DLQ (redrive maxReceiveCount=3) et table existent
  ✅ En marche : api attachée à front, worker non

━━ Score
  infra   11 / 11
```
