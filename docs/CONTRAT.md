# 📜 Contrat d'interface — v1

> Source de vérité partagée par l'API, le worker, la plateforme et la CI.
> À remplir **ensemble** en séquence 0, puis à valider dans l'issue « Contrat d'interface v1 »
> (template `📜 Contrat d'interface`). Toute modification ultérieure passe par une PR relue
> par les rôles concernés.
>
> Validé par : API ☐ · Worker ☐ · Plateforme ☐ · CI & Ops ☐
> **Validations de l'équipe :**
> - [x] API — validé
> - [x] Worker — validé
> - [x] Plateforme — validé
> - [x] CI & Ops — validé
# Contrat d'interface — Pipeline événementiel

## 1. Noms des ressources AWS / Floci

| Ressource | Nom |
|---|---|
| Bucket S3 | uploads |
| Queue SQS | jobs |
| Dead Letter Queue (DLQ) | jobs-dlq |
| maxReceiveCount | 3 |
| Table DynamoDB | results |
| Clé de partition | job_id |
| Type de clé | String |
| Région AWS | us-east-1 |
| Endpoint Floci | http://floci:4566 |

## 2. Format du message SQS

L'API transmet au Worker un message JSON après le dépôt du fichier dans S3 et la création de l'entrée DynamoDB.

Exemple :

```json
{
  "job_id": "abc123",
  "bucket": "uploads",
  "key": "abc123/rapport.txt",
  "filename": "rapport.txt"
}
```

| Champ | Type | Description |
|---|---|---|
| job_id | String | Identifiant unique du dépôt |
| bucket | String | Nom du bucket S3 |
| key | String | Chemin du fichier dans S3 |
| filename | String | Nom du fichier original |

## 3. Format de l'item DynamoDB

Table : results

Clé de partition : job_id (String).

| Champ | Type | Description |
|---|---|---|
| job_id | String | Identifiant unique du dépôt |
| status | String | Statut du traitement |
| filename | String | Nom du fichier |
| submitted_at | String | Date du dépôt en UTC |
| processed_at | String | Date du traitement en UTC |
| lines | Number | Nombre de lignes |
| words | Number | Nombre de mots |
| bytes | Number | Taille du fichier en octets |
| sha256 | String | Empreinte SHA-256 |
| error | String | Description de l'erreur éventuelle |

Statuts possibles :

- PENDING : fichier reçu et en attente de traitement.
- DONE : traitement terminé avec succès.
- FAILED : traitement échoué.

Les informations de traitement sont renseignées par le Worker.

## 4. Routes de l'API

Port HTTP : 8000.

| Méthode | Chemin | Codes HTTP |
|---|---|---|
| POST | /upload | 202, 400, 413, 500 |
| GET | /status/<job_id> | 200, 404 |
| GET | /healthz | 200, 503 |
| GET | /metrics | 200 |

### POST /upload

Reçoit un fichier via multipart/form-data avec le champ file.

Réponse en cas de succès (202) :

```json
{
  "job_id": "abc123",
  "status": "PENDING"
}
```

Ordre des opérations :

1. Enregistrement du fichier dans S3.
2. Création de l'item DynamoDB avec le statut PENDING.
3. Publication du message dans SQS.
4. Retour HTTP 202 avec le job_id.

### GET /status/<job_id>

Permet de consulter le statut d'un dépôt.

Réponse (200) :

```json
{
  "job_id": "abc123",
  "status": "DONE",
  "filename": "rapport.txt",
  "lines": 50,
  "words": 350,
  "bytes": 2400,
  "sha256": "empreinte_sha256"
}git diff --check
git status
git diff -- docs/CONTRAT.md
```

Si le dépôt n'existe pas : HTTP 404.

### GET /healthz

Vérifie la disponibilité de l'API et de Floci.

- 200 : service disponible.
- 503 : service indisponible.

### GET /metrics

Expose les métriques Prometheus de l'API au format Prometheus.

## 5. Métriques Prometheus

### API

Port : 8000

Endpoint : /metrics

