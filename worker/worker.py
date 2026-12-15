"""Worker du pipeline : consomme la queue SQS, analyse le fichier S3, écrit le résultat dans DynamoDB.

Contrat : voir docs/CONTRAT.md (source de vérité partagée avec l'API).
"""

import hashlib
import json
import logging
import os
import signal
import time
from datetime import UTC, datetime

import boto3
from botocore.config import Config
from prometheus_client import Counter, Histogram, start_http_server

BUCKET_NAME = os.environ.get("BUCKET_NAME", "uploads")
QUEUE_NAME = os.environ.get("QUEUE_NAME", "jobs")
TABLE_NAME = os.environ.get("TABLE_NAME", "results")
METRICS_PORT = int(os.environ.get("METRICS_PORT", "9100"))
SECRETS_DIR = os.environ.get("SECRETS_DIR", "/run/secrets")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s worker %(levelname)s %(message)s",
)
log = logging.getLogger("worker")

JOBS_PROCESSED = Counter(
    "jobs_processed_total",
    "Nombre de jobs traités avec succès",
)
JOBS_FAILED = Counter(
    "jobs_failed_total",
    "Nombre de jobs en échec",
)
PROCESSING_SECONDS = Histogram(
    "job_processing_seconds",
    "Durée de traitement des jobs en secondes",
)


class PermanentError(Exception):
    """Erreur définitive (fichier absent...) : inutile de réessayer le message."""


running = True


def stop(signum, _frame):
    """Arrête le Worker après le message en cours."""
    global running
    log.info("signal %s reçu, arrêt après le message en cours", signum)
    running = False


def read_secret(name, env_var):
    """Lit un Docker secret, sinon la variable d'environnement."""
    try:
        with open(os.path.join(SECRETS_DIR, name), encoding="utf-8") as f:
            return f.read().strip()
    except FileNotFoundError:
        return os.environ.get(env_var)


def aws(service, kind="client"):
    """Crée un client ou une ressource boto3 pointant vers Floci."""
    factory = boto3.client if kind == "client" else boto3.resource
    return factory(
        service,
        endpoint_url=os.environ.get("AWS_ENDPOINT_URL"),
        region_name=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"),
        aws_access_key_id=read_secret(
            "aws_access_key_id", "AWS_ACCESS_KEY_ID"
        ),
        aws_secret_access_key=read_secret(
            "aws_secret_access_key", "AWS_SECRET_ACCESS_KEY"
        ),
        config=Config(
            connect_timeout=2,
            read_timeout=15,
            retries={"max_attempts": 2},
        ),
    )


def compute_stats(data):
    """Calcule les statistiques du contrat pour le contenu data (bytes)."""
    text = data.decode("utf-8", errors="replace")

    return {
        "lines": len(text.splitlines()),
        "words": len(text.split()),
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def process(body, s3, table):
    """Traite un message SQS et enregistre le résultat dans DynamoDB."""
    payload = json.loads(body)

    job_id = payload["job_id"]
    bucket = payload["bucket"]
    key = payload["key"]
    filename = payload.get("filename", os.path.basename(key))

    try:
        response = s3.get_object(Bucket=bucket, Key=key)
        data = response["Body"].read()
    except Exception as exc:
        error_code = getattr(exc, "response", {}).get(
            "Error", {}
        ).get("Code")

        if error_code in ("NoSuchKey", "404", "NotFound"):
            raise PermanentError(
                f"Fichier S3 introuvable : {key}"
            ) from exc

        raise

    stats = compute_stats(data)

    return table.update_item(
        Key={"job_id": job_id},
        UpdateExpression=(
            "SET #status = :status, filename = :filename, "
            "processed_at = :processed_at, #lines = :lines, "
            "words = :words, #bytes = :bytes, sha256 = :sha256"
        ),
        ExpressionAttributeNames={
            "#status": "status",
            "#bytes": "bytes",
            "#lines": "lines",
        },
        ExpressionAttributeValues={
            ":status": "DONE",
            ":filename": filename,
            ":processed_at": datetime.now(UTC).isoformat(),
            ":lines": stats["lines"],
            ":words": stats["words"],
            ":bytes": stats["bytes"],
            ":sha256": stats["sha256"],
        },
    )


def make_message_visible(sqs, queue_url, receipt):
    """Remet immédiatement un message SQS en visibilité."""
    try:
        sqs.change_message_visibility(
            QueueUrl=queue_url,
            ReceiptHandle=receipt,
            VisibilityTimeout=0,
        )
    except Exception:
        log.exception(
            "Impossible de rendre le message immédiatement visible"
        )


def handle(message, sqs, queue_url, s3, table):
    """Traite un message et décide de son sort."""
    receipt = message["ReceiptHandle"]
    start = time.perf_counter()

    try:
        process(message["Body"], s3, table)

        sqs.delete_message(
            QueueUrl=queue_url,
            ReceiptHandle=receipt,
        )
        JOBS_PROCESSED.inc()

    except PermanentError as exc:
        try:
            payload = json.loads(message["Body"])
            table.update_item(
                Key={"job_id": payload["job_id"]},
                UpdateExpression="SET #status = :status, #error = :error",
                ExpressionAttributeNames={
                    "#status": "status",
                    "#error": "error",
                },
                ExpressionAttributeValues={
                    ":status": "FAILED",
                    ":error": str(exc),
                },
            )
        except Exception:
            log.exception(
                "Impossible d'enregistrer l'échec définitif : message à retenter"
            )
            make_message_visible(sqs, queue_url, receipt)
            JOBS_FAILED.inc()
            return

        sqs.delete_message(
            QueueUrl=queue_url,
            ReceiptHandle=receipt,
        )
        JOBS_FAILED.inc()

    except Exception:
        log.exception("Erreur pendant le traitement : message à retenter")
        make_message_visible(sqs, queue_url, receipt)
        JOBS_FAILED.inc()

    finally:
        PROCESSING_SECONDS.observe(time.perf_counter() - start)


def get_queue_url(sqs):
    """Attend que la queue existe."""
    while running:
        try:
            return sqs.get_queue_url(
                QueueName=QUEUE_NAME
            )["QueueUrl"]
        except Exception as exc:
            log.warning(
                "queue %s indisponible (%s), nouvel essai dans 2 s",
                QUEUE_NAME,
                exc,
            )
            time.sleep(2)

    return None


def main():
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    start_http_server(METRICS_PORT)

    sqs = aws("sqs")
    s3 = aws("s3")
    table = aws("dynamodb", "resource").Table(TABLE_NAME)

    queue_url = get_queue_url(sqs)

    if not queue_url:
        log.info("Arrêt demandé avant la connexion à la queue")
        return

    log.info(
        "en écoute sur %s, métriques sur :%d",
        queue_url,
        METRICS_PORT,
    )

    while running:
        try:
            response = sqs.receive_message(
                QueueUrl=queue_url,
                MaxNumberOfMessages=5,
                WaitTimeSeconds=10,
            )

            for message in response.get("Messages", []):
                if not running:
                    break

                handle(message, sqs, queue_url, s3, table)

        except Exception:
            log.exception(
                "Erreur pendant la récupération des messages SQS"
            )
            if running:
                time.sleep(2)


if __name__ == "__main__":
    main()
