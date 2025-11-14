import os
import sqlite3
from typing import List
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import openai

# Configure - set your API key as an environment variable OPENAI_API_KEY
openai.api_key = os.environ.get("OPENAI_API_KEY")
MODEL = os.environ.get("OPENAI_MODEL", "gpt-3.5-turbo")  # change if you have access to other models

DB_PATH = os.environ.get("CHAT_DB", "chat_history.db")

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize DB
conn = sqlite3.connect(DB_PATH, check_same_thread=False)
cur = conn.cursor()
cur.execute(
    """
    CREATE TABLE IF NOT EXISTS messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        conv_id TEXT,
        role TEXT,
        content TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """
)
conn.commit()

class MsgIn(BaseModel):
    conv_id: str
    content: str

class HistoryOut(BaseModel):
    role: str
    content: str

def save_message(conv_id: str, role: str, content: str):
    cur.execute(
        "INSERT INTO messages (conv_id, role, content) VALUES (?, ?, ?)",
        (conv_id, role, content),
    )
    conn.commit()

def load_history(conv_id: str, limit: int = 20) -> List[dict]:
    rows = cur.execute(
        "SELECT role, content FROM messages WHERE conv_id = ? ORDER BY id DESC LIMIT ?",
        (conv_id, limit),
    ).fetchall()
    # rows are newest first; reverse to oldest-first for conversation order
    return [{"role": r[0], "content": r[1]} for r in reversed(rows)]

@app.post("/chat")
async def chat(payload: MsgIn):
    if not openai.api_key:
        raise HTTPException(status_code=500, detail="OPENAI_API_KEY not configured in environment")

    # Save user message
    save_message(payload.conv_id, "user", payload.content)

    # Load last N messages to provide memory (system + user + assistant roles expected by API)
    history = load_history(payload.conv_id, limit=12)

    # Build message array for Chat API
    messages = [{"role": m["role"], "content": m["content"]} for m in history]

    # Optionally prepend a short system prompt to set assistant behavior
    system_prompt = {
        "role": "system",
        "content": "You are a helpful, friendly assistant that answers general questions. Keep replies concise and clear."
    }
    messages.insert(0, system_prompt)

    try:
        response = openai.ChatCompletion.create(
            model=MODEL,
            messages=messages,
            max_tokens=512,
            temperature=0.7,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    assistant_text = response["choices"][0]["message"]["content"].strip()

    # Save assistant reply
    save_message(payload.conv_id, "assistant", assistant_text)

    return {"reply": assistant_text}

@app.get("/history/{conv_id}", response_model=List[HistoryOut])
async def history(conv_id: str, limit: int = 50):
    return load_history(conv_id, limit=limit)

@app.post("/clear/{conv_id}")
async def clear(conv_id: str):
    cur.execute("DELETE FROM messages WHERE conv_id = ?", (conv_id,))
    conn.commit()
    return {"status": "cleared"}