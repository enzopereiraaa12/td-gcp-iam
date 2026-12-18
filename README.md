# TD GCP & IAM — Comptes de service, clés, SA attaché et impersonation

UPJV / EiJV — Enzo Pereira, en binôme avec Gaultier Morel.

## Objectif

Un nouveau contributeur doit lancer un script Python qui crée un bucket.
On compare trois façons de lui donner les droits :

1. une clé JSON de compte de service (méthode déconseillée) ;
2. un compte de service attaché à la VM ;
3. l'impersonation, pour le développement en local.

## Environnement

- Projet GCP : `pereiraenzo20261216`
- Projet du binôme : `morelgaultier20261216`
- Région : `europe-west9`
- Outils : WSL (Ubuntu 20.04), Docker, conteneur `google-cloud-cli`

## Le script

`create_bucket.py` crée un bucket dans le projet du binôme.

```python
from datetime import datetime

from google.api_core.exceptions import Conflict, Forbidden
from google.cloud import storage

PROJECT_ID = "morelgaultier20261216"
LOCATION = "europe-west9"
maintenant = datetime.now()
BUCKET_NAME = f"enzo-{maintenant:%Y-%m-%d-%H-%M}"

client = storage.Client(project=PROJECT_ID)

try:
    new_bucket = client.create_bucket(BUCKET_NAME, location=LOCATION)
    print(f"Bucket créé : {new_bucket.name} ({new_bucket.location})")
except Conflict:
    print(f"Le nom de bucket '{BUCKET_NAME}' existe déjà.")
except Forbidden as e:
    print(f"Droits insuffisants : {e.message}")
```

Le script ne parle jamais de clé.
C'est la librairie qui cherche les droits toute seule.

---

## 1. Compte de service et Policy Binding

Chacun crée un compte de service dans son projet.

```bash
gcloud iam service-accounts create extern-script-buckets \
  --display-name="EIJV script bucket" \
  --description="Permet la manipulation des buckets"
```

Chacun crée un rôle minimal dans son projet.
Il ne permet que de créer un bucket et de le consulter.

```bash
gcloud iam roles create bucketCreator \
  --project=pereiraenzo20261216 \
  --title="Bucket Creator" \
  --permissions=storage.buckets.create,storage.buckets.get \
  --stage=GA
```

Puis chacun donne ce rôle au compte de service de l'autre.

```bash
gcloud projects add-iam-policy-binding pereiraenzo20261216 \
  --member="serviceAccount:extern-script-buckets@morelgaultier20261216.iam.gserviceaccount.com" \
  --role="projects/pereiraenzo20261216/roles/bucketCreator" \
  --condition=None
```

À retenir :

- On donne les droits au compte de service, pas à la personne.
- Mon compte perso n'a aucun accès au projet du binôme (erreur 403).
- Le rôle `roles/storage.admin` donnait trop de droits. On a fait un rôle sur mesure.

---

## 2. Méthode avec clé JSON (déconseillée)

Création de la clé :

```bash
gcloud iam service-accounts keys create sa-key.json \
  --iam-account=extern-script-buckets@pereiraenzo20261216.iam.gserviceaccount.com
```

Lancement sur la VM :

```bash
export GOOGLE_APPLICATION_CREDENTIALS=~/sa-key.json
~/venv/bin/python create_bucket.py
# Bucket créé : enzo-2026-12-16-14-23 (EUROPE-WEST9)
```

Pourquoi c'est déconseillé :

- La clé est un fichier secret. Il peut fuiter.
- La clé n'expire jamais (`EXPIRES_AT 9999-12-31`).

---

## 3. Compte de service attaché à la VM

On attache le compte de service à la VM. La VM doit être arrêtée.

```bash
gcloud compute instances stop vm-enzo-bucket --zone=europe-west9-a

gcloud compute instances set-service-account vm-enzo-bucket \
  --zone=europe-west9-a \
  --service-account=extern-script-buckets@pereiraenzo20261216.iam.gserviceaccount.com \
  --scopes=cloud-platform

gcloud compute instances start vm-enzo-bucket --zone=europe-west9-a
```

