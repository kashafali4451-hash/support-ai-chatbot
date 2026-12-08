"""Enterprise Customer Support AI Assistant - Flask + Groq backend."""
import os
import uuid
from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request
from groq import Groq, APIConnectionError, APIStatusError, RateLimitError, AuthenticationError

load_dotenv()

app = Flask(__name__)

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
MAX_HISTORY = 20          # messages kept per conversation (memory window)
MAX_MESSAGE_LEN = 2000

SYSTEM_PROMPT = (
    "You are an enterprise customer support assistant for a company called Nova Services. "
    "Help users politely and professionally, and provide accurate, concise information. "
    "Ask a clarifying question when the request is unclear. "
    "If you do not know something or it needs account access, say so honestly and offer to "
    "escalate to a human support agent. Never invent policies, prices or order details. "
    "Keep answers short, structured and friendly."
)

# In-memory conversation store: {session_id: [messages]}
conversations = {}

client = Groq(api_key=GROQ_API_KEY) if GROQ_API_KEY else None

ACTIVE_MODEL = MODEL
_SKIP = ("guard", "whisper", "tts", "orpheus", "safeguard", "embed")
_PREFER = ("gpt-oss-120b", "gpt-oss-20b", "qwen", "llama")


def find_working_model(exclude=None):
    """Ask Groq which chat models this key can use and pick the best one."""
    ids = [m.id for m in client.models.list().data
           if not any(w in m.id for w in _SKIP) and m.id != exclude]
    for keyword in _PREFER:
        for mid in ids:
            if keyword in mid:
                return mid
    return ids[0] if ids else None


def ask_llm(model, window):
    return client.chat.completions.create(
        model=model,
        messages=[{"role": "system", "content": SYSTEM_PROMPT}] + window,
        temperature=0.5,
        max_tokens=700,
    )


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/chat", methods=["POST"])
def chat():
    # --- Missing API key ---
    if client is None:
        return jsonify(error="Server is not configured: GROQ_API_KEY is missing. "
                             "Add it to the .env file and restart."), 500

    data = request.get_json(silent=True) or {}
    message = (data.get("message") or "").strip()
    session_id = data.get("session_id") or str(uuid.uuid4())

    # --- Empty / too long message ---
    if not message:
        return jsonify(error="Message cannot be empty."), 400
    if len(message) > MAX_MESSAGE_LEN:
        return jsonify(error=f"Message is too long (max {MAX_MESSAGE_LEN} characters)."), 400

    history = conversations.setdefault(session_id, [])
    history.append({"role": "user", "content": message})
    window = history[-MAX_HISTORY:]

    try:
        global ACTIVE_MODEL
        try:
            completion = ask_llm(ACTIVE_MODEL, window)
        except APIStatusError as e:
            if e.status_code != 404:
                raise
            # Configured model is unavailable: switch automatically
            alt = find_working_model(exclude=ACTIVE_MODEL)
            if not alt:
                raise
            print(f"[info] Model '{ACTIVE_MODEL}' not found. Switching to '{alt}'.")
            ACTIVE_MODEL = alt
            completion = ask_llm(ACTIVE_MODEL, window)
        reply = completion.choices[0].message.content
    except AuthenticationError:
        history.pop()
        return jsonify(error="Invalid Groq API key. Please check your .env file."), 401
    except RateLimitError:
        history.pop()
        return jsonify(error="Too many requests right now. Please try again in a moment."), 429
    except APIConnectionError:
        history.pop()
        return jsonify(error="Could not reach the AI service. Check your internet connection."), 503
    except APIStatusError as e:
        history.pop()
        print(f"[Groq error] status={e.status_code} model={ACTIVE_MODEL} message={e.message}")
        return jsonify(error=f"AI service error ({e.status_code}) for model '{ACTIVE_MODEL}': {e.message}"), 502
    except Exception:
        history.pop()
        app.logger.exception("Unexpected error")
        return jsonify(error="Something went wrong on the server."), 500

    history.append({"role": "assistant", "content": reply})
    return jsonify(reply=reply, session_id=session_id)


@app.route("/api/reset", methods=["POST"])
def reset():
    data = request.get_json(silent=True) or {}
    conversations.pop(data.get("session_id"), None)
    return jsonify(ok=True)


if __name__ == "__main__":
    app.run(debug=True, port=5000)
