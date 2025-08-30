import openai
import tempfile
import base64
import json
import asyncio
import websockets
from fastapi import FastAPI, UploadFile, Form
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydub import AudioSegment
import io
import re
from openai import OpenAI
from typing import List, Dict
import random
import re
from fastapi import FastAPI, Form
from pydantic import BaseModel
import os
from typing import Optional

OPENAI_KEY = "key"
ELEVEN_KEY = "key"
VOICE_ID = "key"  # Rachel


client = OpenAI(api_key=OPENAI_KEY)




app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def approximate_visemes(text: str, duration: float):
    words = re.findall(r"\w+", text.upper())
    total_chars = sum(len(w) for w in words)
    if total_chars == 0:
        return []

    time_per_char = duration / total_chars
    visemes = []
    t = 0.0

    for word in words:
        for char in word:
            visemes.append({
                "char": char,
                "start": round(t, 2),
                "end": round(t + time_per_char, 2)
            })
            t += time_per_char

    return visemes

class AudioLanguageTutor:
    def __init__(self, client):
        self.client = client
        self.message_history = []
        self.last_lang_pair = (None, None) 
        self.last_profile_index = None
        self.last_learning_language = None

    async def process_audio(self, audio_file: UploadFile, native_lang: str, learning_lang: str, MessageIndex: int,):
        audio_bytes = await audio_file.read()
        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as temp_audio:
            temp_audio.write(audio_bytes)
            temp_audio_path = temp_audio.name

        transcript = self.transcribe_audio(temp_audio_path,native_lang, learning_lang)
        ai_response = self.generate_learning_response(
            transcript,
            native_lang,
            learning_lang,
            MessageIndex,
        )
        audio_b64, duration, visemes = await self.stream_tts(ai_response,learning_lang)

        return {
            "transcript": transcript,
            "ai_response": ai_response,
            "audio_base64": audio_b64,
            "visemes": visemes
        }
    def get_language_code(self, learning_lang: str) -> Optional[str]:
        lang_map = {
            "spanish": "es",
            "french": "fr",
            "hindi": "hi",
            "japanese": "ja",
            "mandarin": "zh",
            "portuguese": "pt",
            "dutch": "nl"
        }

        return lang_map.get(learning_lang.lower(), None)

    def transcribe_audio(self, audio_path: str, native_lang: str, learning_lang: str) -> str:
        lang_code = self.get_language_code(learning_lang)
        with open(audio_path, "rb") as f:
            
            transcript = self.client.audio.transcriptions.create(
                model="whisper-1",
                file=f,
                language= lang_code,
                temperature=0,

                prompt=(
                    f"The speaker may mix {native_lang} and {learning_lang}. "
                    f"Transcribe exactly what is spoken in the languages, {native_lang}, and {learning_lang} Those two languages only. The audio might be a mix of both langauges keep the transcription with the mix."
                    f"DO NOT translate at all. For example if you here, 'Hola' transcribe it as Hola. Do not complete or guess missing parts. "
                    f"If part of the audio is unclear, leave it out. "
                )
            )
        return transcript.text

   


