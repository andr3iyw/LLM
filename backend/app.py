# -*- coding: utf-8 -*-
import os, re, json, unicodedata, requests, uuid, asyncio, aiohttp
from typing import Dict, List, Any, Optional
from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from dotenv import load_dotenv
import base64

import chromadb
from chromadb.utils.embedding_functions import OpenAIEmbeddingFunction
from openai import OpenAI

# -------------------------------------------------------
# Config
# -------------------------------------------------------
load_dotenv()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
if not OPENAI_API_KEY:
    raise RuntimeError("Set OPENAI_API_KEY in .env")

# Directory pentru fișiere
AUDIO_DIR = os.path.join(os.getcwd(), "audio_files")
IMAGE_DIR = os.path.join(os.getcwd(), "image_files")
os.makedirs(AUDIO_DIR, exist_ok=True)
os.makedirs(IMAGE_DIR, exist_ok=True)

client = OpenAI(api_key=OPENAI_API_KEY)

app = FastAPI(title="Smart Librarian API", version="1.1")

# Servim fișierele static
app.mount("/audio", StaticFiles(directory=AUDIO_DIR), name="audio")
app.mount("/images", StaticFiles(directory=IMAGE_DIR), name="images")

# CORS (pentru frontend vite pe 5173)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# -------------------------------------------------------
# Mesaje standard
# -------------------------------------------------------
BLOCKED_REPLY = (
    "Mesajul nu poate fi procesat deoarece conține conținut neadecvat. "
    "Te rog reformulează."
)
DIDNT_UNDERSTAND_REPLY = (
    "Nu am înțeles la ce te referi. Poți reformula cu teme sau genuri de cărți? 🙂"
)

# -------------------------------------------------------
# Gibberish detector (heuristic)
# -------------------------------------------------------
VOWELS = set(list("aeiou") + list("ăâîșşțţ"))

def _normalize_text(s: str) -> str:
    s = s.lower()
    s = unicodedata.normalize("NFD", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-z0-9ăâîșşțţ\s]", " ", s).strip()

def is_gibberish(user_text: str) -> bool:
    t = _normalize_text(user_text)
    if not t or len(t) < 3:
        return True

    tokens = t.split()
    # token lung fără vocale
    for w in tokens:
        if len(w) >= 10:
            vowels = sum(ch in VOWELS for ch in w)
            if vowels / len(w) < 0.3:
                return True

    # prea puține vocale în tot textul
    vowels_total = sum(ch in VOWELS for ch in t)
    if vowels_total / len(t) < 0.1:
        return True

    # caractere repetate
    if re.search(r"(.)\1{3,}", t):
        return True

    return False

# -------------------------------------------------------
# Moderare și filtrare cu OpenAI
# -------------------------------------------------------
def filter_and_check_content(text: str) -> tuple[str, bool, dict]:
    """
    Folosește OpenAI pentru a detecta și filtra conținut nepotrivit.
    Returns: (filtered_text, is_blocked, categories)
    """
    if not text:
        return text, False, {}
        
    resp = client.moderations.create(
        model="text-moderation-latest",
        input=text
    )
    result = resp.results[0]
    
    # Verificăm dacă avem categorii de conținut nepotrivit
    categories = {}
    for cat in ['sexual', 'sexual/minors', 'violence', 'hate', 'harassment', 'self-harm']:
        score = getattr(result.category_scores, cat.replace('/', '_'), 0)
        if score > 0.8:
            categories[cat] = score
    
    is_blocked = result.flagged
    
    if categories:
        # Înlocuim porțiunile de text nepotrivite cu [***]
        filtered = text
        if hasattr(result.category_scores, 'sexual') and result.category_scores.sexual > 0.8 or \
           hasattr(result.category_scores, 'sexual_minors') and result.category_scores.sexual_minors > 0.8:
            filtered = re.sub(r'\b\w+\b', '[***]', filtered)
        return filtered, is_blocked, categories
    
    return text, is_blocked, categories

def is_blocked(user_msg: str) -> bool:
    _, is_blocked, _ = filter_and_check_content(user_msg)
    return is_blocked

