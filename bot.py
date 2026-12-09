#!/usr/bin/env python3
"""WhatsApp Business auto-reply webhook for Dr. Uriburu (Meta Cloud API).

Stdlib only. No dependencies.

Source of truth for prices and replies: Base de conocimiento IA -
Dr. Uriburu (PDF, 9 December 2026), extracted to
base-conocimiento-dr-uriburu.md. Its price table overrides Docfav.
The bot always answers as Dr. Uriburu, in Spanish from Spain, warm,
using "tu", in short messages of 2 to 4 lines. It never promises an
exact result or duration, never diagnoses, and never invents prices,
hours or services. Brands: hyaluronic acid Teoxane and Vivacy,
botulinum toxin Azzalure, from Galderma. No other brands are named.

Human delay rule (Agustin, 9 December 2026): never reply to a patient
instantly. Always wait a few seconds before sending, so it looks human
and not like a robot. The bot waits a random 5 to 12 seconds before
sending each reply, in the background thread, before _send_whatsapp.
Set REPLY_DELAY_SECONDS in the environment to override the delay for
testing only (for example 0 in DRY_RUN tests).

24-hour conversation reset and human takeover (Agustin, 9 December
2026): if a patient has not written for 24 hours, the next
conversation starts fresh, as if new, with a fresh greeting like
"Hola, que tal, como estas". Once Agustin replies manually in a
patient conversation, the bot deactivates for that conversation until
24 hours have passed. The bot tracks last activity per sender number
in memory, treats more than 24 hours of inactivity as a new
conversation, and treats any message sent from the business number
itself as a human takeover: it does not auto-reply in that
conversation until 24 hours after that human message. In-memory
tracking resets if the server restarts.

Conversation flow after the greeting (Agustin, 9 December 2026):
after the greeting, always wait for the patient to reply. Then,
based on what the patient answers - which treatment they are
interested in, or what information they want - build the reply from
that. Do not ask about the treatment in the greeting, and do not
assume the treatment before the patient says it.

Endpoints:
  GET  /webhook  - Meta verification: hub.mode=subscribe,
                   hub.verify_token must match WEBHOOK_VERIFY_TOKEN,
                   hub.challenge is echoed back on success.
  GET  /health   - returns ok.
  POST /webhook  - Meta delivers incoming messages and status updates.
                   Text messages from patients get an automatic reply
                   (after the human delay). Status updates, non-text
                   messages and messages from the business number
                   itself get no reply. Each delivery is stored in
                   memory and appended to incoming-messages.jsonl.
  GET  /messages?key=<QUEUE_KEY>
                 - returns unacknowledged deliveries (with the reply
                   sent for each one) as JSON. 401 if the key is
                   missing or wrong.
  POST /ack      - JSON body {"id": <id>} plus the same key check as
                   /messages. Marks that delivery acknowledged.

  This module also exposes a WSGI application object named
  `application`, so it can run on PythonAnywhere as a web app
  (see wsgi.py).

Configuration (environment variables):
  PORT                      - port to bind, default 8000.
  WEBHOOK_VERIFY_TOKEN      - token Meta must send in verification.
  QUEUE_KEY                 - key required to read and acknowledge
                              deliveries.
  WHATSAPP_TOKEN            - Meta access token used to send replies.
                              Never log it, never put it in a file.
  WHATSAPP_PHONE_NUMBER_ID  - Phone Number ID the replies are sent
                              from.
  DRY_RUN                   - set to 1 to skip the real send to Meta
                              and only log the reply (for local
                              testing).
  REPLY_DELAY_SECONDS       - override for the human delay, testing
                              only. Unset means a random 5 to 12
                              seconds.

Reply rules:
  - Alarm signals, complaints, medical questions, appointment changes
    or cancellations, and requests to talk to a person are escalated:
    the bot says it passes the conversation to the team or doctor
    instead of answering, and gives the urgent message from the PDF
    when the signal is an alarm.
  - A message mentioning a service gets that service, its price in
    euros from the PDF, and asks for a day and time.
  - Botox prices depend on women or men and on the number of zones.
    Women are given first when the message does not say; men prices
    are noted as different.
  - A plain greeting gets the Dr. Uriburu greeting and asks which
    treatment the patient is interested in.
  - Anything else gets a reply saying the clinic will confirm it,
    and asks which treatment, day and time, without inventing a price.
  - Replies are short, 2 to 4 lines, in Spanish, always as
    Dr. Uriburu.
"""
import json
import os
import random
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_FILE = os.path.join(BASE_DIR, "incoming-messages.jsonl")
GRAPH_BASE = "https://graph.facebook.com/v21.0"
BUSINESS_NUMBER = "34684733362"
RESET_AFTER = timedelta(hours=24)

