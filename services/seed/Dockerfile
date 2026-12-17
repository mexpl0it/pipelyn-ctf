# One-shot: pushes the lab's images and artifacts into the registry.
FROM pipelyn/base:dev
COPY services/seed/ /seed/
COPY services/api/app/ /seed/content/api/app/
USER app
WORKDIR /seed
CMD ["python", "/seed/seed_registry.py"]
