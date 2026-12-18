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

aws cloudformation deploy --region $REGION --stack-name $STACK --template-file infra/template.yaml \
  --capabilities CAPABILITY_IAM CAPABILITY_AUTO_EXPAND --no-fail-on-empty-changeset \
  --parameter-overrides ImageUri=$REG/$REPO:$TAG OpenAQKey="$OPENAQ_API_KEY" EnableCdn=${ENABLE_CDN:-true}

out() { aws cloudformation describe-stacks --region $REGION --stack-name $STACK --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text; }
SITE_BUCKET=$(out SiteBucketName); DIST=$(out DistributionId); URL=$(out SiteUrl)
API=$(out ApiBase); AGENT=$(out AgentUrl)

(cd frontend && npm run build)
echo "window.SAANS={api:'$API',agent:'$AGENT'}" > frontend/dist/config.js
aws s3 sync frontend/dist s3://$SITE_BUCKET --delete --region $REGION
[ "$DIST" != "none" ] && aws cloudfront create-invalidation --distribution-id $DIST --paths "/*" >/dev/null
echo "Live at $URL"