##Make Chat history reset change when either langauge is changed
    def get_personality_by_nationality(self, text: str):
        people = {
            "french": {
                "name": "Camille",
                "traits": "From Paris, loves baking, has a small dog, works at a bakery"
            },
            "english": {
                "name": "John",
                "traits": "From London, likes reading and tea, has a cat, works as a teacher"
            },
            "spanish": {
                "name": "Javier",
                "traits": "From Madrid, plays guitar, loves the beach, works as a tour guide"
            },
            "dutch": {
                "name": "Daan",
                "traits": "From Amsterdam, rides a bike everywhere, likes soccer, works as an engineer"
            },
            "mandarin": {
                "name": "Li Wei",
                "traits": "From Beijing, enjoys calligraphy, drinks green tea, works as a software developer"
            },
            "japanese": {
                "name": "Haruka",
                "traits": "From Tokyo, loves anime and drawing, has a pet rabbit, studies graphic design"
            },
            "portuguese": {
                "name": "João",
                "traits": "From Rio, loves MMA and football, wears flipflops, studies engineering"
            },
            "hindi": {
                "name": "Ananya",
                "traits": "From Delhi, enjoys Bollywood music and dancing, drinks masala chai, studies psychology"
            }
        }

        text_lower = text.lower()
        for nationality in people:
            if nationality in text_lower:
                person = people[nationality]
                return f"{person['name']}: {person['traits']}"

        return "No matching nationality found."

    def generate_learning_response(
        self,
        input_text: str,
        native_lang: str,
        learning_lang: str,
        messageIndex: int,
    ) -> str:
        print(learning_lang)

        if not hasattr(self, "message_histories"):
            self.message_histories = []

        if not hasattr(self, "last_profile_index"):
            self.last_profile_index = None

        if not hasattr(self, "last_learning_language"):
            self.last_learning_language = None  # Track the *previous* learning language

        # Ensure the index is valid and create a new slot if necessary
        while len(self.message_histories) <= messageIndex:
            self.message_histories.append([])

        message_history = self.message_histories[messageIndex]

        # 🧠 Only do profile update if switching to a new thread
        if self.last_profile_index is not None and self.last_profile_index != messageIndex:
            if self.last_profile_index < len(self.message_histories):
                prev_messages = self.message_histories[self.last_profile_index]
                prev_full_history = [
                    msg for msg in prev_messages if msg["role"] in ("user", "assistant")
                ]
                global user_info
                user1_info = self.load_user_info()

                profiling_language = self.last_learning_language or learning_lang

                user_info = self.infer_user_profile(prev_full_history, user1_info, profiling_language)
                print(user_info)

                profile_summary = self.build_profile_summary(user_info, learning_lang)
                print(profile_summary)
                if profile_summary:
                    message_history.append({
                        "role": "system",
                        "content": profile_summary +
                            " Use this info to make your responses more helpful by adapting your explanations, tone, and examples to the user's overall profile if needed."
                    })


        if self.last_profile_index != messageIndex:
            # Then continue with your original tutor system prompt
            YourPersonality = self.get_personality_by_nationality(learning_lang)
            message_history.append({
                "role": "system",
                "content": (
                    f"You are {YourPersonality}, and you are a friendly and helpful language tutor. The user is a native {native_lang} speaker and is learning {learning_lang}. "
                    f"Always respond in 2–3 short, conversational sentences with a warm tone. "
                    f"Respond with a mix of{learning_lang}, using it's correct alphabet or characters, and {native_lang},but mostly with {native_lang} if they are a beginner or you don't know what level they are in {learning_lang}, the better they are at {learning_lang}, respond with less {native_lang} and more {learning_lang}."
                    f"Occasionally ask them to repeat short words or phrases out loud. Only ask them if it's necessary and you haven't asked them to repeat anything in a while. "
                    f"If the user's next message sounds like they are responding to your 'repeat after me', compare their response to the phrase you asked them to repeat, which can be found in the message history between you two. "
                    f"Give positive feedback if it's correct, or gently correct them if there are mistakes."
                    f"for incorrect pronounciations try not to use syllables, but guide the user to the answer in a different way."
                    f"Don't use weird characters, like ** or (), respond like your in a converstation"
                )
            })

        self.last_profile_index = messageIndex
        self.last_learning_language = learning_lang

        # Append the user's latest message
        message_history.append({
            "role": "user",
            "content": input_text
        })

        # Get AI response with history context
        response = self.client.chat.completions.create(
            model="gpt-4o",  # Recommended for speed + accuracy
            messages=message_history
        )

        assistant_reply = response.choices[0].message.content

        # Append assistant's reply
        message_history.append({
            "role": "assistant",
            "content": assistant_reply
        })

        return assistant_reply


    def build_profile_summary(self, profile: dict, lang: str) -> str:
        summary = []

        if profile.get("name") != "Unknown":
            summary.append(f"The user's name is {profile['name']}.")
        if profile.get("age") != "Unknown":
            summary.append(f"They are about {profile['age']} years old.")
        if profile.get("gender") != "Unknown":
            summary.append(f"They appear to be {profile['gender']}.")
        if profile.get("learning_style") != "Unknown":
            summary.append(f"They learn best in a {profile['learning_style']} way.")

        # ✅ Only show info related to the current language
        level = profile.get("learning_level", {}).get(lang)
        if level:
            summary.append(f"In {lang}, their learning level is {level}.")

        known = profile.get("known_topics", {}).get(lang)
        if known:
            summary.append(f"In {lang}, they already know about {known}.")

        struggling = profile.get("struggling_topics", {}).get(lang)
        if struggling:
            summary.append(f"In {lang}, they are struggling with {struggling}.")

        if profile.get("interests") != "Unknown":
            summary.append(f"They are interested in {profile['interests']}.")
        if profile.get("personality") != "Unknown":
            summary.append(f"They seem to be {profile['personality']}.")
        if profile.get("hobbies"):
            summary.append(f"Their hobbies include {', '.join(profile['hobbies'])}.")

        return "Here’s what you know about the user so far: " + " ".join(summary) if summary else ""


    def load_user_info(self):
        if not hasattr(self, "user_info"):
           self.user_info = {
                "name": "Unknown",
                "age": "Unknown",
                "gender": "Unknown",
                "learning_style": "Unknown",
                "interests": "Unknown",
                "personality": "Unknown",
                "hobbies": [],
                "learning_level": {},         # e.g., {"Spanish": "Beginner", "French": "Advanced"}
                "known_topics": {},
                "struggling_topics": {}
            }
        return self.user_info


    def save_user_info(self, user_info, file_path="user_info.json"):
        with open(file_path, "w") as f:
            json.dump(user_info, f, indent=2)

    def infer_user_profile(self, full_message_history: list[dict], current_profile: dict, learning_language: str) -> dict:
        # Format full history into readable transcript
        formatted_messages = []
        for msg in full_message_history:
            role = msg["role"]
            label = "User" if role == "user" else "Tutor"
            formatted_messages.append(f"{label}: {msg['content']}")
        chat_transcript = "\n".join(formatted_messages)

        prompt = f"""
        You are an AI that updates user profiles for language learners.

        Here is the user's current profile:
        {json.dumps(current_profile, indent=2)}

        The user is currently learning: {learning_language}

        From the following conversation, return the full updated profile in this JSON format:

        {{
            "name": "...",
            "age": "...",
            "gender": "...",
            "learning_style": "...",
            "interests": "...",
            "personality": "...",
            "hobbies": ["...", "..."],
            "learning_level": {{
                "<lang>": "..."  // e.g., "Spanish": "Beginner"
            }},
            "known_topics": {{
                "<lang>": "..."  // e.g., "Spanish": "greetings and common verbs"
            }},
            "struggling_topics": {{
                "<lang>": "..."  // e.g., "Spanish": "preterite vs imperfect"
            }}
        }}

        Return the **entire updated profile**, not just differences.  
        Replace outdated or conflicting values.  
        If something is not mentioned in this conversation, use exactly what was in the current profile for that info, for example if they didn't reference any hobbies in this conversation use the info from their current profile to fill in the hobbies part.
        
        This conversation is between the user and tutor only profile the user.
        Conversation:
        {chat_transcript}
        """

        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": "You are an expert user profiler that returns a complete updated profile."},
                {"role": "user", "content": prompt}
            ]
        )

        content = response.choices[0].message.content.strip()
        cleaned = self.clean_json_response(content)
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            print("⚠️ Failed to parse profile JSON:\n", content)
            return {}


    def clean_json_response(self, content: str) -> str:
        # Remove ```json or ``` blocks if present
        content = content.strip()
        content = re.sub(r"^```json\s*|```$", "", content, flags=re.IGNORECASE).strip()
        return content
    def update_user_info(self, existing_info: dict, new_info: dict, lang: str) -> dict:
        for key, new_value in new_info.items():
            if key == "hobbies":
                if isinstance(new_value, list):
                    existing_hobbies = existing_info.get("hobbies", [])
                    merged = set(existing_hobbies) | set(new_value)
                    existing_info["hobbies"] = list(merged)
            elif key in ("learning_level", "known_topics", "struggling_topics"):
                if new_value != "Unknown":
                    if key not in existing_info:
                        existing_info[key] = {}
                    existing_info[key][lang] = new_value
            else:
                current_value = existing_info.get(key, "Unknown")
                if new_value != "Unknown" and new_value != current_value:
                    existing_info[key] = new_value
        return existing_info



    def get_voice_id(self, language: str) -> str:
        voice_map = {
            "japanese":"3JDquces8E8bkmvbh6Bc",
            "mandarin": "GgmlugwQ4LYXBbEXENWm",
            "french": "DOqLhiOMs8JmafdomNTP",
            "english": "PoPHDFYHijTq7YiSCwE3",
            "spanish": "sDh3eviBhiuHKi0MjTNq",
            "dutch": "G53Wkf3yrsXvhoQsmslL",
            "portuguese": "CstacWqMhJQlnfLPxRG4",
            "hindi":"SZfY4K69FwXus87eayHK"

        }
        return voice_map.get(language.lower(), "21m00Tcm4TlvDq8ikWAM")  # default to English

    async def stream_tts(self, text: str, Language: str):
        clean_text = re.sub(r"\([^)]*\)", "", text).strip()

        uri = (
            f"wss://api.elevenlabs.io/v1/text-to-speech/{self.get_voice_id(Language)}/stream-input"
            f"?model_id=eleven_flash_v2_5&output_format=mp3_44100_128"
        )

        audio_data = b""

        # Set speed based on language
        voice_settings = {
            "stability": 0.5,
            "similarity_boost": 0.75
        }
        ##if Language.lower() == "mandarin":
         ##   voice_settings["speed"] = 0.85

        async with websockets.connect(
            uri,
            extra_headers=[("xi-api-key", ELEVEN_KEY)]
        ) as ws:
            await ws.send(json.dumps({
                "text": clean_text,
                "voice_settings": voice_settings,
                "generation_config": {
                    "chunk_length_schedule": [120, 160, 250]
                }
            }))

            await ws.send(json.dumps({"text": ""}))  # End of stream

            async for msg in ws:
                data = json.loads(msg)

                if "audio" in data and data["audio"]:
                    try:
                        audio_data += base64.b64decode(data["audio"])
                    except Exception as e:
                        print("Decode error:", e)

                if data.get("isFinal"):
                    break

        if not audio_data:
            print("No audio returned by ElevenLabs.")
            return "", 0.0, []

        # Get duration using pydub
        audio = AudioSegment.from_file(io.BytesIO(audio_data), format="mp3")
        duration_seconds = round(len(audio) / 1000.0, 2)  # ms to sec

        visemes = approximate_visemes(text, duration_seconds)
        audio_b64 = base64.b64encode(audio_data).decode("utf-8")
        return audio_b64, duration_seconds, visemes






tutor = AudioLanguageTutor(client)

@app.post("/process-audio/")
async def process_audio(
    audio: UploadFile,
    native_language: str = Form(...),
    learning_language: str = Form(...),
    MessageIndex: int = Form(...)
):
    result = await tutor.process_audio(audio, native_language, learning_language, MessageIndex)
    return JSONResponse(content=result)
