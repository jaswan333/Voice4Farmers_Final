 
# 🌾 Voice4Farmers – AI-Powered Multilingual Agricultural Advisory

**Making agricultural knowledge accessible to every farmer through AI-powered voice calls and web technology.**

## 📌 Overview

Voice4Farmers is an AI-powered agricultural advisory platform that enables farmers to ask crop-related questions through simple phone calls or a web interface and receive real-time answers in Tamil, Hindi, and English.

It integrates Twilio Voice API with a Retrieval-Augmented Generation (RAG) system to provide relevant guidance on crop diseases, pest management, fertilizers, irrigation, and farming practices. Farmers can access voice-based assistance without installing an application or requiring internet access on their phones.

## ✨ Key Features

- **Voice-Based Advisory:** Ask agricultural questions through normal phone calls.
- **Multilingual Support:** Tamil, Hindi, and English communication.
- **AI-Powered Responses:** RAG-based agricultural question answering.
- **Speech Processing:** Automatic speech recognition and language translation.
- **Tamil Voice Generation:** Converts AI-generated answers into speech using gTTS.
- **Web-Based Access:** Submit agricultural queries through a website.
- **Interactive Conversations:** Supports follow-up questions during calls.

## 🔄 System Workflow

```text
Farmer Phone / Website
          ↓
    Twilio Voice API
          ↓
    FastAPI Backend
       (Railway)
          ↓
  Speech-to-Text & Translation
          ↓
       RAG API
       (Render)
          ↓
Agricultural Knowledge Retrieval
          ↓
     LLM Response
          ↓
   Language Translation
          ↓
   gTTS / Twilio Say
          ↓
   Voice Response
          ↓
        Farmer
```

## 🛠️ Tech Stack

| Category | Technologies |
|---|---|
| Frontend | React.js, Tailwind CSS |
| Backend | Python, FastAPI, Uvicorn |
| Voice Integration | Twilio Voice API, TwiML |
| AI | RAG, Large Language Models |
| Translation | Deep Translator |
| Text-to-Speech | gTTS |
| API Communication | HTTPX, REST APIs |
| Deployment | Railway, Render |
| Containerization | Docker |
| Version Control | Git, GitHub |

## ☁️ Deployment

- **Voice Backend:** Railway  
  https://voice4farmertwiliobackend-production.up.railway.app

- **RAG API:** Render  
  https://voice4farmers-api.onrender.com/query

- **API Documentation:**  
  https://voice4farmertwiliobackend-production.up.railway.app/docs

- **Website:** [Add your deployed website URL]

## 🚀 Future Enhancements

- Additional Indian regional languages.
- Regional dialect-aware speech recognition.
- Image-based crop disease detection.
- Weather and market-price advisory.
- SMS and WhatsApp integration.
- Scalable multi-call processing and response caching.

## 🎯 Project Outcome

Successfully developed and deployed a working multilingual agricultural advisory prototype combining conversational AI, RAG, cloud telephony, and speech technologies to make agricultural information more accessible to farmers.

## 👨‍💻 Developer

**Jaswan**  
B.Tech – Artificial Intelligence and Data Science