# ---------------------------------------------------------------------------
# Services from the PDF knowledge base (prices in euros, 9 December 2026).
# Each entry: display name, list of normalised keyword phrases, short
# reply body (without the greeting, which is added by generate_reply).
# ---------------------------------------------------------------------------
SERVICES = [
    {
        "name": "Sculptra (glúteos)",
        "keywords": ["sculptra gluteos", "gluteos"],
        "reply": "Sculptra en glúteos cuesta 760 € por sesión, siempre con 2 viales.",
    },
    {
        "name": "Mesoterapia capilar",
        "keywords": ["mesoterapia capilar", "mesoterapia pelo", "mesoterapia cabello"],
        "reply": "La mesoterapia capilar ayuda a frenar la caída y a estimular el crecimiento. La sesión cuesta 180 €, el pack de 6, 840 €, y el de 12, 1.440 €. ¿Desde cuándo notas la caída?",
    },
    {
        "name": "PRP capilar",
        "keywords": ["prp capilar", "plasma capilar"],
        "reply": "El PRP capilar cuesta 140 € por sesión en pack de 6 o 12. ¿Desde cuándo notas la caída?",
    },
    {
        "name": "Skinbooster",
        "keywords": ["skinbooster", "hidratacion profunda", "hidratacion con hialuronico", "glow", "piel de cristal"],
        "reply": "El Skinbooster hidrata tu piel desde dentro y mejora su luminosidad y textura, sin cambiar tus rasgos. Cuesta 290 € por sesión.",
    },
    {
        "name": "Polinucleótidos",
        "keywords": ["polinucleotidos", "polinucleotido", "adn de salmon", "piel jugosa", "bioestimulacion de ojeras"],
        "reply": "Los polinucleótidos regeneran tu piel desde dentro, de forma progresiva y natural. La sesión cuesta 330 € y el pack de 3, 900 €, con un Skinbooster de regalo.",
    },
    {
        "name": "Sculptra",
        "keywords": ["sculptra", "bioestimulador", "acido poli l lactico", "lifting sin cirugia"],
        "reply": "Sculptra estimula tu propio colágeno para mejorar la firmeza de forma progresiva. La sesión cuesta 450 €, el pack de 2, 860 €, y el de 3, 1.200 €.",
    },
    {
        "name": "Julaine",
        "keywords": ["julaine", "julaine"],
        "reply": "Julaine estimula tu propio colágeno y no necesita masaje después. La sesión cuesta 650 €.",
    },
    {
        "name": "Mesoterapia",
        "keywords": ["mesoterapia", "vitaminas en la cara", "coctel de vitaminas", "celulitis"],
        "reply": "La mesoterapia consiste en microinyecciones de vitaminas y ácido hialurónico. Cuesta 150 € por sesión y se suelen hacer entre 3 y 5. ¿Te interesa para la cara o para el cuerpo?",
    },
    {
        "name": "Peeling",
        "keywords": ["peeling", "peeling quimico", "exfoliacion", "melasma", "rosacea"],
        "reply": "El peeling renueva tu piel y ayuda a atenuar manchas e imperfecciones. Cuesta 95 € por sesión.",
    },
    {
        "name": "PRP",
        "keywords": ["prp", "plasma rico en plaquetas", "plasma", "vampire facial"],
        "reply": "El PRP usa tu propia sangre para regenerar tu piel. La sesión cuesta 250 € y el pack de 3, 600 €. ¿Lo quieres para la piel o para el cabello?",
    },
    {
        "name": "Labios",
        "keywords": ["labios", "relleno de labios", "aumento de labios", "russian lips"],
        "reply": "Los labios con ácido hialurónico hidratan y definen sin perder naturalidad. Cuestan 290 €. ¿Qué te gustaría mejorar de tus labios?",
    },
    {
        "name": "Rinomodelación",
        "keywords": ["rinomodelacion", "nariz sin cirugia", "rinoplastia sin cirugia", "caballete", "giba"],
        "reply": "La rinomodelación mejora la forma de tu nariz sin cirugía. Cuesta 320 €.",
    },
    {
        "name": "Ojeras",
        "keywords": ["ojeras", "relleno de ojeras", "ojera hundida", "surco lagrimal", "valle de lagrimas"],
        "reply": "El relleno de ojeras recupera el volumen y te da un aspecto más descansado. Cuesta 320 €. ¿Tu ojera es más hundida, oscura o con bolsa?",
    },
    {
        "name": "Pómulos, mentón y mandíbula",
        "keywords": ["pomulos", "menton", "mandibula", "arco mandibular", "jawline", "barbilla", "mejillas", "malar"],
        "reply": "Con ácido hialurónico se pueden realzar pómulos, mentón o mandíbula. Cuesta 290 € por vial y la cantidad se decide en la valoración. ¿Qué zona te gustaría mejorar?",
    },
    {
        "name": "Surco nasogeniano",
        "keywords": ["surco nasogeniano", "bigote chino"],
        "reply": "El surco se trata desde el pómulo y las zonas de soporte, desde 290 €.",
    },
    {
        "name": "Fosa temporal",
        "keywords": ["fosa temporal", "sienes", "sien hundida"],
        "reply": "En las sienes se infiltra ácido hialurónico para recuperar el volumen. Cuesta 290 € por vial.",
    },
    {
        "name": "Armonización facial",
        "keywords": ["armonizacion facial", "full face", "rejuvenecimiento completo", "tratamiento integral"],
        "reply": "La armonización facial equilibra tu rostro en conjunto, de forma personalizada. Empieza desde 580 € (2 viales).",
    },
    {
        "name": "Sonrisa gingival",
        "keywords": ["sonrisa gingival", "se me ve mucha encia", "sonrisa de encia"],
        "reply": "La sonrisa gingival se puede tratar con toxina, con labios o con ambos. Con toxina tiene el precio de 1 zona, con labios 290 € y combinado 390 €. El doctor decide la mejor técnica en la valoración.",
    },
    {
        "name": "Bruxismo",
        "keywords": ["bruxismo", "apretar los dientes", "rechinar", "masetero", "dolor de mandibula"],
        "reply": "Para el bruxismo aplicamos toxina en los maseteros. Cuesta 350 € e incluye una revisión a los 15–20 días.",
    },
    {
        "name": "Trapecios",
        "keywords": ["trapecios", "cervical", "barbie botox", "tension en los hombros"],
        "reply": "Los trapecios cuestan 350 € con 1 vial o 600 € con 2.",
    },
    {
        "name": "Hiperhidrosis",
        "keywords": ["hiperhidrosis", "sudoracion excesiva", "sudor en axilas", "manos que sudan", "sudor en los pies"],
        "reply": "La toxina es muy eficaz para reducir el exceso de sudoración. Cada vial cuesta 350 € y el doctor decide cuántos hacen falta. ¿En qué zona te ocurre?",
    },
    {
        "name": "Valoración",
        "keywords": ["valoracion", "valoracion presencial", "cita de valoracion", "consulta de valoracion"],
        "reply": "La valoración con el doctor es gratuita y dura unos 30 minutos. Para confirmarla te pedimos una reserva de 30 €, que se te devuelve al asistir o se descuenta del tratamiento. ¿Qué día y a qué hora te viene bien?",
    },
    {
        "name": "Revisión",
        "keywords": ["revision de tratamiento", "revision"],
        "reply": "La revisión a los 15–20 días está incluida, con retoque sin coste si hace falta. ¿Qué día te viene bien?",
    },
]

