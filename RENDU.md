# 📝 Rendu de l'équipe

> Chaque section est rédigée par le(s) titulaire(s) du rôle, **dans une PR relue par un autre
> membre**. Réponses courtes et précises : 3 à 6 lignes, avec une commande ou un extrait de
> code quand c'est utile. Le post-mortem est rédigé ensemble.

**Équipe** : … · **Dépôt** : … · **Release** : `v1.0.0`

---

## 1. Rôle API — @diyamaisuria

**Q1.** Pourquoi POST /upload renvoie-t-il 202 Accepted et pas 200 OK ? Que doit faire le client ensuite ?

> 202 confirme que le dépôt a été accepté et mis en file, mais que son traitement asynchrone n'est pas terminé. La réponse fournit un job_id ; le client appelle GET /status/<job_id> à intervalles raisonnables jusqu'à DONE ou FAILED. 200 conviendrait à une opération déjà terminée.

**Q2.** Dans quel ordre l'API écrit-elle dans S3, DynamoDB et SQS ? Que se passerait-il si elle envoyait le message SQS avant d'écrire PENDING ?

> L'API écrit d'abord l'objet dans S3, crée ensuite l'entrée DynamoDB en PENDING, puis publie le message dans SQS. Si SQS partait avant l'écriture PENDING, un worker pourrait terminer et écrire DONE avant que l'API n'écrive PENDING : cette dernière écriture pourrait alors écraser l'état final.

**Q3.** Comment l'API obtient-elle ses identifiants AWS en Compose, puis en Swarm ? Pourquoi garder un repli sur les variables d'environnement ?

> En Compose, l'API reçoit AWS_ACCESS_KEY_ID et AWS_SECRET_ACCESS_KEY dans son environnement (identifiants locaux factices pour Floci). En Swarm, les secrets Docker sont montés en fichiers sous /run/secrets/aws_access_key_id et /run/secrets/aws_secret_access_key, que read_secret() lit en priorité. Le repli vers l'environnement permet de garder le lancement local et les tests simples lorsqu'aucun fichier secret n'est monté.

**Q4.** Comparez docker history avant/après le multi-stage. Qu'est-ce qui a disparu de l'image finale, et pourquoi la taille ne baisse-t-elle pas autant qu'espéré ?

> Avant, pip install -r requirements.txt s'exécutait dans l'unique image runtime. Après, l'installation est confinée au stage builder ; l'image finale ne copie que /opt/venv et app.py, donc les éléments de construction et leurs couches ne sont pas livrés. La baisse reste limitée car l'image finale conserve Python, sa base système et toutes les dépendances nécessaires à l'exécution dans le venv.

## 2. Rôle Worker — @…

**Q1.** Que se passe-t-il si le worker plante **entre** `receive_message` et `delete_message` ? Le fichier est-il perdu ? Peut-il être traité deux fois ?

> …

**Q2.** Quelle différence faites-vous entre une erreur « définitive » (→ `FAILED`) et une erreur « passagère » (→ retry puis DLQ) ? Donnez un exemple de chaque.

> …

**Q3.** Pourquoi un long polling (`WaitTimeSeconds=10`) plutôt qu'une boucle `receive_message` + `sleep(1)` ?

> …

**Q4.** Avec 2 replicas du worker en Swarm, comment SQS évite-t-il qu'un même message soit traité par les deux en même temps ? Montrez-le avec une requête PromQL.

> …

## 3. Rôle Plateforme — @…

**Q1.** Pourquoi le worker n'est-il **pas** sur le réseau `front` ? Quel risque concret cela évite-t-il ?

> …

**Q2.** Named volume ou bind mount : lequel avez-vous utilisé pour quoi, et pourquoi ?

> …

**Q3.** Pourquoi `docker stack deploy` a-t-il besoin d'une registry, alors que `docker compose` non ?

> …

**Q4.** Les Docker secrets n'existent qu'en mode Swarm. Où se trouve le secret dans le conteneur, et en quoi est-ce mieux qu'une variable d'environnement ?

> …

## 4. Rôle CI & Ops — @…

**Q1.** Pourquoi scanner l'image **avant** de la pousser sur GHCR, et pas après ?

> …

**Q2.** Pourquoi la protection de `main` exige-t-elle le job `ci-ok` plutôt que directement `e2e` ? (Indice : que vaut un job *sauté* pour GitHub ?)

> …

**Q3.** Pourquoi Prometheus utilise-t-il `tasks.api` en Swarm et pas `api` ?

> …

**Q4.** Collez une capture (ou la requête PromQL) du panel Grafana le plus utile pendant `./scripts/load.sh`, et expliquez ce qu'il montre.

> …

## 5. Questions d'équipe

**E1.** Décrivez le rolling update de l'API (version affichée par `/healthz` avant/après) et le rollback sur l'image cassée : commandes, durée, y a-t-il eu une coupure ?

> Dans le Codespace Swarm, l’API a été mise à jour avec docker service update --image localhost:5000/pipeline-api:1.1.0 pipeline_api. Les deux tâches API ont convergé sur 1.1.0 et curl -fsS http://localhost:8000/healthz a ensuite répondu 200 avec status ok et version 1.1.0.
> Pour le rollback, docker service update --args false pipeline_api a provoqué le rollback automatique après l’échec des nouvelles tâches. Le service a convergé, l’API est restée en 1.1.0 et la stack affichait API 2/2 et Worker 2/2 ; le test E2E a réussi. La sonde continue pendant la mise à jour n’ayant pas été conservée, on ne peut pas conclure sur l’absence de toute coupure ni donner une durée mesurée.

**E2.** Quelle modification du contrat (`docs/CONTRAT.md`) avez-vous dû négocier entre rôles ? Lien vers l'issue ou la PR.

> …

**E3.** Quelle review vous a fait trouver un vrai problème ? Lien vers le commentaire.

> …

**E4.** Si vous deviez passer de 1 à 3 nœuds Swarm, que faudrait-il changer (registry, volumes, Floci…) ?

> …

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
