import sys
from datetime import datetime

from google.api_core.exceptions import Conflict, Forbidden
from google.cloud import storage

PROJECT_ID = "morelgaultier20261216"
LOCATION = "europe-west9"
maintenant = datetime.now()
BUCKET_NAME = f"ci-enzo-{maintenant:%Y-%m-%d-%H-%M}"

client = storage.Client(project=PROJECT_ID)

try:
    new_bucket = client.create_bucket(BUCKET_NAME, location=LOCATION)
    print(f"Bucket créé : {new_bucket.name} ({new_bucket.location})")
except Conflict:
    print(f"Le nom de bucket '{BUCKET_NAME}' existe déjà.")
except Forbidden as e:
    print(f"Droits insuffisants : {e.message}")
    sys.exit(1)