BOTOX_KEYWORDS = [
    "botox", "toxina botulinica", "toxina", "neuromodulador",
    "arrugas de la frente", "frente", "entrecejo", "patas de gallo",
    "baby botox", "botox preventivo", "arrugas",
]
BOTOX_WOMEN = {1: 220, 2: 270, 3: 320}
BOTOX_MEN = {1: 250, 2: 300, 3: 350}

ALARM_KEYWORDS = [
    "vision borrosa", "perdida de vision", "no veo", "no puedo ver",
    "dificultad para respirar", "no puedo respirar", "no puedo tragar",
    "dificultad para tragar", "dificultad para hablar",
    "hinchazon de garganta", "hinchazon de labios", "hinchazon de lengua",
    "piel blanca", "piel palida", "piel grisea", "piel fria",
    "dolor intenso", "ampollas", "costras", "fiebre", "pus",
    "bultos duros", "parpado caido", "vision doble", "ronchas",
]
COMPLAINT_KEYWORDS = [
    "no me gusta el resultado", "no estoy contenta", "no estoy contento",
    "devolucion", "reembolso", "quiero reclamar", "queja",
    "no me gusta como quedo", "no me gusta como ha quedado",
]
MEDICAL_KEYWORDS = [
    "embarazada", "embarazo", "lactancia", "dando el pecho",
    "alergia", "anticoagulante", "roacutan", "isotretinoina",
    "quimioterapia", "miastenia", "autoinmune", "medicacion",
    "medicamento", "enfermedad",
]
ESCALATE_KEYWORDS = [
    "hablar con una persona", "hablar con el doctor", "quiero hablar con alguien",
    "pasame con una persona", "atencion humana", "quiero hablar con una persona",
    "cambiar mi cita", "cancelar mi cita", "cambiar la cita",
    "cancelar la cita", "mover mi cita", "cambiar la hora",
]
URGENT_REPLY = (
    "Gracias por avisar. Lo que describes tiene que verlo el doctor cuanto antes. "
    "Ahora mismo aviso al equipo médico para que te contacten. Si no recibes respuesta "
    "en los próximos minutos, llama al +34 684 73 33 62. Si tienes dificultad para "
    "respirar, hinchazón de la garganta o cambios en la visión, llama ya al 112 o "
    "acude a urgencias."
)
COMPLAINT_REPLY = (
    "Siento que no estés contenta/o con el resultado; es importante para nosotros. "
    "Le paso tu mensaje al doctor para que lo revise y te proponga una revisión. "
    "¿Me puedes enviar una foto de cómo lo ves ahora y decirme qué día te hiciste el tratamiento?"
)
MEDICAL_REPLY = (
    "Gracias por contármelo, es importante. Esa información la tiene que valorar el "
    "doctor en la consulta, antes de cualquier tratamiento, para decidir qué es seguro "
    "en tu caso. ¿Quieres que te reserve la valoración y se lo dejamos anotado?"
)
HUMAN_REPLY = (
    "Claro, te paso con el equipo para que te atiendan. En un momento te escriben. 😊"
)
PHOTO_REPLY = (
    "Gracias por la foto, se la paso al doctor para una primera orientación. El plan y "
    "el presupuesto exacto se dan en la valoración presencial."
)


