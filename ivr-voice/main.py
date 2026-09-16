import os
import logging
import re
import unicodedata
import uuid
import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI, Form, Request
from fastapi.responses import Response, FileResponse
from fastapi.staticfiles import StaticFiles
from twilio.twiml.voice_response import VoiceResponse, Gather
from twilio.rest import Client
import httpx
import requests as _requests
from gtts import gTTS
from cleanup import cleanup_old_audio_files
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger(__name__)

RAG_API_URL = os.getenv("RAG_API_URL", "https://voice4farmers-api.onrender.com/query")
BASE_URL = os.getenv("BASE_URL", "https://sadye-calescent-ja.ngrok-free.dev").strip().rstrip("/")
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN")
TWILIO_PHONE_NUMBER = os.getenv("TWILIO_PHONE_NUMBER")

# Translation cache pre-loaded with static prompts
_translation_cache: dict = {
    "en:ta:Do you have any other question": "உங்களுக்கு வேறு ஏதேனும் கேள்வி உள்ளதா?",
    "en:ta:Sorry, there was an issue. Please try again.": "மன்னிக்கவும், ஏதோ தவறு நடந்துவிட்டது. மீண்டும் முயற்சிக்கவும்.",
    "en:ta:Thank you. Please call again.": "நன்றி. மீண்டும் அழைக்கவும்.",
    "en:hi:Do you have any other question": "क्या आपका कोई और सवाल है?",
    "en:hi:Sorry, there was an issue. Please try again.": "क्षमा करें, कोई समस्या उत्पन्न हुई है। कृपया पुनः प्रयास करें।",
    "en:hi:Thank you. Please call again.": "धन्यवाद। फिर से संपर्क करें।"
}

def _translate(text: str, source: str, target: str) -> str:
    """Translate using Google dict-chrome-ex, gtx, and MyMemory fallback with caching."""
    if not text or not str(text).strip():
        return ""

    src = source.split('-')[0].lower()
    tgt = target.split('-')[0].lower()
    if src == tgt:
        return text

    clean_q = text.strip()
    cache_key = f"{src}:{tgt}:{clean_q}"
    if cache_key in _translation_cache:
        return _translation_cache[cache_key]

    # Tier 1: Google Translate API endpoint with dict-chrome-ex client (highly resilient)
    try:
        r = _requests.get(
            "https://translate.googleapis.com/translate_a/single",
            params={"client": "dict-chrome-ex", "sl": src, "tl": tgt, "dt": "t", "q": clean_q},
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
            timeout=6
        )
        if r.status_code == 200:
            data = r.json()
            if data and isinstance(data, list) and len(data) > 0 and data[0]:
                result = "".join(part[0] for part in data[0] if isinstance(part, list) and len(part) > 0 and part[0])
                if result and result.strip():
                    _translation_cache[cache_key] = result.strip()
                    return result.strip()
    except Exception as e:
        logger.debug(f"Tier 1 translation failed: {e}")

    # Tier 2: Google Translate API endpoint with gtx client
    try:
        r = _requests.get(
            "https://translate.googleapis.com/translate_a/single",
            params={"client": "gtx", "sl": src, "tl": tgt, "dt": "t", "q": clean_q},
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
            timeout=6
        )
        if r.status_code == 200:
            data = r.json()
            if data and isinstance(data, list) and len(data) > 0 and data[0]:
                result = "".join(part[0] for part in data[0] if isinstance(part, list) and len(part) > 0 and part[0])
                if result and result.strip():
                    _translation_cache[cache_key] = result.strip()
                    return result.strip()
    except Exception as e:
        logger.debug(f"Tier 2 translation failed: {e}")

    # Tier 3: MyMemoryTranslator fallback from deep-translator
    try:
        from deep_translator import MyMemoryTranslator
        src_tag = f"{src}-IN" if src in ["ta", "hi"] else "en-GB"
        tgt_tag = f"{tgt}-IN" if tgt in ["ta", "hi"] else "en-GB"
        result = MyMemoryTranslator(source=src_tag, target=tgt_tag).translate(clean_q)
        if result and result.strip():
            _translation_cache[cache_key] = result.strip()
            return result.strip()
    except Exception as e:
        logger.warning(f"Tier 3 MyMemory translation fallback failed: {e}")

    # Tier 4: GoogleTranslator from deep_translator
    try:
        from deep_translator import GoogleTranslator
        result = GoogleTranslator(source=src, target=tgt).translate(clean_q)
        if result and result.strip():
            _translation_cache[cache_key] = result.strip()
            return result.strip()
    except Exception:
        pass

    raise Exception(f"All translation endpoints failed for {src}->{tgt}")