# -------------------------------------------------------
# Book data
# -------------------------------------------------------
book_summaries_short = [
    {"title": "1984", "short": "Distopie despre totalitarism și libertate.", "themes": ["distopie","totalitarism","libertate"]},
    {"title": "The Hobbit", "short": "Bilbo Baggins într-o aventură cu pitici și dragon.", "themes": ["prietenie","aventură","curaj"]},
    {"title": "Harry Potter and the Philosopher's Stone", "short": "Harry descoperă magia și prietenia la Hogwarts.", "themes": ["magie","prietenie","curaj"]},
    {"title": "The Lord of the Rings: The Fellowship of the Ring", "short": "O companie luptă să distrugă Inelul Suprem.", "themes": ["epic fantasy","sacrificiu","speranță"]},
    {"title": "The Alchemist", "short": "Santiago pornește pe un drum al auto-descoperirii.", "themes": ["călătorie","destin","spiritualitate"]},
    {"title": "Dune", "short": "Luptă pentru Arakis, putere și destin.", "themes": ["SF","ecologie","politică"]},
    {"title": "All Quiet on the Western Front", "short": "Traumele războiului din tranșee.", "themes": ["război","traumă","umanitate"]},
]

book_summaries_dict: Dict[str, str] = {
    "1984": "Romanul lui George Orwell descrie o societate distopică aflată sub control total...",
    "The Hobbit": "Bilbo Baggins pleacă într-o aventură neașteptată împreună cu pitici...",
    "Harry Potter and the Philosopher's Stone": "Harry află că este vrăjitor și ajunge la Hogwarts...",
    "The Lord of the Rings: The Fellowship of the Ring": "Frodo pornește într-o călătorie pentru a distruge Inelul...",
    "The Alchemist": "Santiago călătorește spre piramide pentru a-și împlini visul...",
    "Dune": "Pe Arakis, Paul Atreides navighează politica, ecologia și destinul său mesianic...",
    "All Quiet on the Western Front": "Paul Bäumer și colegii săi trăiesc ororile Primului Război Mondial...",
}

def get_summary_by_title(title: str) -> str:
    return book_summaries_dict.get(title, "Nu am găsit un rezumat complet pentru acest titlu.")

# -------------------------------------------------------
# Chroma setup
# -------------------------------------------------------
CHROMA_DIR = os.path.join(os.getcwd(), "chroma_db")
os.makedirs(CHROMA_DIR, exist_ok=True)

chroma_client = chromadb.PersistentClient(path=CHROMA_DIR)
embedding_function = OpenAIEmbeddingFunction(
    api_key=OPENAI_API_KEY,
    model_name="text-embedding-3-small"
)
collection = chroma_client.get_or_create_collection(
    name="book_summaries",
    embedding_function=embedding_function
)

if collection.count() == 0:
    ids, docs, metas = [], [], []
    for i, item in enumerate(book_summaries_short):
        ids.append(f"book-{i+1}")
        docs.append(f"Title: {item['title']}\nThemes: {', '.join(item['themes'])}\nSummary: {item['short']}")
        metas.append({"title": item["title"], "themes": ", ".join(item["themes"])})
    collection.add(ids=ids, documents=docs, metadatas=metas)

def rag_search(user_query: str, k=5):
    qres = collection.query(
        query_texts=[user_query],
        n_results=k,
        include=["documents","metadatas","distances"]
    )
    results = []
    for doc, meta, dist in zip(qres["documents"][0], qres["metadatas"][0], qres["distances"][0]):
        results.append({"document": doc, "metadata": meta, "distance": dist})
    return results

def build_context_snippet(results):
    lines = [f"- {r['metadata']['title']} | themes: {r['metadata'].get('themes','')}" for r in results]
    return "CANDIDATE BOOKS (top-k):\n" + "\n".join(lines)

# -------------------------------------------------------
# GPT call with tool
# -------------------------------------------------------
SYSTEM_PROMPT = (
    "Ești Smart Librarian, un asistent care face recomandări de cărți. "
    "Primești preferințe și context RAG, alegi o singură carte, apoi apelezi tool-ul "
    "`get_summary_by_title` pentru rezumat complet."
)