def _norm(text):
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _contains_any(norm, keywords):
    return any(k in norm for k in keywords)


def _find_service(norm):
    candidates = []
    for service in SERVICES:
        for keyword in service["keywords"]:
            candidates.append((len(keyword), service))
    candidates.sort(key=lambda item: item[0], reverse=True)
    for _, service in candidates:
        if any(k in norm for k in service["keywords"]):
            return service
    return None


def _is_male(norm):
    return any(w in norm.split() for w in ("hombre", "masculino", "chico")) or "soy hombre" in norm


def _is_female(norm):
    return any(w in norm.split() for w in ("mujer", "femenina", "chica")) or "soy mujer" in norm


def _named_zones(norm):
    return [z for z in ("frente", "entrecejo", "patas de gallo") if z in norm]


def _zone_count(norm):
    if "3 zonas" in norm or "tres zonas" in norm:
        return 3
    if "2 zonas" in norm or "dos zonas" in norm:
        return 2
    if "1 zona" in norm or "una zona" in norm:
        return 1
    named = sum(1 for z in ("frente", "entrecejo", "patas de gallo")
                if z in norm)
    if named:
        return named
    return None


def _labios_reply(norm):
    """Labios: first ask what result the patient wants in their lips.

    Agustin: when the patient says they want to work on a zone, ask
    questions first. For lips: do they want more hydration, or a bit
    more height and volume? Only once they say what they want, give
    the developed info and the price. Do not give the price yet
    when they have only said 'labios'.
    """
    # If she asks specifically for the price, give it (with the info).
    if _wants_price_or_more_info(norm):
        return (
            "Perfecto. Con ácido hialurónico se pueden hidratar, definir el "
            "contorno, corregir pequeñas asimetrías y aportar un poco de "
            "volumen de forma natural. El precio es de 290 € e incluye la "
            "valoración, la aplicación y una revisión a los 15-20 días con "
            "retoque sin coste si hace falta. El resultado se ve al momento y "
            "suele durar entre 9 y 12 meses."
        )
    wants_result = _contains_any(norm, (
        "hidrat", "volumen", "altura", "definir", "contorno",
        "asimetr", "perfil", "grueso", "gruesa", "fino", "fina",
        "natural", "russian",
    ))
    if not wants_result:
        return (
            "Claro, los labios se trabajan con ácido hialurónico, "
            "siempre respetando tus proporciones y sin perder naturalidad. "
            "¿Qué resultado buscas en tus labios? ¿Buscas más hidratación, "
            "o darles un poco más de altura y volumen?"
        )
    return (
        "Perfecto. Con ácido hialurónico se pueden hidratar, definir el "
        "contorno, corregir pequeñas asimetrías y aportar un poco de "
        "volumen de forma natural. El resultado se ve al momento y suele "
        "durar entre 9 y 12 meses. ¿Quieres que te cuente más, o te paso "
        "el presupuesto?"
    )


def _wants_price_or_more_info(norm):
    """True when the patient asks for more info or specifically for the price.

    The price is only sent then, never in the first explanation.
    """
    if _contains_any(norm, ("precio", "cuesta", "cuestan", "cuanto",
                            "presupuesto", "vale", "coste", "cobran")):
        return True
    return any(p in norm for p in (
        "mas informacion", "mas info", "cuentame mas", "me interesa",
        "me gustaria saber mas", "pasame el presupuesto",
    ))