def clean_for_voice(text: str) -> str:
    """Clean markdown, symbols, and formatting for natural speech."""
    if not text:
        return ""
    text = re.sub(r'[*_~`#]', '', text)
    text = re.sub(r'^\s*[-+•]\s*', '', text, flags=re.MULTILINE)
    text = re.sub(r'\b1\.\s*', 'First, ', text)
    text = re.sub(r'\b2\.\s*', 'Second, ', text)
    text = re.sub(r'\b3\.\s*', 'Third, ', text)
    text = text.replace(':', '. ').replace(';', '. ')
    text = re.sub(r'\s+', ' ', text).strip()
    return text

def clean_tamil_text(text: str) -> str:
    """Normalize and clean Tamil Unicode text."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r'[\u200B-\u200D\uFEFF]', '', text)
    text = re.sub(r'\s+', ' ', text)
    return text.strip()

def truncate_voice_text(text: str, max_chars: int = 350) -> str:
    """Safely truncate text at sentence or word boundaries for natural audio."""
    if not text or len(text) <= max_chars:
        return text
    truncated = text[:max_chars]
    last_punct = max(truncated.rfind('.'), truncated.rfind('?'), truncated.rfind('!'))
    if last_punct > 60:
        return truncated[:last_punct + 1].strip()
    last_space = truncated.rfind(' ')
    if last_space > 60:
        return truncated[:last_space].strip() + "."
    return truncated.strip()

async def generate_tamil_audio(text: str, call_sid: str) -> str:
    """Generate Tamil audio using gTTS and return filename."""
    filename = f"tamil_audio_{call_sid}_{uuid.uuid4().hex[:8]}.mp3"
    file_path = os.path.join("audio_files", filename)
    os.makedirs("audio_files", exist_ok=True)
    
    tamil_text = None
    try:
        # Check if text is predominantly ASCII/English and needs translation
        ascii_letters = sum(1 for c in text if 'a' <= c.lower() <= 'z')
        if ascii_letters > 5:
            tamil_text = await asyncio.to_thread(_translate, text, 'en', 'ta')
        else:
            tamil_text = text
            
        tamil_text = clean_tamil_text(tamil_text)
        tamil_text = truncate_voice_text(tamil_text, 350)
        logger.info(f"Call {call_sid}: Tamil voice text: {tamil_text}")
    except Exception as e:
        logger.warning(f"Call {call_sid}: Translation to Tamil failed: {e}")
        # Never feed English text to Tamil gTTS; provide a polite Tamil fallback notice
        tamil_text = "மன்னிக்கவும், தகவலைப் பெறுவதில் சிக்கல் ஏற்பட்டது. மீண்டும் ஒருமுறை தெளிவாக கேட்கவும்."

    try:
        await asyncio.to_thread(lambda: gTTS(text=tamil_text, lang='ta').save(file_path))
        logger.info(f"Call {call_sid}: gTTS audio generated: {file_path}")
        return filename
    except Exception as e:
        logger.error(f"Call {call_sid}: gTTS audio generation failed: {e}")
        return None

def init_static_prompts():
    """Pre-generate static Tamil prompt MP3s so IVR never lags during live calls."""
    os.makedirs("audio_files", exist_ok=True)
    static_prompts = {
        "static_tamil_ask.mp3": "உங்கள் விவசாய கேள்வியை தமிழில் கேளுங்கள்.",
        "static_tamil_fu.mp3": "உங்களுக்கு வேறு ஏதேனும் விவசாய கேள்வி உள்ளதா?",
        "static_tamil_error.mp3": "மன்னிக்கவும், தகவல் பெறுவதில் சிக்கல் ஏற்பட்டுள்ளது. தயவுசெய்து மீண்டும் முயற்சிக்கவும்.",
        "static_tamil_goodbye.mp3": "நன்றி. மீண்டும் அழைக்கவும்."
    }
    for fname, prompt_text in static_prompts.items():
        dest = os.path.join("audio_files", fname)
        if not os.path.exists(dest) or os.path.getsize(dest) == 0:
            try:
                gTTS(text=prompt_text, lang='ta').save(dest)
                logger.info(f"Pre-generated static prompt: {fname}")
            except Exception as e:
                logger.warning(f"Could not pre-generate {fname}: {e}")

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Modern lifespan handler replacing deprecated @app.on_event."""
    logger.info("Initializing IVR Voice Application...")
    os.makedirs("audio_files", exist_ok=True)
    cleanup_old_audio_files()
    
    # Pre-generate static Tamil audio prompts
    await asyncio.to_thread(init_static_prompts)
    
    # Pre-warm translation cache
    fixed_phrases = [
        "Do you have any other question",
        "Sorry, there was an issue. Please try again.",
        "Thank you. Please call again."
    ]
    for phrase in fixed_phrases:
        for lang in ['ta', 'hi']:
            try:
                await asyncio.to_thread(_translate, phrase, 'en', lang)
            except Exception:
                pass
                
    logger.info("IVR Voice Application startup complete.")
    yield
    logger.info("IVR Voice Application shutting down.")