tools = [
    {
        "type": "function",
        "name": "get_summary_by_title",
        "description": "Returnează rezumatul complet pentru un titlu exact.",
        "parameters": {
            "type": "object",
            "properties": {"title": {"type": "string"}},
            "required": ["title"],
        },
    }
]

def call_model_with_tools(user_msg: str, model="gpt-4.1-mini") -> str:
    results = rag_search(user_msg, k=5)
    context = build_context_snippet(results)

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_msg},
        {"role": "system", "content": "Context RAG:\n" + context},
    ]

    resp = client.responses.create(
        model=model,
        input=messages,
        tools=tools,
        temperature=0.5,
        parallel_tool_calls=False
    )

    tool_call = None
    final_text = ""
    for item in resp.output:
        if item.type == "message":
            for c in item.content:
                if c.type == "output_text":
                    final_text += c.text
        elif item.type == "function_call":
            tool_call = item

    if not tool_call:
        return final_text.strip()

    args = json.loads(tool_call.arguments or "{}")
    title = args.get("title", "")
    tool_result = get_summary_by_title(title)

    followup = client.responses.create(
        model=model,
        input=[*messages, tool_call, {
            "type": "function_call_output",
            "call_id": tool_call.call_id,
            "output": tool_result
        }],
        tools=tools,
        temperature=0.5
    )

    out = ""
    for item in followup.output:
        if item.type == "message":
            for c in item.content:
                if c.type == "output_text":
                    out += c.text
    return out.strip()

# -------------------------------------------------------
# Text to Speech
# -------------------------------------------------------
def generate_speech(text: str) -> Optional[str]:
    """
    Generează fișier audio din text folosind OpenAI TTS.
    Returns: URL-ul fișierului audio sau None în caz de eroare.
    """
    try:
        # Generăm un nume unic pentru fișier
        filename = f"speech_{hash(text)}.mp3"
        filepath = os.path.join(AUDIO_DIR, filename)
        
        # Dacă fișierul există deja, îl returnăm
        if os.path.exists(filepath):
            return f"/audio/{filename}"
        
        # Generăm audio nou
        response = client.audio.speech.create(
            model="tts-1",
            voice="shimmer",
            input=text
        )
        
        # Salvăm fișierul
        response.stream_to_file(filepath)
        
        return f"/audio/{filename}"
    except Exception as e:
        # removed debug print
        return None

# -------------------------------------------------------
# FastAPI routes
# -------------------------------------------------------
from book_summaries import get_summary_by_title

class ChatIn(BaseModel):
    message: str

class ChatOut(BaseModel):
    reply: str
    moderated: bool = False
    flag: str | None = None
    audio_url: Optional[str] = None

class GenerateImageRequest(BaseModel):
    book_description: str

class GetSummaryRequest(BaseModel):
    title: str

@app.post("/get-summary")
async def get_summary(request: GetSummaryRequest):
    try:
        summary = get_summary_by_title(request.title)
        return {
            "success": True,
            "summary": summary
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e)
        }