def _botox_prices(male, female):
    """Budget breakdown by zone, for the right gender."""
    if male:
        return (
            "El presupuesto, según las zonas a trabajar, en hombres es: "
            "1 zona, las patas de gallo, 250 €; 2 zonas, entrecejo y frente, "
            "300 €; y 3 zonas, entrecejo, frente y patas de gallo, 350 €. "
            "Es un poco más que en mujeres porque la musculatura masculina "
            "suele necesitar más dosis."
        )
    if female:
        return (
            "El presupuesto, según las zonas a trabajar, es: "
            "1 zona, las patas de gallo, 220 €; 2 zonas, entrecejo y frente, "
            "270 €; y 3 zonas, entrecejo, frente y patas de gallo, 320 €."
        )
    # Gender unknown: give both, labelled, so the patient sees theirs.
    return (
        "El presupuesto, según las zonas a trabajar, es: "
        "para mujeres, 1 zona, las patas de gallo, 220 €; 2 zonas, "
        "entrecejo y frente, 270 €; y 3 zonas, entrecejo, frente y "
        "patas de gallo, 320 €. Para hombres, 1 zona 250 €, 2 zonas "
        "300 € y 3 zonas 350 €, porque la musculatura masculina suele "
        "necesitar más dosis."
    )


def _botox_reply(norm, is_new):
    zones = _zone_count(norm)
    male = _is_male(norm)
    female = _is_female(norm)
    # Never introduce yourself in a treatment reply: just continue the
    # conversation like a person. The introduction only happens in the
    # pure-greeting branch of generate_reply, once per fresh conversation.
    # Agustin's zone convention: 1 zone = patas de gallo,
    # 2 zones = entrecejo y frente, 3 zones = entrecejo, frente y patas de gallo.
    zone_names = {1: "patas de gallo", 2: "entrecejo y frente",
                  3: "entrecejo, frente y patas de gallo"}
    if zones is not None:
        # Developed, human explanation, WITHOUT the price yet.
        # Agustin: the price is only sent when the patient asks for more
        # information or specifically asks for the price.
        named = _named_zones(norm)
        if len(named) == 1:
            intro = ("Te cuento un poco cómo funciona para las arrugas de %s. " % named[0])
        else:
            intro = "Te cuento un poco cómo funciona. "
        body = (
            intro +
            "La toxina botulínica relaja de forma selectiva los músculos "
            "que forman las arrugas de expresión, o sea, los que se mueven "
            "cuando gesticulas, sonríes o frunces el ceño. Al relajarlos, "
            "las líneas que ya tienes se suavizan y además ayuda a que no "
            "se marquen más con el tiempo. El resultado es natural, sin "
            "perder expresividad, no te quedas con la cara rígida. "
            "Se empieza a notar entre los 3 y 7 días, llega a su máximo "
            "hacia los 15 días y suele durar 4-6 meses. Es una sesión de "
            "unos 15-20 minutos, con unos pinchazos muy finos, y se vuelve "
            "a la rutina al momento. Incluye una revisión a los 15-20 días "
            "con retoque sin coste si hace falta."
        )
        if _wants_price_or_more_info(norm):
            return body + " " + _botox_prices(male, female)
        return body + " ¿Quieres que te cuente más, o te paso el presupuesto?"
    # Patient wants to treat wrinkles but has not said which zones yet:
    # ask which zones of the face first, each zone is handled differently.
    # Do not give the price list yet.
    return (
        "Vale, perfecto, ¿arrugas en qué zonas del rostro deseas trabajar? "
        "Por ejemplo: frente, entrecejo o patas de gallo."
    )


def _greeting(is_new):
    # Introduce yourself only once, in a fresh conversation.
    # In an ongoing conversation, do not introduce yourself again:
    # just continue the conversation like a human would.
    if is_new:
        return "Hola, qué tal, cómo estás 😊 Soy Rumba, el asistente del doctor. "
    return ""


def _is_greeting(norm):
    if "que tal" in norm:
        return True
    return any(
        word in norm.split()
        for word in ("hola", "buenas", "buenos", "tardes", "dias")
    )


def _asks_about_treatment(norm):
    words = set(norm.split())
    return bool(words & {
        "cuanto", "cuesta", "cuestan", "precio", "vale", "tratamiento",
        "tratamientos", "sesion", "sesiones",
    })


