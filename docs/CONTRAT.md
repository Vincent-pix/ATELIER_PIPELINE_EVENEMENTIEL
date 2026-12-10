# 📜 Contrat d'interface — v1

**Source de vérité partagée par l'API, le Worker, la Plateforme et CI & Ops.**

Ce contrat définit les échanges, les formats de données, les ressources et les conventions communes du pipeline événementiel.

Il a été élaboré collectivement en séquence 0 et validé par les quatre rôles. Toute modification ultérieure doit passer par une Pull Request relue par les rôles concernés.

## Validations de l'équipe

- [x] API — validé
- [x] Worker — validé
- [x] Plateforme — validé
- [x] CI & Ops — validé

---

## 1. Noms des ressources AWS / Floci

| Ressource | Nom |
|---|---|
| Bucket S3 | `uploads` |
| Queue SQS | `jobs` |
| Dead Letter Queue (DLQ) | `jobs-dlq` |
| `maxReceiveCount` | `3` |
| Table DynamoDB | `results` |
| Clé de partition | `job_id` |
| Type de clé | `String` |
| Région AWS | `us-east-1` |
| Endpoint Floci | `http://floci:4566` |

## 2. Format du message SQS

Après le dépôt du fichier dans S3 et la création de l'entrée DynamoDB, l'API transmet au Worker un message JSON.

**Exemple :**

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
| `job_id` | String | Identifiant unique du dépôt |
| `bucket` | String | Nom du bucket S3 |
| `key` | String | Chemin du fichier dans S3 |
| `filename` | String | Nom du fichier original |

## 3. Format de l'item DynamoDB

**Table :** `results`
**Clé de partition :** `job_id` (String).

| Champ | Type | Description |
|---|---|---|
| `job_id` | String | Identifiant unique du dépôt |
| `status` | String | Statut du traitement |
| `filename` | String | Nom du fichier |
| `submitted_at` | String | Date du dépôt en UTC |
| `processed_at` | String | Date du traitement en UTC |
| `lines` | Number | Nombre de lignes |
| `words` | Number | Nombre de mots |
| `bytes` | Number | Taille du fichier en octets |
| `sha256` | String | Empreinte SHA-256 |
| `error` | String | Description de l'erreur éventuelle |

**Statuts possibles :**

- `PENDING` : fichier reçu et en attente de traitement.
- `DONE` : traitement terminé avec succès.
- `FAILED` : traitement échoué.

Les informations de traitement sont renseignées par le Worker.

Pour un dépôt en attente, les informations de traitement ne sont pas encore renseignées. En cas d'échec, le champ `error` permet de décrire l'erreur rencontrée.

## 4. Routes de l'API

**Port HTTP :** `8000`

| Méthode | Chemin | Codes HTTP |
|---|---|---|
| POST | `/upload` | 202, 400, 413, 500 |
| GET | `/status/<job_id>` | 200, 404 |
| GET | `/healthz` | 200, 503 |
| GET | `/metrics` | 200 |

### POST `/upload`

Reçoit un fichier via `multipart/form-data` avec le champ `file`.

**Réponse en cas de succès (202) :**

```json
{
  "job_id": "abc123",
  "status": "PENDING"
}
```

**Ordre des opérations :**

1. Enregistrement du fichier dans S3.
2. Création de l'item DynamoDB avec le statut `PENDING`.
3. Publication du message dans SQS.
4. Retour HTTP `202` avec le `job_id`.

### GET `/status/<job_id>`

Permet de consulter le statut d'un dépôt.

**Réponse en cas de succès (200) :**

```json
{
  "job_id": "abc123",
  "status": "DONE",
  "filename": "rapport.txt",
  "lines": 50,
  "words": 350,
  "bytes": 2400,
  "sha256": "empreinte_sha256"
}
```

Les informations de traitement sont disponibles lorsque le Worker a terminé le traitement.

Si le dépôt n'existe pas : HTTP `404`.

### GET `/healthz`

Vérifie la disponibilité de l'API et de Floci.

- `200` : service disponible.
- `503` : service indisponible.

### GET `/metrics`

Expose les métriques Prometheus de l'API au format Prometheus.

## 5. Métriques Prometheus

### API

**Port :** `8000`
**Endpoint :** `/metrics`

| Métrique | Type | Description |
|---|---|---|
| `uploads_total` | Counter | Nombre total de dépôts |
| `http_requests_total` | Counter | Nombre de requêtes HTTP |
| `upload_bytes` | Histogram | Taille des fichiers déposés |

Labels de `http_requests_total` :
- `route`
- `code`

### Worker

**Port :** `9100`
**Endpoint :** `/metrics`

| Métrique | Type | Description |
|---|---|---|
| `jobs_processed_total` | Counter | Nombre de traitements réussis |
| `jobs_failed_total` | Counter | Nombre de traitements échoués |
| `job_processing_seconds` | Histogram | Durée des traitements |

L'histogramme `job_processing_seconds` permet notamment de calculer le p95 dans Grafana.

## 6. Variables d'environnement et Docker secrets

### Variables d'environnement

| Variable | Valeur |
|---|---|
| `AWS_ENDPOINT_URL` | `http://floci:4566` |
| `AWS_DEFAULT_REGION` | `us-east-1` |
| `BUCKET_NAME` | `uploads` |
| `QUEUE_NAME` | `jobs` |
| `TABLE_NAME` | `results` |
| `APP_VERSION` | `dev` |
| `METRICS_PORT` | `9100` pour le Worker |

En développement, les identifiants AWS factices sont utilisés :

```env
AWS_ACCESS_KEY_ID=test
AWS_SECRET_ACCESS_KEY=test
```

### Docker secrets

**Noms des secrets :**
- `aws_access_key_id`
- `aws_secret_access_key`

**Chemin de lecture dans les conteneurs :**

```text
/run/secrets/
```

En production Swarm, les identifiants sont fournis via Docker secrets.

## 7. Ports internes

| Service | Port | Utilisation |
|---|---|---|
| API | 8000 | Requêtes HTTP |
| API | 8000 | Métriques Prometheus sur `/metrics` |
| Worker | 9100 | Métriques Prometheus sur `/metrics` |
| Floci | 4566 | Émulation des services AWS |

## 8. Format des fichiers acceptés

Pour la version 1 :

- **Extension acceptée :** `.txt`
- **Format :** texte brut.
- **Encodage :** UTF-8.

Le Worker :
- compte les lignes ;
- compte les mots ;
- calcule la taille du fichier en octets ;
- calcule une empreinte SHA-256.

La prise en charge des PDF pourra être envisagée dans une version ultérieure.

## 9. Gestion des erreurs et DLQ

- Un traitement réussi passe le statut à `DONE`.
- Un échec de traitement passe le statut à `FAILED`.
- Un message illisible peut être réessayé puis envoyé dans la DLQ.
- La file source `jobs` redirige les messages vers `jobs-dlq` avec `maxReceiveCount = 3`.
- Un message traité avec succès est supprimé de la queue SQS.

Après le nombre maximal de tentatives autorisé, le message est redirigé vers la DLQ pour permettre son analyse.

---

## Validation finale

Ce contrat constitue la référence commune aux quatre rôles du projet :

- API
- Worker
- Plateforme
- CI & Ops

Toute modification de ce contrat doit faire l'objet d'une Pull Request relue par les rôles concernés.