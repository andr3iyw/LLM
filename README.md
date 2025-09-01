# Smart Librarian

Un proiect complet AI-powered pentru recomandări de cărți, rezumate, generare de imagini și audio, cu interfață modernă React/Vite și backend FastAPI.

## Structură proiect

```
LLM - Homework/
├── backend/
│   ├── app.py                # Backend FastAPI, API principal
│   ├── book_summaries.py     # Baza de date cu rezumate de cărți
│   ├── requirements.txt      # Dependențe Python
│   ├── chroma_db/            # ChromaDB (vector DB pentru RAG)
│   └── __pycache__/          # Fișiere cache Python
├── frontend/
│   └── smart-librarian-ui/   # Interfață React/Vite
│       ├── src/              # Cod sursă frontend
│       ├── public/           # Resurse statice
│       ├── node_modules/     # Dependențe Node
│       └── ...
├── .gitignore                # Ignoră fișiere temporare și build
├── README.md                 # Documentație proiect
```

## Funcționalități principale

- **Recomandări de cărți** pe baza temei, genului sau autorului introdus de utilizator
- **Răspunsuri AI** cu context RAG (retrieval augmented generation)
- **Rezumate complete** pentru fiecare carte din baza de date
- **Generare imagine artistică** pentru descrierea unei cărți (OpenAI DALL-E)
- **Generare audio** pentru răspunsuri (OpenAI TTS)
- **Moderare conținut** și filtrare mesaje nepotrivite
- **Interfață modernă** full-page, cu chat, butoane acțiune, feedback erori

## Instalare și rulare

### Backend (FastAPI)
1. Instalează dependențele:
   ```
   pip install -r backend/requirements.txt
   ```
2. Setează cheia OpenAI în `.env`:
   ```
   OPENAI_API_KEY=...your_key...
   ```
3. Pornește serverul:
   ```
   cd backend
   uvicorn app:app --reload --host 0.0.0.0 --port 8000
   
   ```

### Frontend (React/Vite)
1. Instalează dependențele:
   ```
   cd frontend/smart-librarian-ui
   npm install
   ```
2. Pornește aplicația:
   ```
   npm run dev
   ```
3. Accesează interfața la `http://localhost:5173`

### Cum pornești aplicația completă

> Pentru ca aplicația să funcționeze, trebuie să rulezi **ambele** comenzi, fiecare din folderul corespunzător, în două terminale separate:

1. Din folderul `backend`:
   ```
   uvicorn app:app --reload --host 0.0.0.0 --port 8000
   ```
2. Din folderul `frontend/smart-librarian-ui`:
   ```
   npm run dev
   ```

Apoi accesezi interfața la `http://localhost:5173`.

## Extindere și personalizare
- Poți adăuga cărți noi în `backend/book_summaries.py` (domenii: iubire, artă, război, etc)
- Poți modifica stilul UI în `frontend/smart-librarian-ui/src/App.css`
- Poți integra alte modele AI sau surse de date în backend

## Securitate și bune practici
- Cheile API și datele sensibile se pun doar în `.env` (ignorate de git)
- Fișierele generate, cache, build, etc. sunt ignorate prin `.gitignore`


**Enjoy your Smart Librarian!** 📚🤖