def generate_reply(text, is_new=False):
    """Reply text for one incoming patient message. Pure function.

    is_new is True when the conversation starts fresh: the patient has
    never written, or has not written for more than 24 hours.
    """
    norm = _norm(text)
    # The introduction is used ONLY in the pure-greeting branch below,
    # once per fresh conversation. Every other reply continues the
    # conversation directly, like a person, with no self-introduction.
    # (The in-memory conversation state is lost when the free host
    # restarts/sleeps, so prepending the greeting to treatment replies
    # made the bot introduce itself again on every reply after a restart.)
    if _contains_any(norm, ALARM_KEYWORDS):
        return URGENT_REPLY
    if _contains_any(norm, COMPLAINT_KEYWORDS):
        return COMPLAINT_REPLY
    if _contains_any(norm, MEDICAL_KEYWORDS):
        return MEDICAL_REPLY
    if _contains_any(norm, ESCALATE_KEYWORDS):
        return HUMAN_REPLY
    if "foto" in norm.split():
        return (
            "Gracias por la foto, se la paso al doctor para una primera orientación. "
            "El plan y el presupuesto exacto se dan en la valoración presencial."
        )
    if _contains_any(norm, BOTOX_KEYWORDS):
        return _botox_reply(norm, is_new)
    if _contains_any(norm, ("labios", "relleno de labios", "aumento de labios", "russian lips")):
        return _labios_reply(norm)
    service = _find_service(norm)
    if service is not None:
        return service["reply"]
    if _is_greeting(norm) and not _asks_about_treatment(norm):
        return _greeting(is_new) + "¿En qué te puedo ayudar?"
    return "¿Por qué tratamiento preguntas?"


_lock = threading.Lock()
_deliveries = []
_next_id = 1
_seen_message_ids = set()
_last_activity = {}
_human_takeover_until = {}


def _now():
    return datetime.now(timezone.utc)


def _now_iso():
    return _now().isoformat()


def _env(name):
    return os.environ.get(name, "").strip()


def _verify_token():
    return _env("WEBHOOK_VERIFY_TOKEN")


def _queue_key():
    return _env("QUEUE_KEY")


def _human_delay_seconds():
    override = _env("REPLY_DELAY_SECONDS")
    if override:
        try:
            return max(0.0, float(override))
        except ValueError:
            pass
    return random.uniform(5, 12)


def _is_new_conversation(sender):
    with _lock:
        last = _last_activity.get(sender)
    if last is None:
        return True
    return (_now() - last) > RESET_AFTER


def _is_human_takeover(sender):
    with _lock:
        until = _human_takeover_until.get(sender)
    return until is not None and _now() < until


def _load_last_activity_from_log():
    """Restore conversation state after a host restart/sleep.

    _last_activity lives in memory and is lost when the free host
    restarts, which made every patient look like a brand-new
    conversation. The log file (incoming-messages.jsonl) survives on
    disk, so rebuild last-activity times from the stored deliveries.
    """
    try:
        with open(LOG_FILE) as f:
            lines = f.readlines()
    except OSError:
        return
    for line in lines:
        try:
            record = json.loads(line)
        except ValueError:
            continue
        data = record.get("delivery")
        if not isinstance(data, dict):
            continue
        received = record.get("received_at")
        try:
            when = datetime.fromisoformat(received) if received else None
        except ValueError:
            when = None
        if when is None:
            continue
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        for sender, _msg_id, _text in _extract_text_messages(data):
            with _lock:
                if sender not in _last_activity or when > _last_activity[sender]:
                    _last_activity[sender] = when


def _send_whatsapp(to, text):
    """Send one text message. Returns (ok, message_id or error).

    A single attempt only, no retry loop. In DRY_RUN mode no request is
    made to Meta; the reply is only recorded. The token is never logged.
    """
    if _env("DRY_RUN") == "1":
        return True, None
    token = _env("WHATSAPP_TOKEN")
    phone_id = _env("WHATSAPP_PHONE_NUMBER_ID")
    if not token or not phone_id:
        return False, "missing WHATSAPP_TOKEN or WHATSAPP_PHONE_NUMBER_ID"
    body = json.dumps({
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to,
        "type": "text",
        "text": {"preview_url": False, "body": text},
    }).encode()
    req = urllib.request.Request(
        "%s/%s/messages" % (GRAPH_BASE, phone_id), data=body, method="POST"
    )
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode())
        messages = data.get("messages") or []
        if messages and messages[0].get("id"):
            return True, messages[0]["id"]
        return False, "unexpected response from Meta"
    except urllib.error.HTTPError as e:
        try:
            detail = e.read().decode(errors="replace")
        except Exception:
            detail = "HTTP %s" % e.code
        return False, detail[:500]
    except Exception as e:
        return False, str(e)[:500]


def _extract_text_messages(data):
    """Yield (from_number, message_id, text) for incoming text messages."""
    try:
        entries = data.get("entry") or []
    except AttributeError:
        return
    for entry in entries:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            if change.get("field") != "messages":
                continue
            for msg in value.get("messages") or []:
                if msg.get("type") != "text":
                    continue
                text = ((msg.get("text") or {}).get("body") or "").strip()
                if not text:
                    continue
                sender = (msg.get("from") or "").lstrip("+")
                if sender == BUSINESS_NUMBER:
                    continue
                yield sender, msg.get("id"), text


