# One-shot: pushes the lab's images and artifacts into the registry.
FROM pipelyn/base:dev
COPY services/seed/ /seed/
COPY services/api/app/ /seed/content/api/app/
COPY services/agent/agent/ /seed/content/agent/agent/
COPY services/engine/engine/ /seed/content/agent/engine/
USER app
WORKDIR /seed
CMD ["python", "/seed/seed_registry.py"]
