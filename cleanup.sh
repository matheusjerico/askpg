#!/usr/bin/env bash
# NOT RUN by the author of this guide. Deletes what deploy.sh made. There is no undo.
set -euo pipefail
: "${PROJECT:?set PROJECT}"
REGION=us-central1
gcloud run services delete askpg-docs --region=$REGION --project="$PROJECT"
gcloud sql instances delete askpg-db --project="$PROJECT"
gcloud secrets delete askpg-dsn --project="$PROJECT"
gcloud secrets delete askpg-jwks --project="$PROJECT"
gcloud artifacts repositories delete cloud-run-source-deploy --location=$REGION --project="$PROJECT"
gcloud iam service-accounts delete "askpg-server@$PROJECT.iam.gserviceaccount.com" --project="$PROJECT"
# If the project exists only for this exercise, this one line replaces all of the above:
#   gcloud projects delete "$PROJECT"