On supprime toutes les clés.

```bash
gcloud iam service-accounts keys delete <KEY_ID> \
  --iam-account=extern-script-buckets@pereiraenzo20261216.iam.gserviceaccount.com
# Listed 0 items.
```

Test avec l'ancienne clé : refusé.

```text
google.auth.exceptions.RefreshError: ('invalid_grant: Invalid JWT Signature.', ...)
```

Test sans clé : ça marche.

```bash
unset GOOGLE_APPLICATION_CREDENTIALS
curl -s -H "Metadata-Flavor: Google" \
  http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/email
# extern-script-buckets@pereiraenzo20261216.iam.gserviceaccount.com

~/venv/bin/python create_bucket.py
# Bucket créé : enzo-2026-12-18-12-56 (EUROPE-WEST9)
```

À retenir :

- La VM demande un jeton temporaire au serveur de métadonnées.
- Plus aucun fichier secret à protéger.

---

## 4. Impersonation (développement en local)

But : lancer le script sur mon PC, sans clé.
Mon compte perso endosse le compte de service pendant un temps limité.

### Droit nécessaire

Je me donne `serviceAccountTokenCreator` sur ce compte de service uniquement.
Pas sur tout le projet.

```bash
gcloud services enable iamcredentials.googleapis.com

gcloud iam service-accounts add-iam-policy-binding \
  extern-script-buckets@pereiraenzo20261216.iam.gserviceaccount.com \
  --member="user:<mon-compte>" \
  --role="roles/iam.serviceAccountTokenCreator"
```

### Conteneur gcloud : créer l'ADC

```bash
docker volume create gcp-adc
docker run --rm -ti -v gcp-adc:/ADC -e CLOUDSDK_CONFIG="/ADC" \
  gcr.io/google.com/cloudsdktool/google-cloud-cli /bin/bash

# dans le conteneur
gcloud auth application-default login \
  --impersonate-service-account=extern-script-buckets@pereiraenzo20261216.iam.gserviceaccount.com
chown 1000 /ADC/application_default_credentials.json
```

### Conteneur Python : lancer le script

`Dockerfile` :

```dockerfile
FROM python:3.12-slim
RUN pip install --upgrade pip
RUN pip install --no-cache-dir google-cloud-storage
```

```bash
docker build -t python/gcp .
docker run --rm -ti -v "$(pwd)":/src -w /src -v gcp-adc:/ADC -u 1000 python/gcp /bin/bash

# dans le conteneur
export GOOGLE_APPLICATION_CREDENTIALS=/ADC/application_default_credentials.json
python3 create_bucket.py
```

### Résultat

![Script lancé avec impersonation](images/capture-preuve.webp)

Ce qu'on voit :

- `authorized_user` : c'est mon compte perso, l'identité de départ.
- `impersonated_service_account` : c'est le compte de service endossé.
- Identité utilisée : `extern-script-buckets@pereiraenzo20261216.iam.gserviceaccount.com`.
- Le bucket `enzo-2026-12-18-13-19` est créé, sans aucune clé de compte de service.

---

## Bilan

- **Clé JSON** : fichier secret, n'expire jamais. À éviter.
- **Compte de service attaché** : jetons temporaires automatiques. Idéal en production.
- **Impersonation** : jetons temporaires, droits vérifiés à chaque fois. Idéal en développement.

Règle d'or : ne jamais donner `serviceAccountUser` ou `serviceAccountTokenCreator`
sur tout un projet. Toujours sur le compte de service visé.

## Nettoyage prévu après correction

```bash
gcloud compute instances delete vm-enzo-bucket --zone=europe-west9-a
gcloud storage buckets delete gs://<bucket-du-binome>
gcloud iam service-accounts remove-iam-policy-binding \
  extern-script-buckets@pereiraenzo20261216.iam.gserviceaccount.com \
  --member="user:<mon-compte>" \
  --role="roles/iam.serviceAccountTokenCreator"
docker volume rm gcp-adc
```