# Restore conversation state from the log file after import, once
# _extract_text_messages exists. See _load_last_activity_from_log.
_load_last_activity_from_log()


def _extract_human_takeovers(data):
    """Yield customer numbers where the business replied manually.

    A message in the webhook whose sender is the business number itself
    means Agustin (or the team) replied manually in that conversation.
    The customer is taken from the contacts list of the same change.
    """
    try:
        entries = data.get("entry") or []
    except AttributeError:
        return
    for entry in entries:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            if change.get("field") != "messages":
                continue
            contacts = value.get("contacts") or []
            customer = None
            if contacts:
                customer = (contacts[0].get("wa_id") or "").lstrip("+")
            for msg in value.get("messages") or []:
                sender = (msg.get("from") or "").lstrip("+")
                if sender == BUSINESS_NUMBER and customer:
                    yield customer


def _batch_wait_seconds():
    """How long to wait for the patient to finish writing.

    Patients often send several short messages in a row. Replying to
    each one separately spams them with one reply per message. Instead
    the bot collects all messages from a sender for this long after
    their last message, then sends ONE reply based on all of them.
    Default 120 seconds (2 minutes); override with BATCH_WAIT_SECONDS.
    """
    override = _env("BATCH_WAIT_SECONDS")
    if override:
        try:
            return max(10.0, float(override))
        except ValueError:
            pass
    return 120.0


# Pending message batches, one per sender: {"texts": [...],
# "is_new": bool, "entry": first delivery entry, "timer": Timer}.
_pending_batches = {}
# One conversation is answered at a time: only one reply is ever sent
# at once, so conversations never overlap or mix.
_send_lock = threading.Lock()


def _flush_batch(sender):
    """Send one reply for a collected batch of messages from a sender.

    One conversation at a time: a global send lock makes sure the bot
    never sends replies to two conversations at once, so each
    conversation is answered on its own, in turn.
    """
    with _send_lock:
        _flush_batch_locked(sender)


def _flush_batch_locked(sender):
    with _lock:
        batch = _pending_batches.pop(sender, None)
    if not batch or not batch["texts"]:
        return
    combined = " ".join(batch["texts"])
    reply_text = generate_reply(combined, is_new=batch["is_new"])
    ok, result = _send_whatsapp(sender, reply_text)
    reply = {
        "to": sender,
        "text": reply_text,
        "sent": bool(ok),
        "dry_run": _env("DRY_RUN") == "1",
    }
    if ok and result:
        reply["message_id"] = result
    if not ok:
        reply["error"] = result
    entry = batch["entry"]
    with _lock:
        entry.setdefault("replies", []).append(reply)
        entry["reply"] = reply
    try:
        with open(LOG_FILE, "a") as f:
            f.write(json.dumps(
                {"id": entry["id"], "reply": reply},
                ensure_ascii=False) + "\n")
    except OSError:
        pass


def _process_delivery(entry):
    """Collect one delivery into its sender's batch; reply once, later.

    Never replies immediately and never replies once per message: each
    incoming text is added to the sender's pending batch and the
    2-minute timer restarts, so the bot only answers after the patient
    has stopped writing, with a single reply based on all their
    messages together.

    Paused (Agustin, 9 December 2026): while BOT_PAUSED=1 in the
    environment, the bot stores incoming messages but sends no reply
    at all, so no patient gets an answer until the replies are
    improved and Agustin says to resume.
    """
    data = entry["delivery"]
    now = _now()
    for customer in _extract_human_takeovers(data):
        with _lock:
            _human_takeover_until[customer] = now + RESET_AFTER
    if _env("BOT_PAUSED") == "1":
        for sender, msg_id, text in _extract_text_messages(data):
            with _lock:
                if msg_id and msg_id in _seen_message_ids:
                    continue
                if msg_id:
                    _seen_message_ids.add(msg_id)
                _last_activity[sender] = now
            reply = {
                "to": sender,
                "text": None,
                "sent": False,
                "skipped": "paused",
                "dry_run": _env("DRY_RUN") == "1",
            }
            with _lock:
                entry.setdefault("replies", []).append(reply)
                entry["reply"] = reply
        return
    for customer in _extract_human_takeovers(data):
        with _lock:
            _human_takeover_until[customer] = now + RESET_AFTER
    for sender, msg_id, text in _extract_text_messages(data):
        with _lock:
            if msg_id and msg_id in _seen_message_ids:
                continue
            if msg_id:
                _seen_message_ids.add(msg_id)
        is_new = _is_new_conversation(sender)
        with _lock:
            _last_activity[sender] = now
        if _is_human_takeover(sender):
            reply = {
                "to": sender,
                "text": None,
                "sent": False,
                "skipped": "human_takeover",
                "dry_run": _env("DRY_RUN") == "1",
            }
            with _lock:
                entry.setdefault("replies", []).append(reply)
                entry["reply"] = reply
            continue
        with _lock:
            batch = _pending_batches.get(sender)
            if batch is None:
                batch = {"texts": [], "is_new": is_new, "entry": entry,
                         "timer": None}
                _pending_batches[sender] = batch
            batch["texts"].append(text)
            old_timer = batch["timer"]
            timer = threading.Timer(
                _batch_wait_seconds(), _flush_batch, args=(sender,))
            timer.daemon = True
            batch["timer"] = timer
        if old_timer is not None:
            old_timer.cancel()
        timer.start()


