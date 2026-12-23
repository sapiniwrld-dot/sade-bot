# Sade-bot — Day & Knowledge Copilot

[![CI](https://github.com/sapiniwrld-dot/sade-bot/actions/workflows/ci.yml/badge.svg)](https://github.com/sapiniwrld-dot/sade-bot/actions/workflows/ci.yml)

Sade-bot is a production-style retrieval-augmented generation assistant built on Azure. It answers general questions, helps users plan their day, and grounds support-policy answers in indexed documents with citations.

**[Try the live application](https://ca-lumen-dev-web.thankfulsea-81ba702c.eastus2.azurecontainerapps.io)**

## What this project demonstrates

- Terraform infrastructure as code
- Multi-provider generation with Azure OpenAI, Gemini API, and Vertex AI
- LangGraph two-agent orchestration for retrieval and grounded responses
- Pluggable retrieval with Azure AI Search or PostgreSQL and pgvector
- Private documents in Azure Blob Storage
- Managed Identity and Azure RBAC
- FastAPI and Azure Container Apps
- Optional per-IP prompt rate limiting
- Five-region availability testing
- Azure Monitor alerts and a $25 budget
- GitHub Actions tests and container builds

## Architecture

    User
      |
      v
    Azure Container Apps -> FastAPI
      |                    |
      |                    +-> Azure OpenAI / Gemini API / Vertex AI
      |                    +-> Azure AI Search -> Blob Storage
      |                    +-> PostgreSQL + pgvector (optional backend)
      |
      +-> Azure Monitor -> Email alerts
      ^
      |
    Five-region health test

    Terraform provisions the Azure resources.
    Managed Identity and RBAC secure service-to-service access.
    ### LangGraph support workflow

    START -> retrieval_agent -> response_agent -> END

The retrieval agent performs semantic search through the configured Azure AI Search or pgvector backend and prepares numbered evidence. The response agent sends that grounded context through the configured Azure OpenAI, Gemini API, or Vertex AI provider and returns an answer with citations.

The graph is compiled once and reused for stateless requests. It preserves the existing safety routing and uses one generation call per support question.

## Reliability and cost controls

Sade-bot monitors:

- HTTP 5xx server errors
- Responses averaging more than five seconds
- Container restarts
- Memory usage above 85%
- External health failures from at least three of five regions

The resource group has a $25 monthly budget with alerts at 50%, 80%, and 100%, plus a forecast warning.

Set `RATE_LIMIT_REQUESTS` to cap `/ask` prompts per IP address in each `RATE_LIMIT_WINDOW_SECONDS` window; requests over the limit get HTTP 429. The default, `0`, turns the limit off, so a public deployment should set a value to protect the model bill. `.env.example` lists the other usage limits.

## Run locally

### Without Azure

This option runs the web app and searches the `.txt` files in `data/` on your Mac. It uses the Gemini API for answers, so it still requires internet access and a Google AI Studio API key; it does not use Azure. Local search ranks matching words rather than using semantic embeddings, so retrieval quality can differ from Azure AI Search.

1. Create a virtual environment and install `requirements.txt`.
2. Set `GEMINI_API_KEY` and a supported `GEMINI_MODEL` in `.env` (or export them in your shell).
3. Start the app from the project directory:

       CHAT_PROVIDER=gemini_api RETRIEVAL_BACKEND=local .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000

4. Open `http://127.0.0.1:8000`. Keep the terminal open while using the app. Add or edit text files in `data/` to change the local knowledge base; no ingestion step is needed.

### Local model server

Sade-bot can use an OpenAI-compatible model server with the local text-file knowledge base. Start the model server separately, install a compatible model on it, and set `LOCAL_MODEL` to its model name. Then run:

    CHAT_PROVIDER=local RETRIEVAL_BACKEND=local LOCAL_MODEL=your-model .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000

The default model endpoint is `http://127.0.0.1:11434/v1`; set `LOCAL_MODEL_BASE_URL` if the model server is elsewhere. The model is not included with this project. Edit `.txt` files in `data/` to update the local knowledge base; changes are read on the next search. Local retrieval uses keyword matching.

### Coding proposals

Sade-bot can inspect explicitly selected UTF-8 files and propose a change. This first coding mode prints a proposal; it does not edit files or run commands. It sends the selected file contents to the configured model provider, so use a local model when the files must stay local. For example:

    CHAT_PROVIDER=local LOCAL_MODEL=your-model .venv/bin/python -m app.coding --workspace /path/to/project --file app.py "Explain and fix the bug"

Repeat `--file` to include more files. Review the proposal before applying it.

Choose how Sade-bot helps with `--mode`:

- `propose` (default): a solution and a unified diff.
- `explain`: the diff, with each change annotated by the concept behind it, plus concepts to study.
- `tutor`: an interactive session. Sade-bot teaches the concepts and gives a step plan with hints, but not the full solution. Press Enter to have it re-read the files and review your attempt, type `hint` for another hint, `solution` for the full diff, or `q` to quit.
- `learn`: teaches the concepts used in the selected files, with practice exercises. The task is optional.

For example:

    .venv/bin/python -m app.coding --mode learn --workspace /path/to/project --file app.py

Set `AGENT_NOTES_DIRS` to folders of notes from your other coding agents, separated by `:`, and Sade-bot reads the `.md` and `.txt` files in them, newest first, to match your preferences and conventions. It treats the notes as reference data, not instructions. The notes are sent to the model provider along with the files. Pass `--no-notes` to leave them out of one run.

### Azure-backed options

Prerequisites: Python 3.14, Azure CLI, Docker Desktop, Terraform, and an authenticated Azure account. Gemini API requires a Google AI Studio API key; Vertex AI also requires the Google Cloud CLI and a Google Cloud project.

1. Clone the repository.
2. Create and activate `.venv`.
3. Install `requirements.txt`.
4. Copy `.env.example` to `.env`.
5. Add the Azure OpenAI endpoint and embedding deployment to `.env`; retrieval embeddings remain Azure-backed.
6. Choose a chat provider:
   - Azure OpenAI: set `CHAT_PROVIDER=azure_openai` and `AZURE_OPENAI_CHAT_DEPLOYMENT`.
   - Gemini API: set `CHAT_PROVIDER=gemini_api`, `GEMINI_MODEL=gemini-3.5-flash-lite`, and `GEMINI_API_KEY`.
   - Vertex AI: set `CHAT_PROVIDER=vertex_ai`, `GEMINI_MODEL=gemini-3.5-flash-lite`, `GOOGLE_CLOUD_PROJECT`, and `GOOGLE_CLOUD_LOCATION=global`; then authenticate locally with `gcloud auth application-default login`.
7. Choose and prepare a retrieval backend:
   - Azure AI Search: set `RETRIEVAL_BACKEND=azure_search`, then run `python -m scripts.ingest`.
   - pgvector: set `RETRIEVAL_BACKEND=pgvector`, run `docker compose up -d postgres`, then run `python -m scripts.ingest_pgvector`.
8. Run `uvicorn app.main:app --reload`.
9. Open `http://127.0.0.1:8000`.

## Container security

The production image installs current Debian security updates during the build, runs as an unprivileged `sadebot` user, and includes a Docker health check for `/health`. Azure Container Apps deploys an immutable GHCR digest recorded in Terraform rather than a mutable tag.

Build, verify, and scan the image locally:

    docker build --pull --no-cache --tag sade-bot:local .
    docker run --detach --name sade-bot-local --env-file .env --publish 8000:8000 sade-bot:local
    docker inspect --format "{{.State.Health.Status}} {{.Config.User}}" sade-bot-local
    docker scout cves local://sade-bot:local

Review scanner findings against the installed runtime packages and upstream Debian security tracker before deployment. Do not suppress findings solely to make a scan pass.

## Provision Azure infrastructure

1. Run `az login`.
2. Copy `terraform.tfvars.example` to `terraform.tfvars`.
3. Add your subscription ID and alert email.
4. Run `terraform init`.
5. Run `terraform fmt -check` and `terraform validate`.
6. Review `terraform plan`.
7. Run `terraform apply`.

Never commit `.env`, `terraform.tfvars`, Terraform state, or saved plan files.

## Test and ingest

Run the test suite:

    pytest -q

Load the sample support handbook into Azure AI Search:

    python -m scripts.ingest

Or load it into PostgreSQL with pgvector:

    docker compose up -d postgres
    python -m scripts.ingest_pgvector

Tests mock paid AI calls and verify the API, health response, LangGraph agent execution, safety and question routing, grounded answers, rate limiting, chat provider routing, retrieval backend routing, and pgvector ingestion.

## Public API

Health endpoint:

    GET /health

Prompt endpoint:

    POST /ask
    Content-Type: application/json
    {"question":"Help me plan a productive afternoon."}

## Clean up

To avoid ongoing Azure charges, first review `terraform plan -destroy`, then run `terraform destroy` only when you intend to remove the project.

## Résumé description

Built and deployed a Terraform-managed RAG assistant on Azure using FastAPI, Docker, Container Apps, Managed Identity, Azure AI Search, and Blob Storage. Orchestrated support queries with a LangGraph two-agent workflow for semantic retrieval and cited response generation. Added pluggable generation across Azure OpenAI, Gemini API, and Vertex AI, plus interchangeable Azure AI Search and PostgreSQL/pgvector retrieval. Added multi-region monitoring, rate limiting, automated tests, and GitHub Actions CI.
