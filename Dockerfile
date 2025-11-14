FROM python:3.10-slim


WORKDIR /app


COPY backend/ ./backend/
COPY requirements.txt ./


RUN pip install --no-cache-dir -r requirements.txt


ENV OPENAI_API_KEY=""
ENV OPENAI_MODEL="gpt-3.5-turbo"
ENV CHAT_DB="/app/chat_history.db"


CMD ["uvicorn", "backend.app:app", "--host", "0.0.0.0", "--port", "8000"]