# Lab Queue Service (Part 2)

## Run tests

```bash
cd part2
python -m pip install -r requirements-dev.txt
pytest
```

## Run with Docker Compose (3 replicas behind Nginx)

1. Copy `.env.example` to `.env`:

```bash
cd part2
cp .env.example .env
```

2. Start 3 app instances and the Nginx reverse proxy:

```bash
docker compose up -d --build --scale app=3 --no-deps app
docker compose up -d proxy
```
