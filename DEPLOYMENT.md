# Deploy Maiexis from the production branch

The browser uses Next.js on Vercel. Next.js forwards API calls to FastAPI on
Render. Only FastAPI and Alembic need the Supabase PostgreSQL connection.

## 1. Prepare Supabase

1. Use the session pooler on port 5432. In backend/.env set one DATABASE_URL
   using the template below. Replace PASSWORD with the URL-encoded password.

   ```dotenv
   DATABASE_URL=postgresql+psycopg://postgres.hnjvakbftwadllxuozbf:PASSWORD@aws-1-eu-west-1.pooler.supabase.com:5432/postgres?sslmode=require
   ```

2. Review the target and pending changes before applying them. The first
   installation creates nine app tables, seeds six subjects and enables row
   level security. The backend connects as the table owner. The public API
   needs no access. Alembic owns the application tables. The optional
   Supabase vector schema is installed separately after Alembic.
3. From backend with the virtual environment active, run these commands once
   the database changes are approved.

   ```sh
   python -m alembic upgrade head
   python -m alembic current
   ```

   Expect 0004_backend_only. Keep automated tests on a separate database.

## 2. Deploy FastAPI on Render

1. Open [Render](https://dashboard.render.com/), choose New > Web Service
   and connect alphaaa-m/socratic_agent. Select production and set the root
   directory to backend. Choose Python 3 and a European region near Ireland.
2. Set the build command to `pip install -r requirements-render.txt`.
3. Set the start command to `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
   Set the health check path to `/api/v1/health`.
4. Add these variables individually in Render.

   | Name | Value |
   | --- | --- |
   | APP_ENV | production |
   | DATABASE_URL | Complete private session pooler URL from step 1 |
   | JWT_SECRET | Generate a new random secret of at least 32 bytes |
   | CORS_ORIGINS | [] |
   | RAG_ENABLED | false |
   | LLM_PROVIDER | fake |
   | LLM_MODEL | fake |

   The fake provider gives scripted responses for smoke testing. Before
   inviting users, set LLM_PROVIDER and LLM_MODEL to the real provider and
   model you use. Add the corresponding key only on Render. The supported
   pairs are groq/GROQ_API_KEY, gemini/GOOGLE_API_KEY, openai/OPENAI_API_KEY
   and anthropic/ANTHROPIC_API_KEY. Leave JUDGE_MODEL unset to reuse the model.
   The lightweight build omits local embeddings and FAISS. Enable hosted
   retrieval using the settings in section 4 after the first health check.
5. Deploy and open the Render URL followed by /api/v1/health. Confirm
   status and database both say ok. Copy the HTTPS service URL.

## 3. Deploy Next.js on Vercel

1. [Import the GitHub repository](https://vercel.com/new). Choose Next.js,
   set the root directory to frontend and keep the default build settings.
2. Set BACKEND_API_URL to the Render URL followed by /api/v1, for example
   `https://your-service.onrender.com/api/v1`. Keep database credentials,
   JWT_SECRET and model keys off Vercel.
3. Deploy. Vercel may initially build main. In Project Settings > Environments
   > Production > Branch Tracking select production and save. In Deployments
   create a deployment from production and verify its branch and commit
   before sharing the URL. Redeploy after changing environment variables.
4. Register a test account on the production URL, log in, check that all six
   subjects appear, start a session and refresh the page. Next.js proxies
   requests on the server, so browser CORS access to Render is unnecessary.

For subsequent releases, review and apply pending Alembic migrations once
before rolling out code that requires them. Avoid running migrations on every
service restart.

## 4. Enable hosted document retrieval

Maiexis already has the private vector schema. On a fresh Supabase project,
apply `supabase/migrations/20261217214558_hosted_document_vectors.sql` once
after Alembic. This requires the vector extension in the extensions schema.
The backend uses the table owner connection. Do not expose maiexis_rag via
the Data API. Remove that schema before downgrading the core chunk table.

In Render > Environment, set these values together. Replace the key
placeholders with actual server secrets and keep them out of Git and Vercel.

```dotenv
RAG_ENABLED=true
RAG_BACKEND=pgvector
MAX_UPLOAD_MB=4
SUPABASE_URL=https://hnjvakbftwadllxuozbf.supabase.co
SUPABASE_SECRET_KEY=<sb_secret_...>
GOOGLE_API_KEY=<Google AI Studio key>
LLM_PROVIDER=groq
LLM_MODEL=openai/gpt-oss-20b
GROQ_API_KEY=<Groq key>
```

Get the [Supabase secret key](https://supabase.com/dashboard/project/hnjvakbftwadllxuozbf/settings/api-keys),
[Google key](https://aistudio.google.com/apikey) and [Groq key](https://console.groq.com/keys).
Leave JUDGE_MODEL unset to reuse the tutor model. Keep the existing DATABASE_URL
and JWT_SECRET. Use Save and deploy. If another real tutor model is already
working, keep its provider, key and model. Google handles embeddings independently.

Check /api/v1/health for database and vector_store both ok. This verifies the
database connection and schema only. The first admin upload creates or checks
the private maiexis-documents bucket. Never make it public. The secret key
grants privileged access to the project. Use it only on the trusted backend.

Sign up and verify that you can log in to your own account. From the repository
root in PowerShell with backend/.env pointing to Maiexis, run the following
with your own verified account email. The script prompts privately for a
password. It promotes an existing account without changing its password.

```powershell
Set-Location backend
.\.venv\Scripts\python.exe scripts/create_admin.py --email "your-email@example.com"
```

Sign out and back in, then visit /admin/documents. Upload a small UTF-8 TXT,
Markdown or text-based PDF with a distinctive fact under a shared subject.
Wait for indexed, search for that fact, then ask a question about it in the
same subject. Check the bucket for the original file. Deleting the document
removes the original and cascades to its chunks and vectors. Scanned PDFs
need OCR first. Keep production files under 4 MB for the Vercel proxy.

Only upload material suitable for all learners of that subject. Text and
search queries go to Gemini Embedding 2, and selected passages go to the
tutor provider. Free tiers have usage limits and data-use terms. Start with
short documents. After a quota error, retry indexing from the admin page
once capacity returns. Indexing runs in the backend process, so avoid
redeploying during uploads. For local FAISS use RAG_BACKEND=faiss and install
the full requirements.txt against a separate local database.