| Métrique | Type | Description |
|---|---|---|
| uploads_total | Counter | Nombre total de dépôts |
| http_requests_total | Counter | Nombre de requêtes HTTP |
| upload_bytes | Histogram | Taille des fichiers déposés |

Labels de http_requests_total :
- route
- code

### Worker

Port : 9100

Endpoint : /metrics

| Métrique | Type | Description |
|---|---|---|
| jobs_processed_total | Counter | Nombre de traitements réussis |
| jobs_failed_total | Counter | Nombre de traitements échoués |
| job_processing_seconds | Histogram | Durée des traitements |

L'histogramme job_processing_seconds permet notamment de calculer le p95 dans Grafana.

## 6. Variables d'environnement et Docker secrets

### Variables d'environnement

| Variable | Valeur |
|---|---|
| AWS_ENDPOINT_URL | http://floci:4566 |
| AWS_DEFAULT_REGION | us-east-1 |
| BUCKET_NAME | uploads |
| QUEUE_NAME | jobs |
| TABLE_NAME | results |
| APP_VERSION | dev |
| METRICS_PORT | 9100 pour le Worker |

En développement, les identifiants AWS factices sont utilisés :

- AWS_ACCESS_KEY_ID=test
- AWS_SECRET_ACCESS_KEY=test

### Docker secrets

Noms des secrets :

- aws_access_key_id
- aws_secret_access_key

Chemin de lecture dans les conteneurs :

/run/secrets/

En production Swarm, les identifiants sont fournis via Docker secrets.

## 7. Ports internes

| Service | Port | Utilisation |
|---|---|---|
| API | 8000 | Requêtes HTTP |
| API | 8000 | Métriques Prometheus sur /metrics |
| Worker | 9100 | Métriques Prometheus sur /metrics |
| Floci | 4566 | Émulation des services AWS |

## 8. Format des fichiers acceptés

Pour la version 1 :

- Extension acceptée : .txt
- Format : texte brut.
- Encodage : UTF-8.
- Le Worker compte les lignes, les mots et les octets.
- Le Worker calcule une empreinte SHA-256.

La prise en charge des PDF pourra être envisagée dans une version ultérieure.

## 9. Gestion des erreurs et DLQ

- Un traitement réussi passe le statut à DONE.
- Un échec de traitement passe le statut à FAILED.
- Un message illisible peut être réessayé puis envoyé dans la DLQ.
- La DLQ est configurée avec maxReceiveCount = 3.
- Un message traité avec succès est supprimé de la queue SQS.

---

Contrat partagé entre les quatre rôles :

- API
- Worker
- Plateforme
- CI & Ops

## Ressources AWS (Floci)

| Élément | Valeur |
|---|---|
| Endpoint (dans le réseau Docker) | `http://floci:4566` |
| Région | `us-east-1` |
| Bucket S3 | `uploads` |
| Queue SQS | `jobs` |
| Dead-letter queue | `jobs-dlq`, `maxReceiveCount=` … |
| Table DynamoDB | `results`, clé de partition … |
| Clé S3 d'un fichier | … |

## Message SQS (JSON, publié par l'API)

```json
{
  "job_id": "…",
  "…": "…"
}
```

## Item DynamoDB (`results`)

| Attribut | Type | Écrit par | Remarque |
|---|---|---|---|
| `job_id` | S | | clé de partition |
| `status` | S | | valeurs possibles : … |
| … | | | |

## API HTTP (port 8000)

| Route | Requête | Réponses |
|---|---|---|
| `POST /upload` | | |
| `GET /status/<job_id>` | | |
| `GET /healthz` | | |
| `GET /metrics` | | |

## Gestion des erreurs du worker

| Cas | Décision |
|---|---|
| Succès | |
| Fichier S3 absent | |
| Message illisible | |

## Métriques Prometheus

| Service | Port | Métriques |
|---|---|---|
| API | | |
| Worker | | |

## Configuration commune

| Variable | Défaut |
|---|---|
| `AWS_ENDPOINT_URL` | |
| … | |

**Secrets** : noms des Docker secrets, chemin de lecture, comportement si absents : …
