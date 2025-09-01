// src/App.jsx
import { useEffect, useRef, useState } from "react";
import './App.css';

const API_BASE = "http://localhost:8000";

function ChatMessage({ message, isBot }) {
  const [isGeneratingImage, setIsGeneratingImage] = useState(false);
  const [generatedImageUrl, setGeneratedImageUrl] = useState(null);
  const [fullSummary, setFullSummary] = useState(null);
  const [isLoadingSummary, setIsLoadingSummary] = useState(false);

  const playAudio = () => {
    if (message.audio_url) {
      const audio = new Audio(`${API_BASE}${message.audio_url}`);
      audio.play();
    }
  };

  const [error, setError] = useState(null);

  const getFullSummary = async () => {
    try {
      setIsLoadingSummary(true);
      setError(null);

      // Încearcă să extragă titlul din 'Title: ...' sau din prima linie cu majusculă
      let title = null;
      // Caută titlul dintre ghilimele „...” sau "..."
      const quoteMatch = message.content.match(/[„"]([^„"]+)[”"]/);
      if (quoteMatch) {
        title = quoteMatch[1].trim();
      } else {
        const titleMatch = message.content.match(/Title:\s*([^\n]+)/i);
        if (titleMatch) {
          title = titleMatch[1].trim();
        } else {
          // Caută prima linie cu majusculă (presupus titlu)
          const lines = message.content.split('\n');
          for (let line of lines) {
            const possible = line.trim();
            if (possible.length > 2 && /^[A-ZĂÂÎȘȚ][a-zăâîșțA-Z0-9 '\-]+/.test(possible)) {
              title = possible;
              break;
            }
          }
        }
      }
      if (!title) {
        throw new Error("Nu am putut găsi titlul cărții în mesaj.");
      }

      const res = await fetch(`${API_BASE}/get-summary`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title })
      });

      if (!res.ok) {
        throw new Error(`HTTP error! status: ${res.status}`);
      }

      const data = await res.json();
      if (data.success && data.summary) {
        setFullSummary(data.summary);
      } else {
        throw new Error(data.error || "Nu am putut găsi rezumatul complet.");
      }
    } catch (e) {
      console.error("Eroare la obținerea rezumatului:", e);
      setError(e.message || "Eroare la obținerea rezumatului complet.");
    } finally {
      setIsLoadingSummary(false);
    }
  };

  const generateImage = async () => {
    try {
      setIsGeneratingImage(true);
      setGeneratedImageUrl(null);
      setError(null);
      
      const controller = new AbortController();
      const timeoutId = setTimeout(() => controller.abort(), 30000); // timeout după 30 secunde
      
      const res = await fetch(`${API_BASE}/generate-image`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ book_description: message.content }),
        signal: controller.signal
      });
      
      clearTimeout(timeoutId);
      
      if (!res.ok) {
        throw new Error(`HTTP error! status: ${res.status}`);
      }
      
      const data = await res.json();
      
      if (data.success && data.image_url) {
        setGeneratedImageUrl(`${API_BASE}${data.image_url}`);
      } else {
        throw new Error(data.error || "Nu am putut genera imaginea.");
      }
    } catch (e) {
      console.error("Eroare la generarea imaginii:", e);
      setError(e.message || "Eroare la generarea imaginii.");
    } finally {
      setIsGeneratingImage(false);
    }
  };

  // Funcție pentru a verifica dacă mesajul conține o recomandare de carte
  const hasBookRecommendation = (content) => {
    // Verificăm dacă este mesajul de întâmpinare
    const welcomeMessage = "Salut! Spune-mi ce temă sau atmosferă cauți, iar eu îți recomand o carte.";
    if (content === welcomeMessage) {
      return false;
    }

    const lowerContent = content.toLowerCase();
    return lowerContent.includes("title:") || 
           lowerContent.includes("themes:") || 
           lowerContent.includes("summary:") || 
           lowerContent.includes("rezumat") ||
           (lowerContent.includes("recomand") && !lowerContent.includes("spune-mi"));
  };

  return (
    <div className={`chat-message ${isBot ? "bot" : "user"}`}>
      <div className="message-content">
        {message.content}
        {isBot && hasBookRecommendation(message.content) && (
          <>
            <div className="action-buttons">
              {message.audio_url && (
                <button onClick={playAudio} className="play-audio-btn">
                  🔊 Ascultă
                </button>
              )}
              <button 
                onClick={generateImage} 
                className="generate-image-btn"
                disabled={isGeneratingImage}
              >
                {isGeneratingImage ? '🎨 Se generează...' : '🎨 Generează Imagine'}
              </button>
              <button 
                onClick={getFullSummary} 
                className="full-summary-btn"
                disabled={isLoadingSummary}
              >
                {isLoadingSummary ? '✨ Se încarcă...' : '✨ Rezumat Complet'}
              </button>
            </div>
            {isGeneratingImage && (
              <div className="loading-container">
                <div className="loading-spinner"></div>
                <p>Se generează imaginea pentru carte...</p>
              </div>
            )}
            {error && !isGeneratingImage && (
              <div className="error-container">
                <p className="error-message">{error}</p>
              </div>
            )}
            {generatedImageUrl && !error && (
              <div className="generated-image-container">
                <img 
                  src={generatedImageUrl} 
                  alt="Ilustrație generată pentru carte"
                  className="generated-image"
                />
              </div>
            )}
            {fullSummary && !error && (
              <div className="full-summary-container">
                <h4>Rezumat Complet:</h4>
                <p>{fullSummary}</p>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}

export default function App() {
  const [input, setInput] = useState("");
  const [isListening, setIsListening] = useState(false);
  const [messages, setMessages] = useState([
    {
      role: "assistant",
      content:
        "Salut! Spune-mi ce temă sau atmosferă cauți, iar eu îți recomand o carte.",
    },
  ]);
  const [loading, setLoading] = useState(false);
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  async function sendMessage() {
    const text = input.trim();
    if (!text || loading) return;

    // adaugă mesajul user-ului
    setMessages((m) => [...m, { role: "user", content: text }]);
    setInput("");
    setLoading(true);

    try {
      const res = await fetch(`${API_BASE}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text }),
      });
      const data = await res.json();

      // adaugă răspunsul asistentului, păstrând meta-urile din backend
      setMessages((m) => [
        ...m,
        {
          role: "assistant",
          content: data.reply ?? "Răspuns gol.",
          moderated: !!data.moderated,
          flag: data.flag ?? null,
          audio_url: data.audio_url ?? null,
        },
      ]);
    } catch (e) {
      setMessages((m) => [
        ...m,
        { role: "assistant", content: "Eroare de rețea sau server." },
      ]);
    } finally {
      setLoading(false);
    }
  }

  function onKeyDown(e) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  }

  const startListening = () => {
    if (!('webkitSpeechRecognition' in window)) {
      alert('Speech recognition is not supported in this browser. Try Chrome.');
      return;
    }

    const recognition = new window.webkitSpeechRecognition();
    recognition.continuous = false;
    recognition.interimResults = false;
    recognition.lang = 'ro-RO';

    recognition.onstart = () => {
      setIsListening(true);
    };

    recognition.onresult = (event) => {
      const transcript = event.results[0][0].transcript;
      setInput(transcript);
      setIsListening(false);
    };

    recognition.onerror = (event) => {
      console.error('Speech recognition error:', event.error);
      setIsListening(false);
    };

    recognition.onend = () => {
      setIsListening(false);
    };

    recognition.start();
  };

  return (
    <div className="app">
      {/* Header */}
      <header className="header">
        <div className="logo">SL</div>
        <div className="title-wrap">
          <div className="title">Smart Librarian</div>
          <div className="subtitle">
            RAG + GPT + Summaries • Filtru limbaj nepotrivit
          </div>
        </div>
      </header>

      {/* Chat */}
      <main className="chat">
        {messages.map((m, i) => (
          <div key={i} className={`row ${m.role}`}>
            <div className="bubble">
              <div className="meta">
                {m.role}
                {m.moderated && (
                  <span
                    className="badge"
                    title="Mesaj blocat (ofensator) – promptul NU a fost trimis la LLM"
                  >
                    🚫 moderated
                  </span>
                )}
                {m.flag === "gibberish" && (
                  <span className="badge" title="Mesaj neclar">
                    🤷 clarifică
                  </span>
                )}
              </div>
              <ChatMessage message={m} isBot={m.role === 'assistant'} />
            </div>
          </div>
        ))}

        {loading && (
          <div className="row assistant">
            <div className="bubble">
              <div className="meta">assistant</div>
              <div className="typing">
                <span className="dot" />
                <span className="dot" />
                <span className="dot" />
              </div>
            </div>
          </div>
        )}

        <div ref={endRef} />
      </main>

      {/* Footer */}
      <footer className="footer">
        <div className="input-row">
          <textarea
            className="input"
            placeholder="Scrie preferințele tale sau apasă pe microfon pentru a vorbi..."
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={onKeyDown}
            rows={2}
          />
          <button 
            className={`mic-btn ${isListening ? 'listening' : ''}`} 
            onClick={startListening} 
            disabled={loading}
            title="Apasă pentru a vorbi"
          >
            {isListening ? '🎤 Ascult...' : '🎤'}
          </button>
          <button className="btn" onClick={sendMessage} disabled={loading}>
            <svg
              width="18"
              height="18"
              viewBox="0 0 24 24"
              fill="currentColor"
              style={{ marginBottom: -1 }}
            >
              <path d="M2 21l21-9L2 3v7l15 2-15 2v7z" />
            </svg>
            {loading ? "Se caută..." : "Trimite"}
          </button>
        </div>
      </footer>
    </div>
  );
}