app = FastAPI(title="Twilio Voice RAG Integration", lifespan=lifespan)

# Ensure audio directory exists before mounting StaticFiles
os.makedirs("audio_files", exist_ok=True)
app.mount("/audio", StaticFiles(directory="audio_files"), name="audio")

@app.get("/")
async def root():
    return {"status": "Twilio Voice Integration Active", "version": "1.1"}

@app.post("/voice/incoming")
async def incoming_call(request: Request):
    """Handle incoming call - language selection menu"""
    logger.info("=== INCOMING CALL RECEIVED ===")
    
    response = VoiceResponse()
    gather = Gather(
        input="dtmf",
        action="/voice/language",
        method="POST",
        timeout="10"
    )
    gather.say(
        "Welcome to Voice4Farmers. Press 1 for Tamil, Press 2 for Hindi, Press 3 for English.",
        voice="Polly.Aditi",
        language="en-IN"
    )
    response.append(gather)
    response.say("We didn't receive any input. Goodbye.", voice="Polly.Aditi")
    
    return Response(
        content=str(response),
        media_type="application/xml; charset=utf-8"
    )

@app.post("/voice/language")
async def language_selection(
    Digits: str = Form(None),
    From: str = Form(...),
    CallSid: str = Form(...)
):
    """Handle language selection and start speech gathering"""
    logger.info(f"Call {CallSid}: Language selection: {Digits}")
    
    response = VoiceResponse()
    
    lang_map = {
        "1": {"code": "ta", "name": "Tamil", "speech_lang": "ta-IN"},
        "2": {"code": "hi", "name": "Hindi", "speech_lang": "hi-IN"},
        "3": {"code": "en", "name": "English", "speech_lang": "en-IN"}
    }
    
    # Handle multiple digits by taking first digit only
    if Digits and len(Digits) > 1:
        logger.info(f"Call {CallSid}: Multiple digits received '{Digits}', using first digit '{Digits[0]}'")
        Digits = Digits[0]
    
    if Digits not in lang_map:
        logger.warning(f"Call {CallSid}: Invalid digits received: '{Digits}'")
        gather = Gather(
            input="dtmf",
            action="/voice/language",
            method="POST",
            timeout="10"
        )
        gather.say(
            "Invalid selection. Welcome to Voice4Farmers. Press 1 for Tamil, Press 2 for Hindi, Press 3 for English.",
            voice="Polly.Aditi",
            language="en-IN"
        )
        response.append(gather)
        response.say("We didn't receive any input. Goodbye.", voice="Polly.Aditi")
        return Response(
            content=str(response),
            media_type="application/xml; charset=utf-8"
        )
    
    selected_lang = lang_map[Digits]
    logger.info(f"Call {CallSid}: Selected {selected_lang['name']}")
    
    gather = Gather(
        input="speech",
        action=f"/voice/process?lang={selected_lang['code']}",
        method="POST",
        language=selected_lang["speech_lang"],
        speech_timeout="auto",
        enhanced=True,
        hints="நெல், விவசாயம், உரம், பாசனம், பூச்சி கட்டுப்பாடு, rice, crops, farming, fertilizer, agriculture, cultivation, harvest, irrigation, pest control, tomato, wheat" if selected_lang["code"] == "ta" else "धान, खेती, उर्वरक, सिंचाई, कीट नियंत्रण, rice, crops, farming, fertilizer, agriculture, cultivation, harvest, irrigation, pest control, tomato, wheat" if selected_lang["code"] == "hi" else "rice crops, farming, fertilizer, agriculture, cultivation, harvest, irrigation, pest control, tomato, wheat"
    )
    
    if selected_lang["code"] == "ta":
        static_ask = "static_tamil_ask.mp3"
        static_path = os.path.join("audio_files", static_ask)
        if os.path.exists(static_path):
            gather.play(f"{BASE_URL}/audio/{static_ask}")
        else:
            gather.say("Please ask your farming question in Tamil.", voice="Polly.Aditi", language="en-IN")
    elif selected_lang["code"] == "hi":
        gather.say("कृपया अपना कृषि प्रश्न हिंदी में पूछें।", voice="Polly.Aditi", language="hi-IN")
    else:
        gather.say("Please ask your farming question.", voice="Polly.Aditi", language="en-IN")
    
    response.append(gather)
    response.say("We didn't receive any input. Goodbye.", voice="Polly.Aditi")
    
    return Response(
        content=str(response),
        media_type="application/xml; charset=utf-8"
    )

