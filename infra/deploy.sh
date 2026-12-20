#!/usr/bin/env bash
# Build the Lambda image, push to ECR, deploy the stack, upload the site.
# Needs: AWS credentials, OPENAQ_API_KEY in the environment, Docker running.
set -euo pipefail
cd "$(dirname "$0")/.."
REGION=${AWS_DEFAULT_REGION:-ap-south-1}
STACK=${STACK:-saans}
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
REPO=saans
REG="$ACCOUNT.dkr.ecr.$REGION.amazonaws.com"
TAG=$(date +%Y%m%d%H%M%S)

aws ecr describe-repositories --repository-names $REPO --region $REGION >/dev/null 2>&1 || \
  aws ecr create-repository --repository-name $REPO --region $REGION >/dev/null
aws ecr get-login-password --region $REGION | docker login --username AWS --password-stdin $REG
if [ -n "${IMAGE_TAG:-}" ]; then TAG=$IMAGE_TAG; else
  docker build --platform linux/amd64 --provenance=false -t $REG/$REPO:$TAG backend
  docker push $REG/$REPO:$TAG
fi

# HTTPS site on Amplify Hosting (works on accounts where CloudFront is not enabled yet).
APP=$(aws amplify list-apps --region $REGION --query "apps[?name=='$STACK'].appId | [0]" --output text)
if [ "$APP" = "None" ]; then
  APP=$(aws amplify create-app --name $STACK --platform WEB --region $REGION --query app.appId --output text)
  aws amplify create-branch --app-id $APP --branch-name main --stage PRODUCTION --region $REGION >/dev/null
fi
PUBLIC_URL="https://main.$APP.amplifyapp.com"

aws cloudformation deploy --region $REGION --stack-name $STACK --template-file infra/template.yaml \
  --capabilities CAPABILITY_IAM CAPABILITY_AUTO_EXPAND --no-fail-on-empty-changeset \
  --parameter-overrides ImageUri=$REG/$REPO:$TAG OpenAQKey="$OPENAQ_API_KEY" EnableCdn=${ENABLE_CDN:-false} PublicUrl="$PUBLIC_URL"

out() { aws cloudformation describe-stacks --region $REGION --stack-name $STACK --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text; }
SITE_BUCKET=$(out SiteBucketName); DIST=$(out DistributionId); URL=$(out SiteUrl)
API=$(out ApiBase); AGENT=$(out AgentUrl)

# Set ENABLE_AGENT=true once Amazon Bedrock access is granted; without it the chat tab stays hidden.
[ "${ENABLE_AGENT:-false}" = "true" ] || AGENT=""

# Map tiles: a browser key that can only fetch Amazon Location map tiles, and only from this site.
MAP_KEY_NAME=$STACK-web-map
aws location describe-key --key-name $MAP_KEY_NAME --region $REGION >/dev/null 2>&1 || \
  aws location create-key --key-name $MAP_KEY_NAME --no-expiry --region $REGION --restrictions \
    "AllowActions=geo-maps:GetTile,AllowResources=arn:aws:geo-maps:$REGION::provider/default,AllowReferers=$PUBLIC_URL/*,http://localhost:5173/*" >/dev/null
MAP_KEY=$(aws location describe-key --key-name $MAP_KEY_NAME --region $REGION --query Key --output text | tr -d '\r')

(cd frontend && npm run build)
echo "window.SAANS={api:'$API',agent:'$AGENT',region:'$REGION',mapKey:'$MAP_KEY'}" > frontend/dist/config.js
aws s3 sync frontend/dist s3://$SITE_BUCKET --delete --region $REGION
[ "$DIST" = "none" ] || aws cloudfront create-invalidation --distribution-id $DIST --paths "/*" >/dev/null

ZIP=frontend/site.zip
(cd frontend && python -c "import shutil; shutil.make_archive('site', 'zip', 'dist')")
read -r JOB UPLOAD < <(aws amplify create-deployment --app-id $APP --branch-name main --region $REGION --query '[jobId,zipUploadUrl]' --output text | tr -d '\r')
curl -sf -T $ZIP -H "Content-Type: application/zip" "$UPLOAD"
rm $ZIP
aws amplify start-deployment --app-id $APP --branch-name main --job-id $JOB --region $REGION >/dev/null
echo "Live at $PUBLIC_URL"
