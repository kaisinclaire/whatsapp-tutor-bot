from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
import os

from app.config import settings
from app.database import init_db
from app.routers import webhook
from app.services.whatsapp import send_whatsapp_message


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    init_db()
    print("🚀 Tutor Bot started")
    print(f"📊 Database: {settings.database_url}")
    print(f"🌐 Webhook: {settings.webhook_base_url}/webhook")
    yield
    # Shutdown
    print("👋 Tutor Bot stopped")


app = FastAPI(
    title="WhatsApp Tutor Bot",
    description="K-12 Tutoring Platform on WhatsApp",
    version="0.1.0",
    lifespan=lifespan
)

# Include routers
app.include_router(webhook.router, prefix="", tags=["webhook"])

# Templates for test UI
templates = Jinja2Templates(directory="app/templates")

# Mount static files if directory exists
if os.path.exists("app/static"):
    app.mount("/static", StaticFiles(directory="app/static"), name="static")


@app.get("/", response_class=HTMLResponse)
async def root():
    return """
    <html>
        <head><title>WhatsApp Tutor Bot</title></head>
        <body style="font-family: system-ui; max-width: 800px; margin: 2rem auto; padding: 0 1rem;">
            <h1>🤖 WhatsApp Tutor Bot</h1>
            <p>K-12 Tutoring Platform on WhatsApp</p>
            <ul>
                <li><a href="/docs">API Documentation (Swagger)</a></li>
                <li><a href="/test/ui">Test Simulator UI</a></li>
                <li><a href="/health">Health Check</a></li>
            </ul>
            <h2>Webhook Endpoint</h2>
            <code>POST /webhook</code>
            <p>Configure this URL in your WhatsApp Business API settings.</p>
        </body>
    </html>
    """


@app.get("/health")
async def health():
    return {"status": "healthy", "service": "whatsapp-tutor-bot"}


@app.get("/test/ui", response_class=HTMLResponse)
async def test_ui():
    # Serve the HTML file directly to avoid Jinja2 template caching issues
    template_path = os.path.join("app", "templates", "test.html")
    with open(template_path, "r") as f:
        return f.read()