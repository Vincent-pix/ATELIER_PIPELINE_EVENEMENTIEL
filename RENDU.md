# 📝 Rendu de l'équipe

> Chaque section est rédigée par le(s) titulaire(s) du rôle, **dans une PR relue par un autre
> membre**. Réponses courtes et précises : 3 à 6 lignes, avec une commande ou un extrait de
> code quand c'est utile. Le post-mortem est rédigé ensemble.

**Équipe** : … · **Dépôt** : [ATELIER_PIPELINE_EVENEMENTIEL](https://github.com/Vincent-pix/ATELIER_PIPELINE_EVENEMENTIEL) · **Release** : `v1.0.0`

---

## 1. Rôle API — @diyamaisuria

**Q1.** Pourquoi `POST /upload` renvoie-t-il `202 Accepted` et pas `200 OK` ? Que doit faire le client ensuite ?

> `202` confirme que le dépôt a été accepté et mis en file, mais que son traitement asynchrone n'est pas terminé. La réponse fournit un `job_id` ; le client appelle `GET /status/<job_id>` à intervalles raisonnables jusqu'à `DONE` ou `FAILED`. `200` conviendrait à une opération déjà terminée.

**Q2.** Dans quel ordre l'API écrit-elle dans S3, DynamoDB et SQS ? Que se passerait-il si elle envoyait le message SQS avant d'écrire `PENDING` ?

> L'API écrit d'abord l'objet dans S3, crée ensuite l'entrée DynamoDB en `PENDING`, puis publie le message dans SQS. Si SQS partait avant l'écriture `PENDING`, un worker pourrait terminer et écrire `DONE` avant que l'API n'écrive `PENDING` : cette dernière écriture pourrait alors écraser l'état final.

**Q3.** Comment l'API obtient-elle ses identifiants AWS en Compose, puis en Swarm ? Pourquoi garder un repli sur les variables d'environnement ?

> En Compose, l'API reçoit `AWS_ACCESS_KEY_ID` et `AWS_SECRET_ACCESS_KEY` dans son environnement (identifiants locaux factices pour Floci). En Swarm, les secrets Docker sont montés en fichiers sous `/run/secrets/aws_access_key_id` et `/run/secrets/aws_secret_access_key`, que `read_secret()` lit en priorité. Le repli vers l'environnement permet de garder le lancement local et les tests simples lorsqu'aucun fichier secret n'est monté.

**Q4.** Comparez `docker history` avant/après le multi-stage. Qu'est-ce qui a disparu de l'image finale, et pourquoi la taille ne baisse-t-elle pas autant qu'espéré ?

> Avant, `pip install -r requirements.txt` s'exécutait dans l'unique image runtime. Après, l'installation est confinée au stage builder ; l'image finale ne copie que `/opt/venv` et `app.py`, donc les éléments de construction et leurs couches ne sont pas livrés. La baisse reste limitée car l'image finale conserve Python, sa base système et toutes les dépendances nécessaires à l'exécution dans le venv.

## 2. Rôle Worker — @nina0606-0

**Q1.** Que se passe-t-il si le worker plante **entre** `receive_message` et `delete_message` ? Le fichier est-il perdu ? Peut-il être traité deux fois ?

> Non, le fichier n'est pas perdu. Quand SQS délivre un message, il devient temporairement invisible pendant le `VisibilityTimeout`. Si le Worker plante avant `delete_message`, le message redevient visible et pourra être récupéré par un Worker. Il peut être traité deux fois si le Worker a effectué le traitement avant de planter. Le traitement doit donc être idempotent.

**Q2.** Quelle différence faites-vous entre une erreur « définitive » (→ `FAILED`) et une erreur « passagère » (→ retry puis DLQ) ? Donnez un exemple de chaque.

> Une erreur définitive, comme un fichier S3 introuvable (`NoSuchKey`), entraîne l'enregistrement du statut `FAILED` dans DynamoDB puis la suppression du message si cet enregistrement réussit. Une erreur passagère, comme une indisponibilité de DynamoDB ou un problème réseau, entraîne une nouvelle tentative. Après plusieurs échecs, SQS peut envoyer le message dans la DLQ selon le `maxReceiveCount` configuré.

**Q3.** Pourquoi un long polling (`WaitTimeSeconds=10`) plutôt qu'une boucle `receive_message` + `sleep(1)` ?

> Le long polling permet à SQS d'attendre jusqu'à 10 secondes qu'un message arrive avant de répondre. Cela évite de multiplier les requêtes inutiles lorsque la queue est vide. On réduit ainsi la consommation de ressources, le nombre d'appels AWS et les coûts, tout en récupérant rapidement les nouveaux messages.

**Q4.** Avec 2 replicas du worker en Swarm, comment SQS évite-t-il qu'un même message soit traité par les deux en même temps ? Montrez-le avec une requête PromQL.

> Lorsqu'un Worker reçoit un message, celui-ci devient temporairement invisible pour les autres consommateurs pendant le `VisibilityTimeout`. Ce mécanisme ne garantit pas une exécution exactement une fois : des doublons restent possibles. La requête suivante montre le débit par replica, mais ne permet pas de prouver l'absence de doublons.

```promql
sum by (instance) (rate(jobs_processed_total[5m]))
```

## 3. Rôle Plateforme — @erahmehdi-ui

**Q1.** Pourquoi le worker n'est-il **pas** sur le réseau `front` ? Quel risque concret cela évite-t-il ?

> Le worker est un consommateur asynchrone interne qui tire ses tâches depuis SQS (`back`) et n'expose aucune API publique. L'isoler sur `back` réduit la surface d'attaque : un composant uniquement connecté à `front` ne peut pas joindre directement le worker ni son endpoint de métriques (`/metrics` sur le port 9100).

**Q2.** Named volume ou bind mount : lequel avez-vous utilisé pour quoi, et pourquoi ?

> Nous avons utilisé des **named volumes** (`floci-data`, `prometheus-data`, `grafana-data`) pour les données persistantes. Docker gère leur stockage indépendamment du cycle de vie des conteneurs. Les **bind mounts** en lecture seule (`:ro`) fournissent les scripts et configurations en développement sans reconstruire d'image. Ils sont remplacés par des Docker configs en Swarm.

**Q3.** Pourquoi `docker stack deploy` a-t-il besoin d'une registry, alors que `docker compose` non ?

> `docker compose` peut construire une image via `build:` directement sur l'hôte local. `docker stack deploy` ignore `build:` et orchestre un cluster potentiellement multi-nœuds : chaque nœud doit pouvoir disposer de la même image. Une registry accessible au cluster permet sa distribution (`localhost:5000` pour notre Swarm local ou GHCR).

**Q4.** Les Docker secrets n'existent qu'en mode Swarm. Où se trouve le secret dans le conteneur, et en quoi est-ce mieux qu'une variable d'environnement ?

> Swarm monte les secrets sous forme de fichiers en mémoire dans `/run/secrets/<nom_du_secret>` sur Linux. Contrairement aux variables d'environnement, leurs valeurs ne sont pas directement exposées par `docker inspect` ou `/proc/<pid>/environ`, ni héritées automatiquement par les processus enfants. L'application doit néanmoins éviter de les journaliser.

## 4. Rôle CI & Ops — @Vincent-pix

**Q1.** Pourquoi scanner l'image **avant** de la pousser sur GHCR, et pas après ?

> Le scan Trivy détecte les vulnérabilités des images Docker avant leur publication. Une vulnérabilité critique corrigible provoque l'échec du pipeline grâce au paramètre `exit-code: 1`. Cela évite de publier une image qui ne respecte pas notre politique de sécurité sur GHCR.

**Q2.** Pourquoi la protection de `main` exige-t-elle le job `ci-ok` plutôt que directement `e2e` ? (Indice : que vaut un job *sauté* pour GitHub ?)

> GitHub peut considérer un job sauté (`skipped`) comme réussi pour la protection de branche. Le job `ci-ok` centralise les résultats des étapes obligatoires du pipeline et vérifie leur réussite effective. Il évite ainsi de valider une PR lorsque des vérifications essentielles ont échoué ou ont été sautées.

**Q3.** Pourquoi Prometheus utilise-t-il `tasks.api` en Swarm et pas `api` ?

> Le nom DNS `api` peut renvoyer vers une adresse IP virtuelle qui répartit les requêtes entre les replicas. `tasks.api` permet de découvrir directement chaque replica et de collecter ses métriques individuellement. Nous avons vérifié que les deux instances API et les deux instances Worker étaient à l'état `UP`.

**Q4.** Collez une capture (ou la requête PromQL) du panel Grafana le plus utile pendant `./scripts/load.sh`, et expliquez ce qu'il montre.

> Le test de charge sous Swarm a généré 200 uploads avec 8 requêtes en parallèle, tous acceptés avec un code HTTP `202`. Les panels individuels des Workers montrent une répartition équilibrée, avec environ 0,33 opération par seconde chacun sur la capture. Le p95 était d'environ 210 ms en fin de capture.

```bash
./scripts/load.sh 200 8
```

![Test de charge Grafana sous Swarm](docs/images/grafana-swarm.png)

## 5. Questions d'équipe

**E1.** Décrivez le rolling update de l'API (version affichée par `/healthz` avant/après) et le rollback sur l'image cassée : commandes, durée, y a-t-il eu une coupure ?

> Dans le Codespace Swarm, l’API a été mise à jour avec `docker service update --image localhost:5000/pipeline-api:1.1.0 pipeline_api`. Les deux tâches API ont convergé sur `1.1.0` et `curl -fsS http://localhost:8000/healthz` a ensuite répondu 200 avec status ok et version 1.1.0.
> Pour le rollback, `docker service update --args false pipeline_api` a provoqué le rollback automatique après l’échec des nouvelles tâches. Le service a convergé, l’API est restée en 1.1.0 et la stack affichait API 2/2 et Worker 2/2 ; le test E2E a réussi. La sonde continue pendant la mise à jour n’ayant pas été conservée, on ne peut pas conclure sur l’absence de toute coupure ni donner une durée mesurée.

**E2.** Quelle modification du contrat (`docs/CONTRAT.md`) avez-vous dû négocier entre rôles ? Lien vers l'issue ou la PR.

> Nous avons rétabli la ligne de validation du contrat d'interface afin de formaliser l'accord des quatre rôles sur les interfaces communes. Cette modification est documentée dans l'[issue #26](https://github.com/Vincent-pix/ATELIER_PIPELINE_EVENEMENTIEL/issues/26) et la [PR #27](https://github.com/Vincent-pix/ATELIER_PIPELINE_EVENEMENTIEL/pull/27). Une éventuelle négociation technique reste à préciser par l'équipe.

**E3.** Quelle review vous a fait trouver un vrai problème ? Lien vers le commentaire.

> Lors de la review de la PR #25, diyamaisuria a identifié que l'image Docker de l'API pesait 256 Mo, dépassant le seuil de 200 Mo. La review a également signalé les échecs des checks Worker et `ci-ok`. La PR #25 a été remplacée par la #28.
> [Commentaire de review](https://github.com/Vincent-pix/ATELIER_PIPELINE_EVENEMENTIEL/pull/25#issuecomment-7729637762).

**E4.** Si vous deviez passer de 1 à 3 nœuds Swarm, que faudrait-il changer (registry, volumes, Floci…) ?

> La registry locale `localhost:5000` devrait être remplacée par une registry accessible depuis tous les nœuds, comme GHCR. Les volumes locaux nécessiteraient un stockage partagé ou des contraintes de placement. Floci devrait conserver ses données persistantes et rester accessible via les réseaux overlay. Trois managers permettraient de maintenir le quorum en cas de panne d'un nœud.

## 6. Post-mortem d'incident (séquence 4)

| | |
|---|---|
| Issue | #… |
| PR de correction | #… |
| Détecté à / résolu à | … / … |

**Résumé** (2 lignes, compréhensible par un non-technicien) :

> …

**Chronologie** :

| Heure | Événement |
|---|---|
| | |

**Cause racine** (les « 5 pourquoi ») :

> …

**Ce qui a bien marché / ce qui a mal marché** :

> …

**Actions pour que ça ne se reproduise pas** (avec un responsable chacune) :

- [ ] …