@app.post("/voice/process")
async def process_speech(
    SpeechResult: str = Form(None),
    From: str = Form(...),
    CallSid: str = Form(...),
    request: Request = None
):
    """Process speech input and respond with RAG answer"""
    lang = request.query_params.get('lang', 'en')
    logger.info(f"Call {CallSid}: Processing speech in {lang}")
    logger.info(f"Call {CallSid}: Speech input: {SpeechResult}")
    
    response = VoiceResponse()
    
    if not SpeechResult:
        if lang == "ta":
            response.say("மன்னிக்கவும், உங்கள் குரல் கேட்கவில்லை. மீண்டும் அழைக்கவும்.", voice="Polly.Aditi", language="en-IN")
        elif lang == "hi":
            response.say("क्षमा करें, मुझे आपकी आवाज़ सुनाई नहीं दी। कृपया पुनः प्रयास करें।", voice="Polly.Aditi", language="hi-IN")
        else:
            response.say("Sorry, I couldn't hear you. Please try again.", voice="Polly.Aditi")
        response.redirect("/voice/incoming")
        return Response(
            content=str(response),
            media_type="application/xml; charset=utf-8"
        )
    
    try:
        # Translate question to English if needed
        english_question = SpeechResult
        if lang != "en":
            try:
                translated_question = await asyncio.to_thread(_translate, SpeechResult, lang, 'en')
                if translated_question and translated_question.strip():
                    english_question = translated_question
                    logger.info(f"Call {CallSid}: Translated ({lang}->en): {english_question}")
            except Exception as e:
                logger.error(f"Call {CallSid}: Input translation failed: {e}")
                # Fallback: prompt LLM with original text and language hint
                lang_name = "Tamil" if lang == "ta" else "Hindi"
                english_question = f"[Question in {lang_name}]: {SpeechResult}. Please answer in English about farming/crops."
        
        # Query RAG API
        async with httpx.AsyncClient(timeout=25.0) as client:
            rag_response = await client.post(
                RAG_API_URL,
                json={
                    "question": english_question,
                    "session_id": From
                }
            )
            rag_response.raise_for_status()
            rag_data = rag_response.json()
        
        answer = rag_data.get("answer", "I couldn't find an answer to your question.")
        logger.info(f"Call {CallSid}: RAG response: {answer}")
        
        # Clean answer for natural voice synthesis
        clean_answer = clean_for_voice(answer)
        sentences = [s.strip() for s in clean_answer.split('.') if s.strip()]
        if len(sentences) > 2:
            clean_answer = ". ".join(sentences[:2]) + "."
        clean_answer = truncate_voice_text(clean_answer, 300)
        
        # Language-specific responses
        if lang == "ta":
            audio_filename = await generate_tamil_audio(clean_answer, CallSid)
            if audio_filename:
                audio_url = f"{BASE_URL}/audio/{audio_filename}"
                response.play(audio_url)
                logger.info(f"Call {CallSid}: Playing Tamil audio: {audio_url}")
            else:
                static_err = "static_tamil_error.mp3"
                if os.path.exists(os.path.join("audio_files", static_err)):
                    response.play(f"{BASE_URL}/audio/{static_err}")
                else:
                    response.say("Sorry, there was an issue. Please try again.", voice="Polly.Aditi", language="en-IN")
                
        elif lang == "hi":
            try:
                hindi_response = await asyncio.to_thread(_translate, clean_answer, 'en', 'hi')
                if hindi_response and hindi_response.strip():
                    hindi_text = truncate_voice_text(clean_for_voice(hindi_response), 350)
                    response.say(hindi_text, voice="Polly.Aditi", language="hi-IN")
                else:
                    response.say(clean_answer, voice="Polly.Aditi", language="en-IN")
            except Exception as e:
                logger.error(f"Hindi translation failed: {e}")
                response.say("क्षमा करें, कोई समस्या उत्पन्न हुई है। कृपया पुनः प्रयास करें।", voice="Polly.Aditi", language="hi-IN")
        else:
            # English response
            logger.info(f"Call {CallSid}: English voice text: {clean_answer}")
            response.say(clean_answer, voice="Polly.Aditi", language="en-IN")
        
        # Follow-up Gather
        gather = Gather(
            input="speech",
            action=f"/voice/process?lang={lang}",
            method="POST",
            language="ta-IN" if lang == "ta" else "hi-IN" if lang == "hi" else "en-IN",
            speech_timeout="auto",
            enhanced=True
        )

        if lang == "ta":
            static_fu = "static_tamil_fu.mp3"
            if os.path.exists(os.path.join("audio_files", static_fu)):
                gather.play(f"{BASE_URL}/audio/{static_fu}")
            else:
                gather.say("Do you have any other question?", voice="Polly.Aditi", language="en-IN")
        elif lang == "hi":
            gather.say("क्या आपका कोई और कृषि प्रश्न है?", voice="Polly.Aditi", language="hi-IN")
        else:
            gather.say("Do you have any other question?", voice="Polly.Aditi", language="en-IN")

        response.append(gather)
        
        # Polite goodbye if caller stays silent
        if lang == "ta":
            static_bye = "static_tamil_goodbye.mp3"
            if os.path.exists(os.path.join("audio_files", static_bye)):
                response.play(f"{BASE_URL}/audio/{static_bye}")
            else:
                response.say("Thank you. Please call again.", voice="Polly.Aditi", language="en-IN")
        elif lang == "hi":
            response.say("धन्यवाद। फिर से संपर्क करें।", voice="Polly.Aditi", language="hi-IN")
        else:
            response.say("Thank you for calling Voice4Farmers. Goodbye.", voice="Polly.Aditi", language="en-IN")
        
    except Exception as e:
        logger.error(f"Call {CallSid}: Error: {str(e)}")
        if lang == "ta":
            static_err = "static_tamil_error.mp3"
            if os.path.exists(os.path.join("audio_files", static_err)):
                response.play(f"{BASE_URL}/audio/{static_err}")
            else:
                response.say("Sorry, something went wrong. Please try again.", voice="Polly.Aditi")
        elif lang == "hi":
            response.say("क्षमा करें, कोई समस्या उत्पन्न हुई है। कृपया पुनः प्रयास करें।", voice="Polly.Aditi", language="hi-IN")
        else:
            response.say("Sorry, something went wrong. Please try again.", voice="Polly.Aditi")
    
    return Response(
        content=str(response),
        media_type="application/xml; charset=utf-8"
    )

@app.post("/call/outbound")
async def make_outbound_call(to: str = Form(...)):
    """Initiate an outbound call to a given phone number"""
    if not all([TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_PHONE_NUMBER]):
        return {"error": "Twilio credentials not configured"}
    
    client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
    call = client.calls.create(
        to=to,
        from_=TWILIO_PHONE_NUMBER,
        url=f"{BASE_URL}/voice/incoming"
    )
    logger.info(f"Outbound call initiated to {to}, SID: {call.sid}")
    return {"status": "call_initiated", "call_sid": call.sid, "to": to}

@app.get("/health")
async def health():
    return {"status": "healthy", "service": "twilio-voice-rag"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", 8001)))