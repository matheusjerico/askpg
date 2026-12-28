#!/usr/bin/env bash
# NOT RUN by the author of this guide. Read it, then paste it block by block.
# Needs: gcloud signed in, billing on, cloud-sql-proxy and psql installed, .dev/ keys made.
set -euo pipefail
export PROJECT=${PROJECT:?set PROJECT to a NEW project made for this exercise}
export REGION=us-central1 SQL=askpg-db SERVICE=askpg-docs
export GOOGLE_CLOUD_PROJECT=$PROJECT ASKPG_BACKEND=google
export GOOGLE_CLOUD_LOCATION=global GOOGLE_GENAI_USE_VERTEXAI=TRUE   # ADK reads these to find Gemini
gcloud auth application-default login      # lets Python on your laptop call Vertex AI
gcloud config set project "$PROJECT"
NUMBER=$(gcloud projects describe "$PROJECT" --format='value(projectNumber)')
URL=https://$SERVICE-$NUMBER.$REGION.run.app
SA=askpg-server@$PROJECT.iam.gserviceaccount.com

# 1. APIs, and one identity for the service with only the roles it uses
gcloud services enable run.googleapis.com sqladmin.googleapis.com secretmanager.googleapis.com \
  cloudbuild.googleapis.com artifactregistry.googleapis.com aiplatform.googleapis.com discoveryengine.googleapis.com
gcloud iam service-accounts create askpg-server
for ROLE in cloudsql.client aiplatform.user discoveryengine.viewer serviceusage.serviceUsageConsumer; do
  gcloud projects add-iam-policy-binding "$PROJECT" --member="serviceAccount:$SA" --role="roles/$ROLE" --condition=None
done
# Deploying from source builds the image with the project's default compute account
gcloud projects add-iam-policy-binding "$PROJECT" --condition=None \
  --member="serviceAccount:$NUMBER-compute@developer.gserviceaccount.com" --role=roles/run.builder

# 2. The database. This is the part that costs money while it sits idle.
# The passwords travel in a file, in the environment or through a pipe. Anyone on the machine can read an argument.
OWNER_PASSWORD=$(openssl rand -hex 24) SERVER_PASSWORD=$(openssl rand -hex 24)
gcloud sql instances create $SQL --database-version=POSTGRES_17 --edition=enterprise \
  --tier=db-f1-micro --region=$REGION --storage-size=10 --flags-file=<(printf -- '--root-password: "%s"\n' "$OWNER_PASSWORD")
gcloud sql databases create askpg --instance=$SQL
cloud-sql-proxy --port 5434 "$PROJECT:$REGION:$SQL" & PROXY=$!
sleep 5
export PGPASSWORD=$OWNER_PASSWORD ASKPG_DSN=postgresql://postgres@localhost:5434/askpg
psql "$ASKPG_DSN" -f schema.sql
{ printf "\\set server_password '%s'\n" "$SERVER_PASSWORD"; cat roles.sql; } | psql "$ASKPG_DSN" -v ON_ERROR_STOP=1
python -m askpg.ingest                     # gemini-embedding-2, about $0.20
python -m evals.retrieval                  # measure again: these are different models
kill $PROXY
unset PGPASSWORD

# 3. Secrets: the database login, and the PUBLIC half of the signing key
printf 'postgresql://askpg_server:%s@/askpg?host=/cloudsql/%s:%s:%s' "$SERVER_PASSWORD" "$PROJECT" "$REGION" "$SQL" |
  gcloud secrets create askpg-dsn --data-file=-
gcloud secrets create askpg-jwks --data-file=.dev/jwks.json
for SECRET in askpg-dsn askpg-jwks; do
  gcloud secrets add-iam-policy-binding $SECRET --member="serviceAccount:$SA" --role=roles/secretmanager.secretAccessor
done

# 4. The service. Cloud Run checks who you are; the server checks what you may do.
gcloud run deploy $SERVICE --source=. --region=$REGION --service-account="$SA" --no-allow-unauthenticated \
  --max-instances=2 --concurrency=8 --add-cloudsql-instances="$PROJECT:$REGION:$SQL" \
  --set-secrets="ASKPG_DSN=askpg-dsn:1,/keys/jwks.json=askpg-jwks:1" \
  --set-env-vars="ASKPG_BACKEND=google,GOOGLE_CLOUD_PROJECT=$PROJECT,ASKPG_JWKS=/keys/jwks.json,ASKPG_RESOURCE=$URL/mcp"
gcloud run services add-iam-policy-binding $SERVICE --region=$REGION \
  --member="user:$(gcloud config get-value account)" --role=roles/run.invoker
echo "ASKPG_RESOURCE=$URL/mcp"
