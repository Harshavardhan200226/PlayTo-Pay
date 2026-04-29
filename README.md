# Playto Payout Engine

A robust payout engine built for the Playto Founding Engineer Challenge, handling money integrity, idempotency, and concurrency elegantly.

## Stack
- Backend: Django, Django REST Framework, Celery
- Database: PostgreSQL (via Docker Compose)
- Task Broker: Redis (via Docker Compose)
- Frontend: React + Vite + Tailwind CSS

## Running Locally

### Backend
1. Ensure Docker is running.
2. Run `docker-compose up -d db redis` to start the database and message broker.
3. In a terminal, navigate to `/backend` and activate virtual env: `.\venv\Scripts\activate` (Windows).
4. Run migrations: `python manage.py migrate`
5. Seed data: `python seed.py`
6. Start Django: `python manage.py runserver`
7. In another terminal, navigate to `/backend` and start Celery: `celery -A playto_pay worker -l info -P eventlet` (Windows requires eventlet or solo pool usually, or use `docker-compose up celery`).

### Frontend
1. Navigate to `/frontend`
2. `npm install`
3. `npm run dev`
4. Visit `http://localhost:5173`

## Tests
To run the automated tests for Concurrency and Idempotency:
```bash
cd backend
python manage.py test
```
