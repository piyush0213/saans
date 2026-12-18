# One image, four Lambda functions (ingest, api, agent, alerts); the handler is chosen per function.
FROM public.ecr.aws/lambda/python:3.12
RUN dnf install -y libgomp && dnf clean all
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY saans ${LAMBDA_TASK_ROOT}/saans
COPY handlers ${LAMBDA_TASK_ROOT}/handlers
COPY model ${LAMBDA_TASK_ROOT}/model
ENV MODEL_DIR=${LAMBDA_TASK_ROOT}/model
CMD ["handlers.api.handler"]
