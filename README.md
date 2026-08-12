# WhatsApp Tutor Bot
K-12 tutoring platform on WhatsApp with intent classification, teacher onboarding, booking system, and FAQ auto-reply.

## Quick Start

1. Install dependencies: `pip install -r requirements.txt`
2. Set up environment variables in `.env` (copy from `.env.example`)
3. Run: `python -m uvicorn app.main:app --host 0.0.0.0 --port 8000`
4. Visit: `http://localhost:8000/test/ui`

## Deploy to Render

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/[YOUR-USERNAME]/whatsapp-tutor-bot)

## Features
- Intent classification (parent/teacher inquiries)
- Teacher onboarding with variable pricing
- Booking system with slot management
- FAQ auto-reply
- WhatsApp webhook integration