def _store_delivery(data):
    global _next_id
    with _lock:
        entry = {
            "id": _next_id,
            "received_at": _now_iso(),
            "acknowledged": False,
            "delivery": data,
            "replies": [],
            "reply": None,
        }
        _next_id += 1
        _deliveries.append(entry)
    try:
        with open(LOG_FILE, "a") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass
    return entry


def dispatch_get(path, query):
    """Core GET handler. Returns (status, content_type, body_bytes)."""
    if path == "/health":
        return 200, "text/plain", b"ok"
    if path == "/webhook":
        mode = query.get("hub.mode", [""])[0]
        token = query.get("hub.verify_token", [""])[0]
        challenge = query.get("hub.challenge", [""])[0]
        expected = _verify_token()
        if mode == "subscribe" and expected and token == expected and challenge:
            return 200, "text/plain", challenge.encode()
        return 403, "text/plain", b"forbidden"
    if path == "/messages":
        expected = _queue_key()
        given = query.get("key", [""])[0]
        if not expected or given != expected:
            return 401, "text/plain", b"unauthorized"
        with _lock:
            pending = [d for d in _deliveries if not d["acknowledged"]]
        return 200, "application/json", json.dumps(
            {"messages": pending}, ensure_ascii=False).encode()
    return 404, "text/plain", b"not found"


def dispatch_post(path, query, raw):
    """Core POST handler. Returns (status, content_type, body_bytes)."""
    try:
        data = json.loads(raw.decode() or "{}")
    except Exception:
        data = {"_raw": raw.decode(errors="replace")}
    if path == "/webhook":
        entry = _store_delivery(data)
        threading.Thread(
            target=_process_delivery, args=(entry,), daemon=True).start()
        return 200, "text/plain", b"EVENT_RECEIVED"
    if path == "/ack":
        expected = _queue_key()
        given = query.get("key", [""])[0]
        if not expected or given != expected:
            return 401, "text/plain", b"unauthorized"
        ack_id = data.get("id")
        with _lock:
            for entry in _deliveries:
                if entry["id"] == ack_id:
                    entry["acknowledged"] = True
                    return 200, "application/json", json.dumps(
                        {"ok": True, "id": ack_id}).encode()
        return 404, "application/json", json.dumps(
            {"ok": False, "error": "not found"}).encode()
    return 404, "text/plain", b"not found"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _respond(self, code, content_type, body):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        code, ctype, body = dispatch_get(parsed.path, parse_qs(parsed.query))
        self._respond(code, ctype, body)

    def do_POST(self):
        parsed = urlparse(self.path)
        length = int(self.headers.get("Content-Length", 0) or 0)
        raw = self.rfile.read(length) if length else b"{}"
        code, ctype, body = dispatch_post(parsed.path, parse_qs(parsed.query), raw)
        self._respond(code, ctype, body)


def application(environ, start_response):
    """WSGI entry point (PythonAnywhere)."""
    method = environ.get("REQUEST_METHOD", "GET")
    path = environ.get("PATH_INFO", "/")
    query = parse_qs(environ.get("QUERY_STRING", ""))
    if method == "GET":
        code, ctype, body = dispatch_get(path, query)
    elif method == "POST":
        try:
            length = int(environ.get("CONTENT_LENGTH", "0") or "0")
        except ValueError:
            length = 0
        raw = environ["wsgi.input"].read(length) if length else b"{}"
        code, ctype, body = dispatch_post(path, query, raw)
    else:
        code, ctype, body = 404, "text/plain", b"not found"
    status_text = {200: "OK", 401: "Unauthorized", 403: "Forbidden",
                   404: "Not Found"}.get(code, "OK")
    start_response("%d %s" % (code, status_text),
                   [("Content-Type", ctype),
                    ("Content-Length", str(len(body)))])
    return [body]


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