@app.post("/generate-image")
async def generate_image(request: GenerateImageRequest):
    try:
        # Generăm prompt-ul pentru DALL-E
        prompt = f"Create an artistic scene that captures the essence and atmosphere of this book description: {request.book_description}. Create an immersive illustration that represents the themes, mood, and setting of the story. Focus on creating an evocative, symbolic scene rather than a book cover. Use rich, atmospheric colors and lighting to enhance the emotional impact. The style should be detailed and cinematic."

        # Generăm imaginea cu DALL-E
        response = await asyncio.to_thread(
            client.images.generate,
            model="dall-e-3",
            prompt=prompt,
            size="1024x1024",
            quality="standard",
            n=1,
        )

        # Luăm URL-ul imaginii generate
        image_url = response.data[0].url

        # Descărcăm imaginea folosind aiohttp
        async with aiohttp.ClientSession() as session:
            async with session.get(image_url) as resp:
                image_data = await resp.read()

        # Generăm un nume unic pentru fișier
        image_filename = f"{uuid.uuid4()}.png"
        image_path = os.path.join(IMAGE_DIR, image_filename)

        # Salvăm imaginea local
        await asyncio.to_thread(
            lambda: open(image_path, "wb").write(image_data)
        )

        return {
            "success": True,
            "image_url": f"/images/{image_filename}"
        }
    except asyncio.CancelledError:
        return {
            "success": False,
            "error": "Cererea a fost anulată (timeout sau întrerupere). Încearcă din nou."
        }
    except Exception as e:
        # removed debug print
        return {
            "success": False,
            "error": f"Ne pare rău, a apărut o eroare la generarea imaginii: {str(e)}"
        }

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/chat", response_model=ChatOut)
def chat(incoming: ChatIn):

    user_msg = (incoming.message or "").strip()

    # 1) filtrare și moderare
    filtered_msg, is_blocked_msg, categories = filter_and_check_content(user_msg)
    
    # Dacă există orice conținut nepotrivit, blocăm imediat
    if categories:
        return ChatOut(
            reply="Îmi pare rău, dar mesajul tău conține limbaj sau conținut nepotrivit. Te rog reformulează întrebarea într-un mod respectuos.",
            moderated=True,
            flag="inappropriate"
        )
    
    # 2) gibberish
    if is_gibberish(filtered_msg):
        return ChatOut(reply=DIDNT_UNDERSTAND_REPLY, moderated=False, flag="gibberish")

    # 3) logica rezumat
    # Folosim un dict simplu pentru demo, cheie: IP, valoare: titlu carte

    import threading
    if not hasattr(chat, "user_last_recommendation"):
        chat.user_last_recommendation = {}
        chat.lock = threading.Lock()

    # Pentru demo/local, folosim cheia 'default' ca identificator de utilizator
    user_key = "default"

    # Dacă utilizatorul răspunde cu DA și există o recomandare

    if filtered_msg.lower() in ["da", "da!", "da.", "da,", "sigur", "vreau", "ok"] and user_key in chat.user_last_recommendation:
        title = chat.user_last_recommendation[user_key]
        summary = get_summary_by_title(title)
        with chat.lock:
            chat.user_last_recommendation.pop(user_key)
        return ChatOut(reply=f"Rezumat pentru '{title}':\n{summary}", moderated=False, flag=None)

    # Recomandă cartea și întreabă de rezumat
    try:
        answer = call_model_with_tools(user_msg, model="gpt-4.1-mini")
        import re
        # 1. Caută între ghilimele simple
        m = re.search(r"'([^']+)'", answer)
        title = m.group(1) if m else None
        # 2. Dacă nu găsește, caută între ghilimele duble
        if not title:
            m = re.search(r'"([^"]+)"', answer)
            title = m.group(1) if m else None
        # 3. Dacă nu găsește, caută linia cu Title: ...
        if not title:
            m = re.search(r'Title:\s*([\w\săâîșțéèêëáàäóòöúùüA-Za-z0-9\-]+)', answer)
            title = m.group(1).strip() if m else None
        # 4. Dacă nu găsește, caută prima linie cu majusculă (fallback)
        if not title:
            for line in answer.splitlines():
                if line and line[0].isupper() and len(line.split()) > 1:
                    title = line.strip()
                    break
        if title:
            # Normalizăm titlul ca în book_summaries.py
            import unicodedata
            def normalize(s):
                return unicodedata.normalize('NFKD', s).encode('ASCII', 'ignore').decode('ASCII').lower().strip()
            found = False
            for book_title in book_summaries_dict:
                if normalize(book_title) == normalize(title):
                    found = True
                    title = book_title
                    break
            if found:
                with chat.lock:
                    chat.user_last_recommendation[user_key] = title
                answer = f"Îți recomand această carte:\n\nTitle: {title}\nThemes: {', '.join(next((b['themes'] for b in book_summaries_short if b['title'] == title), []))}"
            else:
                answer = "Îmi pare rău, nu am nicio recomandare potrivită în acest moment. Poți încerca altă temă sau autor."
        else:
            answer = "Îmi pare rău, nu am nicio recomandare potrivită în acest moment. Poți încerca altă temă sau autor."
        # Generăm audio pentru răspuns
        audio_url = generate_speech(answer)
    except Exception as e:
        answer = "Eroare neașteptată. Te rog încearcă din nou."
        audio_url = None
    return ChatOut(reply=answer, moderated=False, flag=None, audio_url=audio_url)
