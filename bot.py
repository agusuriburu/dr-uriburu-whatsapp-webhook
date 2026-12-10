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

Human delay rule (Agustin, 9 December 2026, updated 10 December
2026): never reply to a patient instantly, but reply in about
10-15 seconds. The bot waits 12 seconds after the patient's last
message (batching their short messages together) before sending
one reply, so it looks human and not like a robot, and not so
slow that the conversation has moved on.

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

Reply rules (Agustin, 9 December 2026, voice simulation):
  - TONE (Agustin, 9 December 2026): replies must understand the
    context of the conversation and flow like a person with sales
    skill - interested in the patient, generating interest, not
    talking like a machine. Each reply follows the patient's rhythm:
    answer what they actually said, keep it warm and natural, ask
    the next question only when it follows from what they said.
  - Each treatment is answered in its own context, never generic and
    never mixed with another treatment. A Botox question is never
    answered with lip hydration, and vice versa. Every reply uses
    only that treatment's mechanism and active ingredient from the
    PDF: toxin Azzalure relaxes muscles; hyaluronic acid Teoxane and
    Vivacy gives volume/support/hydration; Sculptra and Julaine are
    collagen biostimulators; polinucleótidos regenerate; Skinbooster
    hydrates; PRP uses the patient's own blood; mesotherapy is
    microinjections; peeling renews with acids.
  - Investigate first: when the zone or result matters, ask the
    specific question before giving developed info (zone, result
    wanted, area, since when...). The first developed explanation
    has NO price and ends "¿Quieres que te cuente más, o te paso el
    presupuesto?" The price/budget is given only when the patient
    asks for more info or specifically asks the price.
  - Labios, exact flow: first reply explains the treatment and asks
    what result they want; once they say the result, ONLY "Todo eso
    te lo explica el doctor antes de realizar el tratamiento,
    haciendo una valoración. ¿Te has realizado el tratamiento
    anteriormente o sería tu primera vez?" (never mention 30
    minutes); price asked directly gives the 290 € reply with the
    15-20 day review.
  - Botox zones question is exactly: "Vale, perfecto, ¿qué zonas del
    rostro te gustaría trabajar o qué cosas te están molestando? Por
    ejemplo: frente, entrecejo o patas de gallo." Never say
    "arrugas" in that question.
  - Availability flow (Agustin, 9 December 2026): when the patient
    says which month or day they want, ask "¿Prefieres por las
    mañanas o por las tardes?" BEFORE offering days or times. Only
    after they pick mornings or afternoons, ask which day suits
    them; the bot cannot check Docfav live, so once day and
    morning/afternoon are known it passes the preference to the team
    to confirm the slot. Never offer a specific day or time itself.
  - Per-sender context: a price-only message ("¿me podrías decir el
    precio por favor?") or a follow-up ("vale", "en qué consiste?")
    is answered in the context of the treatment already discussed,
    never with the fallback. generate_reply takes the sender's
    context {"topic", "stage"} and returns the updated context.
  - Alarm signals, complaints, medical questions, appointment changes
    or cancellations, and requests to talk to a person are escalated:
    the bot says it passes the conversation to the team or doctor
    instead of answering, and gives the urgent message from the PDF
    when the signal is an alarm.
  - Botox prices depend on women or men and on the number of zones.
    Women are given first when the message does not say; men prices
    are noted as different.
  - A plain greeting gets the Dr. Uriburu greeting and asks which
    treatment the patient is interested in.
  - Anything else gets "¿Por qué tratamiento preguntas?" Never say
    "Te confirmo eso con la clínica y te digo". Never ask for a
    day/time except when the patient asks availability or shows
    interest in booking a valoración.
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
        "ask": None,
        "info": (
            "Sculptra es un bioestimulador de colágeno: no rellena al momento, "
            "sino que hace que tu piel produzca su propio colágeno. En los "
            "glúteos mejora la firmeza y la calidad de la piel de forma "
            "gradual y natural. El resultado se va notando desde las 4-6 "
            "semanas y llega a su máximo hacia los 3-6 meses."
        ),
        "price": (
            "En glúteos, Sculptra cuesta 760 € por sesión, siempre con "
            "2 viales por sesión."
        ),
    },
    {
        "name": "Mesoterapia capilar",
        "keywords": ["mesoterapia capilar", "mesoterapia pelo", "mesoterapia cabello"],
        "ask": "¿Desde cuándo notas la caída?",
        "info": (
            "La mesoterapia capilar son microinyecciones en el cuero "
            "cabelludo para frenar la caída y estimular el crecimiento del "
            "cabello. En cada sesión el doctor formula la medicación según "
            "tu caso, después de valorar la causa de la caída. Se suelen "
            "hacer entre 6 y 12 sesiones."
        ),
        "price": (
            "La mesoterapia capilar cuesta 180 € la sesión individual, "
            "840 € el pack de 6 y 1.440 € el pack de 12."
        ),
    },
    {
        "name": "PRP capilar",
        "keywords": ["prp capilar", "plasma capilar"],
        "ask": "¿Desde cuándo notas la caída?",
        "info": (
            "El PRP capilar usa tu propia sangre: se procesa para obtener "
            "el plasma rico en plaquetas, con tus propios factores de "
            "crecimiento, y se aplica con microinyecciones en el cuero "
            "cabelludo para estimular la reparación y el crecimiento del "
            "cabello. Como se usa material tuyo, el riesgo de alergia es "
            "muy bajo. Antes hay que valorar la causa de la caída."
        ),
        "price": (
            "El PRP capilar cuesta 140 € por sesión, en packs de 6 o 12 "
            "sesiones, una al mes."
        ),
    },
    {
        "name": "Skinbooster",
        "keywords": ["skinbooster", "hidratacion profunda", "hidratacion con hialuronico", "glow", "piel de cristal"],
        "ask": (
            "¿Qué es lo que más notas en tu piel últimamente? ¿Falta de "
            "hidratación, de luminosidad, o algo de textura?"
        ),
        "info": (
            "El Skinbooster es un tratamiento con ácido hialurónico que "
            "hidrata la piel desde dentro y mejora su luminosidad, "
            "elasticidad y textura, sin aportar volumen ni cambiar tus "
            "rasgos. Se hace con pequeñas microinyecciones en rostro, "
            "cuello, escote o manos, y no necesita recuperación. Los "
            "resultados se notan desde los primeros días y siguen "
            "mejorando las semanas siguientes."
        ),
        "price": (
            "El Skinbooster cuesta 290 € por sesión. Normalmente se hace "
            "1 sesión, con mantenimiento cada 4-6 meses."
        ),
    },
    {
        "name": "Polinucleótidos",
        "keywords": ["polinucleotidos", "polinucleotido", "adn de salmon", "piel jugosa", "bioestimulacion de ojeras"],
        "ask": "¿Es para el rostro, el contorno de ojos o el cuello?",
        "info": (
            "Los polinucleótidos son fragmentos de ADN purificados que "
            "ayudan a regenerar la piel desde el interior. Mejoran su "
            "calidad, hidratación, elasticidad y luminosidad de forma "
            "progresiva y natural, sin modificar tus rasgos. Se aplican "
            "con microinyecciones y el efecto se nota más a partir de la "
            "segunda sesión. Si tienes alergia al pescado, coméntaselo "
            "al doctor en la valoración."
        ),
        "price": (
            "Los polinucleótidos cuestan 330 € la sesión individual y "
            "300 € por sesión en pack. El pack de 3 son 900 € e incluye "
            "1 Skinbooster de regalo. Lo habitual es un pack de 3 "
            "sesiones, una al mes."
        ),
    },
    {
        "name": "Sculptra",
        "keywords": ["sculptra", "bioestimulador", "acido poli l lactico", "lifting sin cirugia"],
        "ask": "¿Qué es lo que más notas, flacidez o pérdida de volumen?",
        "info": (
            "Sculptra es un bioestimulador de colágeno con ácido "
            "poli-L-láctico: no rellena al momento, sino que hace que tu "
            "piel produzca su propio colágeno. Consigue un rejuvenecimiento "
            "progresivo, más elasticidad y un aspecto más firme, sobre todo "
            "en el tercio medio e inferior de la cara y en el contorno. "
            "Los efectos empiezan a notarse a las 4-6 semanas, llegan a su "
            "máximo hacia los 3-6 meses y pueden mantenerse unos 2 años. "
            "Después es muy importante hacer el masaje con la pauta 5-5-5: "
            "5 minutos, 5 veces al día, durante 5 días."
        ),
        "price": (
            "Sculptra cuesta 450 € la sesión, 860 € el pack de 2 y "
            "1.200 € el pack de 3, con las revisiones incluidas. Se "
            "suelen hacer 2 o 3 sesiones separadas 6-8 semanas."
        ),
    },
    {
        "name": "Julaine",
        "keywords": ["julaine", "julaine"],
        "ask": "¿Qué es lo que más te gustaría mejorar, la firmeza o la flacidez?",
        "info": (
            "Julaine es un bioestimulador de colágeno: igual que Sculptra, "
            "hace que tu piel produzca su propio colágeno para mejorar la "
            "firmeza, la flacidez y la calidad de la piel de forma "
            "progresiva. Es una molécula más nueva, muy bien tolerada, y "
            "no necesita masaje después. El resultado se ve a partir de "
            "los 3 meses, a medida que tu piel produce colágeno nuevo."
        ),
        "price": (
            "Julaine cuesta 650 € por sesión. Se suelen hacer 1 o 2 "
            "sesiones, según tu piel y lo que quieras conseguir."
        ),
    },
    {
        "name": "Mesoterapia",
        "keywords": ["mesoterapia", "vitaminas en la cara", "coctel de vitaminas", "celulitis"],
        "ask": "¿Te interesa para la cara o para el cuerpo?",
        "info": (
            "La mesoterapia consiste en microinyecciones de vitaminas, "
            "minerales, aminoácidos y ácido hialurónico directamente en "
            "la piel. Los principios activos se eligen según tu objetivo. "
            "En la cara hidrata y nutre en profundidad, mejora la "
            "luminosidad, la firmeza y la textura. En el cuerpo mejora la "
            "firmeza y la elasticidad, y ayuda con la celulitis "
            "localizada. No es un tratamiento para perder peso."
        ),
        "price": (
            "La mesoterapia facial y la corporal cuestan 150 € por "
            "sesión y se suelen hacer entre 3 y 5 sesiones, según el "
            "objetivo."
        ),
    },
    {
        "name": "Peeling",
        "keywords": ["peeling", "peeling quimico", "exfoliacion", "melasma", "rosacea"],
        "ask": (
            "¿Qué te gustaría mejorar con el peeling, las manchas, la "
            "textura o el tono de la piel?"
        ),
        "info": (
            "El peeling consiste en aplicar ácidos sobre la piel para "
            "exfoliarla y renovarla. Ayuda a atenuar manchas, líneas "
            "finas e imperfecciones y a unificar el tono. Tenemos "
            "distintos peelings según el objetivo: para rosácea, para "
            "manchas de melasma o para renovar la piel. Después puede "
            "haber enrojecimiento, tirantez y descamación fina unos días, "
            "y la protección solar alta es obligatoria."
        ),
        "price": (
            "El peeling cuesta 95 € por sesión, en todos los tipos, y "
            "el número de sesiones se define en la consulta."
        ),
    },
    {
        "name": "PRP",
        "keywords": ["prp", "plasma rico en plaquetas", "plasma", "vampire facial"],
        "ask": "¿Lo quieres para la piel o para el cabello?",
        "info": (
            "El PRP es un tratamiento regenerativo que usa tu propia "
            "sangre: se procesa para obtener el plasma rico en plaquetas, "
            "con tus propios factores de crecimiento, y se aplica con "
            "microinyecciones. Estimula el colágeno y la elastina, y "
            "mejora la firmeza, la luminosidad y la textura de la piel. "
            "En piel se usa en rostro, cuello y escote. Como se usa "
            "material tuyo, el riesgo de alergia es muy bajo. No hace "
            "falta ninguna preparación previa."
        ),
        "price": (
            "El PRP facial cuesta 250 € por sesión y 600 € el pack de 3. "
            "Se suele hacer un pack de 3 sesiones, una al mes."
        ),
    },
    {
        "name": "Labios",
        "keywords": ["labios", "relleno de labios", "aumento de labios", "russian lips"],
        "ask": (
            "Para labios, te explico cómo es el tratamiento y según qué "
            "resultados quieras buscar, te cuento un poco qué producto "
            "utilizaríamos. ¿Qué resultado buscas en tus labios? ¿Buscas "
            "más hidratación, o darles un poco más de altura y volumen?"
        ),
        "info": (
            "Los labios se trabajan con ácido hialurónico de las marcas "
            "Teoxane y Vivacy, para hidratar, definir el contorno, "
            "corregir pequeñas asimetrías y aportar un poco de volumen "
            "sin perder naturalidad, siempre respetando tus proporciones. "
            "El resultado se ve al momento y suele durar entre 9 y 12 "
            "meses."
        ),
        "price": (
            "El tratamiento tiene un valor de 290 euros e incluye una "
            "cita de revisión a los 15 o 20 días, en la cual si el labio "
            "lo permite podemos colocar más."
        ),
    },
    {
        "name": "Rinomodelación",
        "keywords": ["rinomodelacion", "nariz sin cirugia", "rinoplastia sin cirugia", "caballete", "giba"],
        "ask": (
            "¿Qué es lo que te gustaría mejorar de tu nariz, el "
            "caballete, la punta o la simetría?"
        ),
        "info": (
            "La rinomodelación es un tratamiento sin cirugía con ácido "
            "hialurónico que mejora la forma y la armonía de la nariz: "
            "disimula un pequeño caballete, corrige asimetrías o da "
            "definición, con un resultado natural y equilibrado. No "
            "reduce el tamaño de la nariz: añade producto en puntos "
            "concretos para que el perfil se vea más recto y armónico. "
            "Se hace en consulta y casi no requiere recuperación."
        ),
        "price": (
            "La rinomodelación cuesta 320 € e incluye la valoración, el "
            "procedimiento y una revisión a los 15-20 días. También "
            "incluye un retoque sin coste a los 3 meses, si el doctor lo "
            "ve necesario. Dura como mínimo 12 meses y suele durar más."
        ),
    },
    {
        "name": "Ojeras",
        "keywords": ["ojeras", "relleno de ojeras", "ojera hundida", "surco lagrimal", "valle de lagrimas"],
        "ask": "¿La tuya es más hundida, oscura o con bolsa?",
        "info": (
            "El relleno de ojeras con ácido hialurónico está indicado "
            "sobre todo cuando la ojera está hundida: recupera el volumen "
            "perdido, hidrata y da un aspecto más descansado. Si predomina "
            "la pigmentación o las bolsas, el tratamiento puede ser otro, "
            "por eso antes valoramos la zona. El resultado se ve desde el "
            "primer momento."
        ),
        "price": (
            "El relleno de ojeras cuesta 320 € y dura como mínimo unos "
            "12 meses."
        ),
    },
    {
        "name": "Pómulos, mentón y mandíbula",
        "keywords": ["pomulos", "menton", "mandibula", "arco mandibular", "jawline", "barbilla", "mejillas", "malar"],
        "ask": "¿Qué zona te gustaría mejorar, los pómulos, el mentón o la mandíbula?",
        "info": (
            "Con ácido hialurónico se pueden realzar pómulos, mentón o "
            "mandíbula para mejorar las proporciones del rostro, dar "
            "estructura y definición. Los pómulos dan soporte al tercio "
            "medio, levantan y suavizan el surco nasogeniano. El mentón "
            "proyecta el perfil y equilibra nariz y labios. La mandíbula "
            "define el contorno. El resultado se ve al momento."
        ),
        "price": (
            "Pómulos, mentón o mandíbula cuestan 290 € por vial; la "
            "cantidad se decide en la valoración. Suele durar como "
            "mínimo 12 meses, y habitualmente se usa 1 o 2 viales por "
            "zona."
        ),
    },
    {
        "name": "Surco nasogeniano",
        "keywords": ["surco nasogeniano", "bigote chino"],
        "ask": None,
        "info": (
            "El surco nasogeniano normalmente no se rellena directamente. "
            "Se trata en zonas estratégicas como el pómulo y la base de "
            "la nariz, devolviendo volumen y soporte, y así el surco se "
            "atenúa de forma natural. Si solo se rellenara la línea, el "
            "resultado podría verse pesado; tratar la causa da un "
            "resultado más armónico."
        ),
        "price": (
            "El surco nasogeniano se trata desde 290 €, por 1 vial, y "
            "la cantidad se decide en la consulta."
        ),
    },
    {
        "name": "Fosa temporal",
        "keywords": ["fosa temporal", "sienes", "sien hundida"],
        "ask": None,
        "info": (
            "En las sienes se infiltra ácido hialurónico para recuperar "
            "el volumen perdido, suavizar hundimientos y mejorar el "
            "contorno lateral de la cara."
        ),
        "price": (
            "La fosa temporal cuesta 290 € por vial. Normalmente se usan "
            "1 o 2 viales y el coste exacto se define en la valoración."
        ),
    },
    {
        "name": "Armonización facial",
        "keywords": ["armonizacion facial", "full face", "rejuvenecimiento completo", "tratamiento integral"],
        "ask": "¿Qué es lo que más te gustaría cambiar en tu rostro?",
        "info": (
            "La armonización facial equilibra y mejora el rostro en "
            "conjunto (pómulos, mentón, mandíbula, nariz, labios...), "
            "siempre de forma personalizada. La idea es que te veas más "
            "descansada/o y armónica/o, sin cambiar tu cara. En la "
            "valoración el doctor estudia tu caso y te da un presupuesto "
            "cerrado. A veces se hace en una sesión y otras se reparte "
            "en 2 o más sesiones."
        ),
        "price": (
            "La armonización facial empieza desde 580 €, por 2 viales de "
            "ácido hialurónico, y varía según lo que necesites. A veces "
            "se combina con toxina o bioestimuladores."
        ),
    },
    {
        "name": "Rejuvenecimiento facial",
        "keywords": ["rejuvenecer", "quitarme anos", "verme mas fresca", "rejuvenecimiento"],
        "ask": "¿Qué es lo que más te gustaría cambiar?",
        "info": (
            "Para rejuvenecer el rostro de forma natural solemos combinar "
            "tratamientos según lo que necesite cada persona: ácido "
            "hialurónico para recuperar volumen, toxina botulínica para "
            "suavizar las arrugas de expresión, y Sculptra, Julaine o "
            "polinucleótidos para mejorar la calidad y la firmeza de la "
            "piel."
        ),
        "price": (
            "El precio depende de la combinación que necesites, y el "
            "doctor te da el presupuesto cerrado en la valoración, que "
            "es gratuita."
        ),
    },
    {
        "name": "Sonrisa gingival",
        "keywords": ["sonrisa gingival", "se me ve mucha encia", "sonrisa de encia"],
        "ask": None,
        "info": (
            "La sonrisa gingival se puede tratar con toxina botulínica, "
            "que relaja el músculo que levanta el labio al sonreír, con "
            "ácido hialurónico en los labios, o combinando ambos. El "
            "doctor decide la mejor técnica en la valoración."
        ),
        "price": (
            "Con toxina tiene el precio de 1 zona: 220 € en mujeres y "
            "250 € en hombres. Con labios, 290 €. Y combinado, 290 € de "
            "labios más 100 € de toxina."
        ),
    },
    {
        "name": "Bruxismo",
        "keywords": ["bruxismo", "apretar los dientes", "rechinar", "masetero", "dolor de mandibula"],
        "ask": (
            "¿Qué es lo que más notas, dolor o tensión en la mandíbula, "
            "o que aprietas los dientes por la noche?"
        ),
        "info": (
            "Para el bruxismo aplicamos toxina botulínica en los "
            "maseteros, los músculos que aprietan la mandíbula. Al "
            "relajarlos disminuye la tensión, el dolor y el desgaste "
            "dental, y además suele afinar el contorno de la cara. La "
            "tensión baja a los pocos días y el efecto completo llega a "
            "las 2-3 semanas. No sustituye a la férula: suele ser un "
            "complemento."
        ),
        "price": (
            "El bruxismo cuesta 350 € e incluye una revisión a los "
            "15-20 días. Suele durar unos 4-6 meses."
        ),
    },
    {
        "name": "Trapecios",
        "keywords": ["trapecios", "cervical", "barbie botox", "tension en los hombros"],
        "ask": (
            "¿La tensión la notas más en los trapecios, en el cuello o "
            "en los hombros?"
        ),
        "info": (
            "Aplicamos toxina botulínica en trapecios y zona cervical "
            "cuando hay tensión o contracturas. Relaja la musculatura y "
            "ayuda a reducir el dolor y la tensión acumulada. No "
            "sustituye otras medidas como la rehabilitación, la "
            "fisioterapia o la corrección postural, y no siempre está "
            "indicado, por eso la valoración previa es fundamental."
        ),
        "price": (
            "Trapecios y cervical cuestan 350 € con 1 vial o 600 € con "
            "2 viales, e incluyen una revisión a los 15-20 días."
        ),
    },
    {
        "name": "Hiperhidrosis",
        "keywords": ["hiperhidrosis", "sudoracion excesiva", "sudor en axilas", "manos que sudan", "sudor en los pies"],
        "ask": "¿En qué zona te ocurre, en las axilas, en las manos o en los pies?",
        "info": (
            "La toxina botulínica es muy eficaz para reducir el exceso "
            "de sudoración. Tratamos axilas, manos y pies."
        ),
        "price": (
            "La hiperhidrosis cuesta 350 € por vial. Según el caso se "
            "usa 1 vial para ambos lados o 1 para cada lado, y el doctor "
            "lo decide en la valoración."
        ),
    },
    {
        "name": "Valoración",
        "keywords": ["valoracion", "valoracion presencial", "cita de valoracion", "consulta de valoracion"],
        "ask": None,
        "info": (
            "La valoración con el doctor es gratuita: estudia tu caso, "
            "te explica las opciones y resuelve todas tus dudas. Si "
            "decides hacerte el tratamiento, normalmente puedes hacerlo "
            "ese mismo día; si prefieres pensarlo, haces solo la "
            "valoración y decides con calma. ¿Te busco un hueco? ¿Te "
            "viene mejor por la mañana o por la tarde?"
        ),
        "price": (
            "La valoración es gratuita. Para confirmarla te pedimos una "
            "reserva de 30 €: se te devuelve cuando vienes si no te "
            "realizas nada, y se descuenta del tratamiento si decides "
            "hacerlo. Se paga por enlace de pago o Bizum."
        ),
    },
    {
        "name": "Revisión",
        "keywords": ["revision de tratamiento", "revision"],
        "ask": None,
        "info": (
            "La revisión a los 15-20 días está incluida, con retoque sin "
            "coste si hace falta. ¿Qué día te viene bien?"
        ),
        "price": (
            "La revisión a los 15-20 días está incluida en el precio del "
            "tratamiento, con retoque sin coste si hace falta."
        ),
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


def _asks_duration(norm):
    """True when the patient asks how long the result lasts.

    Must be checked BEFORE _wants_price_or_more_info: "¿cuánto dura?"
    contains "cuanto" and would otherwise be misread as a price
    question.
    """
    return _contains_any(norm, ("cuanto dura", "cuanto tiempo dura",
                                "cuanto me dura", "duracion", "dura el efecto"))


LABIOS_DURATION_REPLY = (
    "Como poco dura doce meses. Es normal que sientas que a partir del "
    "mes ocho aproximadamente baje un poquitito, pero es únicamente "
    "como se acomoda el ácido, y puede pasar un año o año y medio y "
    "aún hay producto."
)

# A patient saying the treatment suits them / they like it.
_APPROVAL_WORDS = (
    "me cuadra", "me gusta", "me encanta", "me parece bien",
    "perfecto", "genial", "me convence", "suena bien", "me alegra",
    "vale", "ok", "de acuerdo", "me parece perfecto",
)


def _labios_reply(norm):
    """Labios: first ask what result the patient wants in their lips.

    Agustin (voice simulation, 9 December 2026): never mention prices
    in the first replies, and never say "te paso el precio solo si me
    lo pides". First reply: explain the treatment and, according to
    the result they want, tell them what product would be used.
    Once they say the result they want (e.g. hydration without
    volume, very natural): do NOT add extra explanation - only say
    the doctor explains it all before the treatment, in a valoración.
    Do NOT mention the 30 minutes. Then ask: "¿Te has realizado el
    tratamiento anteriormente o sería tu primera vez?"
    The price is given only when the patient asks for it directly:
    290 euros, including a review at 15-20 days, and if the lip
    allows it, more can be placed then.

    Second simulation (9 December 2026): patient wants a bit of
    volume, natural, no "boca de pato" - name the product: RHA 3 de
    Teoxane, which hydrates and gives a soft shape while keeping the
    lip's movement. Stay ONLY on the lip after that: do NOT add the
    valoración sentence after naming the product, and do NOT say
    "vemos cuándo puedes venir". Duration uses Agustin's wording
    (LABIOS_DURATION_REPLY).
    """
    # Duration is asked about, not the price: "¿cuánto dura?" contains
    # "cuanto" and must not fall through to the price reply.
    if _asks_duration(norm):
        return LABIOS_DURATION_REPLY
    # If she asks specifically for the price, give it directly.
    if _wants_price_or_more_info(norm):
        return (
            "El tratamiento tiene un valor de 290 euros e incluye una "
            "cita de revisión a los 15 o 20 días, en la cual si el labio "
            "lo permite podemos colocar más."
        )
    wants_result = _contains_any(norm, (
        "hidrat", "volumen", "altura", "definir", "contorno",
        "asimetr", "perfil", "grueso", "gruesa", "fino", "fina",
        "natural", "russian", "boca de pato", "exagerado",
    ))
    if not wants_result:
        return (
            "Para labios, te explico cómo es el tratamiento y según qué "
            "resultados quieras buscar, te cuento un poco qué producto "
            "utilizaríamos. ¿Qué resultado buscas en tus labios? ¿Buscas "
            "más hidratación, o darles un poco más de altura y volumen?"
        )
    sin_idx = norm.find("sin")
    vol_idx = norm.find("volumen")
    no_volume = (sin_idx != -1 and vol_idx != -1 and sin_idx < vol_idx)
    if not no_volume and "volumen" in norm:
        # A bit of volume, natural, no "boca de pato": name the product
        # and stay only on the lip - no valoración sentence, no booking
        # line after it.
        return (
            "Utilizamos RHA 3 de Teoxane, que hidrata y da una forma "
            "suave, manteniendo el movimiento del labio, sin que quede "
            "exagerado ni con efecto boca de pato."
        )
    return (
        "Todo eso te lo explica el doctor antes de realizar el "
        "tratamiento, haciendo una valoración. ¿Te has realizado el "
        "tratamiento anteriormente o sería tu primera vez?"
    )


def _wants_price_or_more_info(norm):
    """True when the patient asks for more info or specifically for the price.

    The price is only sent then, never in the first explanation.
    NOTE: "vale" is NOT a price question - it is just an
    acknowledgement ("vale" alone used to trigger the price by
    mistake, because it was in this list).
    """
    if _contains_any(norm, ("precio", "cuesta", "cuestan", "cuanto",
                            "presupuesto", "coste", "cobran")):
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


def _botox_explanation(norm):
    """Developed toxin explanation for the named zone(s), no price.

    Only about botulinum toxin (Azzalure) relaxing the expression
    muscles - never about lips, hydration or any other treatment.
    """
    named = _named_zones(norm)
    if len(named) == 1:
        intro = ("Te cuento un poco cómo funciona para las arrugas de %s. " % named[0])
    else:
        intro = "Te cuento un poco cómo funciona. "
    return (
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


def _botox_reply(norm, is_new):
    # Duration question ("¿cuánto dura?") is not a price question.
    if _asks_duration(norm):
        return _botox_explanation(norm) + (
            " ¿Quieres que te cuente más, o te paso el presupuesto?")
    zones = _zone_count(norm)
    male = _is_male(norm)
    female = _is_female(norm)
    # Never introduce yourself in a treatment reply: just continue the
    # conversation like a person. The introduction only happens in the
    # pure-greeting branch of generate_reply, once per fresh conversation.
    # Agustin's zone convention: 1 zone = patas de gallo,
    # 2 zones = entrecejo y frente, 3 zones = entrecejo, frente y patas de gallo.
    if zones is not None:
        # Developed, human explanation, WITHOUT the price yet.
        # Agustin: the price is only sent when the patient asks for more
        # information or specifically asks for the price.
        body = _botox_explanation(norm)
        if _wants_price_or_more_info(norm):
            return body + " " + _botox_prices(male, female)
        return body + " ¿Quieres que te cuente más, o te paso el presupuesto?"
    # Patient wants to treat wrinkles but has not said which zones yet:
    # ask which zones of the face first, each zone is handled differently.
    # Do not give the price list yet. Agustin (voice simulation, 9 Dec
    # 2026): do NOT say "arrugas" here - ask what zones of the face
    # they would like to work on, or what is bothering them.
    return (
        "Vale, perfecto, ¿qué zonas del rostro te gustaría trabajar o "
        "qué cosas te están molestando? Por ejemplo: frente, entrecejo "
        "o patas de gallo."
    )


def _service_reply(norm, service, ctx):
    """Reply for one SERVICES entry, in that treatment's own context.

    Investigate first: if the entry has an "ask" question and the
    patient has not answered it yet (stage "asked" not set), ask it
    and record the topic/stage. Once the patient answers (stage
    "asked"), give the developed info without price. Once informed,
    a price question gives only that treatment's price; "en qué
    consiste?" repeats the info; a bare acknowledgement offers the
    valoración. Never mentions another treatment's mechanism or price.
    Returns (reply_text, new_ctx).
    """
    topic = service["name"]
    stage = ctx.get("stage") if ctx.get("topic") == topic else None
    # Duration is asked about, not the price.
    if stage is not None and _asks_duration(norm):
        return (service["info"] + " ¿Quieres que te cuente más, o te "
                "paso el presupuesto?",
                {"topic": topic, "stage": "informed"})
    # Price only once this treatment is already the topic (the patient
    # was asked a question or already got the info). A first message
    # like "me interesa sculptra" names the treatment, it does not
    # ask for the price: investigate first.
    if stage is not None and _wants_price_or_more_info(norm):
        return service["price"], {"topic": topic, "stage": "priced"}
    if stage == "asked":
        # Patient answered the investigate-first question: developed
        # info, no price yet.
        return (service["info"] + " ¿Quieres que te cuente más, o te "
                "paso el presupuesto?",
                {"topic": topic, "stage": "informed"})
    if stage == "informed":
        part = _part_of_day(norm)
        if part:
            # Patient answered the mornings/afternoons question: ask
            # which day suits them (Agustin: mornings/afternoons
            # before offering days/times).
            return ("Perfecto. ¿Qué día te vendría bien?",
                    {"topic": "reserva", "stage": "day", "part": part})
        if _contains_any(norm, ("en que consiste", "como funciona",
                                "en que se diferencia", "que es")):
            return (service["info"] + " ¿Quieres que te cuente más, o te "
                    "paso el presupuesto?",
                    {"topic": topic, "stage": "informed"})
        # Bare acknowledgement after the info: interest shown, offer
        # the valoración (PDF wording), do not repeat the info.
        return (
            "Perfecto, si quieres te busco un hueco para la valoración "
            "con el doctor, que es gratuita. ¿Te viene mejor por la "
            "mañana o por la tarde?",
            {"topic": topic, "stage": "informed"},
        )
    if service.get("ask"):
        return service["ask"], {"topic": topic, "stage": "asked"}
    return (service["info"] + " ¿Quieres que te cuente más, o te paso "
            "el presupuesto?",
            {"topic": topic, "stage": "informed"})


def _part_of_day(norm):
    """'mañana' or 'tarde' when the patient picks mornings/afternoons."""
    if "tarde" in norm:
        return "tarde"
    if "manana" in norm:
        return "mañana"
    return None


_MONTHS = ("enero", "febrero", "marzo", "abril", "mayo", "junio",
           "julio", "agosto", "septiembre", "octubre", "noviembre",
           "diciembre")


def _mentions_day(norm):
    """True when the patient names a month or a day they want.

    "por la mañana" / "por la tarde" is a mornings/afternoons
    answer, not a day, so it is stripped before checking "mañana".
    """
    if _contains_any(norm, _MONTHS):
        return True
    stripped = norm.replace("por la manana", "").replace("por la tarde", "")
    if _contains_any(stripped, ("lunes", "martes", "miercoles", "jueves",
                                "viernes", "sabado", "domingo", "manana",
                                "pasado manana", "hoy")):
        return True
    return bool(re.search(r"\bel \d{1,2}\b", stripped))


def _context_reply(norm, ctx):
    """Answer a follow-up with no treatment keyword, in the context of
    the treatment already discussed (per-sender context).

    Returns (reply_text, new_ctx) or None when there is no usable
    context. This is what stops a price-only message ("¿me podrías
    decir el precio por favor?") or a "vale" / "en qué consiste?"
    from falling through to the generic fallback.
    """
    topic = ctx.get("topic")
    if not topic:
        return None
    if topic == "botox":
        male = _is_male(norm)
        female = _is_female(norm)
        if _asks_duration(norm):
            return (_botox_explanation(norm) +
                    " ¿Quieres que te cuente más, o te paso el presupuesto?",
                    {"topic": "botox", "stage": "informed"})
        if _wants_price_or_more_info(norm):
            return (_botox_explanation(norm) + " " +
                    _botox_prices(male, female),
                    {"topic": "botox", "stage": "priced"})
        if _zone_count(norm) is not None:
            return (_botox_explanation(norm) +
                    " ¿Quieres que te cuente más, o te paso el presupuesto?",
                    {"topic": "botox", "stage": "informed"})
        if _contains_any(norm, ("en que consiste", "como funciona",
                                "que es")):
            return (_botox_explanation(norm) +
                    " ¿Quieres que te cuente más, o te paso el presupuesto?",
                    {"topic": "botox", "stage": "informed"})
        part = _part_of_day(norm)
        if part:
            return ("Perfecto. ¿Qué día te vendría bien?",
                    {"topic": "reserva", "stage": "day", "part": part})
        # Bare acknowledgement after the Botox info: offer valoración.
        return (
            "Perfecto, si quieres te busco un hueco para la valoración "
            "con el doctor, que es gratuita. ¿Te viene mejor por la "
            "mañana o por la tarde?",
            {"topic": "botox", "stage": "informed"},
        )
    if topic == "labios":
        if _asks_duration(norm):
            return LABIOS_DURATION_REPLY, {"topic": "labios", "stage": "informed"}
        if _wants_price_or_more_info(norm):
            return _labios_reply(norm), {"topic": "labios", "stage": "priced"}
        if ctx.get("stage") == "informed" and _contains_any(norm, _APPROVAL_WORDS):
            # Patient says the product/plan suits them: "Me alegra que
            # te cuadre así" and only the when-question after it.
            return (
                "Me alegra que te cuadre así. ¿Y cuándo tenías pensado "
                "realizar el tratamiento?",
                {"topic": "labios", "stage": "informed"},
            )
        if ctx.get("stage") == "asked":
            # The bot asked what result they want in their lips and
            # this message is the answer: _labios_reply picks the right
            # reply - the valoración sentence for hydration without
            # volume, the RHA 3 product reply for a bit of natural
            # volume, the ask again if they gave no result.
            return (_labios_reply(norm),
                    {"topic": "labios", "stage": "informed"})
        if _contains_any(norm, ("primera vez", "nunca me lo hice",
                                "nunca me lo he hecho")):
            return (
                "Es totalmente normal. En la valoración el doctor te "
                "explica cada paso y resuelve todas tus dudas, sin "
                "compromiso. Si decides hacerlo, perfecto; y si "
                "prefieres pensarlo, también. Tú decides el ritmo.",
                {"topic": "labios", "stage": "informed"},
            )
        if _contains_any(norm, ("hace un ano", "se me fue",
                                "ya me lo hice", "me lo hice")):
            return (
                "Gracias por contarlo. Si hace un año y sientes que se "
                "fue el producto, lo vemos con detalle en la valoración "
                "para ver cómo están tus labios ahora y qué opción "
                "natural encaja mejor contigo.",
                {"topic": "labios", "stage": "informed"},
            )
        if _contains_any(norm, ("en que consiste", "como funciona",
                                "que es")):
            return (
                "Los labios se trabajan con ácido hialurónico, para "
                "hidratar, definir el contorno, corregir pequeñas "
                "asimetrías y aportar un poco de volumen sin perder "
                "naturalidad, siempre respetando tus proporciones. "
                "¿Quieres que te cuente más, o te paso el presupuesto?",
                {"topic": "labios", "stage": "informed"},
            )
        if "producto" in norm:
            # Follow-up asking again which product is used: repeat the
            # RHA 3 reply, in context, instead of the fallback.
            return (
                "Utilizamos RHA 3 de Teoxane, que hidrata y da una forma "
                "suave, manteniendo el movimiento del labio, sin que quede "
                "exagerado ni con efecto boca de pato.",
                {"topic": "labios", "stage": "informed"},
            )
        return None
    service = next((s for s in SERVICES if s["name"] == topic), None)
    if service is None:
        return None
    return _service_reply(norm, service, ctx)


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


def generate_reply(text, is_new=False, ctx=None):
    """Reply text for one incoming patient message.

    is_new is True when the conversation starts fresh: the patient has
    never written, or has not written for more than 24 hours.
    ctx is the sender's conversation context {"topic", "stage"} (or
    None); the reply is built in that treatment's context when the new
    message has no treatment keyword of its own.
    Returns (reply_text, new_ctx).
    """
    norm = _norm(text)
    ctx = dict(ctx or {})
    # The introduction is used ONLY in the pure-greeting branch below,
    # once per fresh conversation. Every other reply continues the
    # conversation directly, like a person, with no self-introduction.
    # (The in-memory conversation state is lost when the free host
    # restarts/sleeps, so prepending the greeting to treatment replies
    # made the bot introduce itself again on every reply after a restart.)
    if _contains_any(norm, ALARM_KEYWORDS):
        return URGENT_REPLY, ctx
    if _contains_any(norm, COMPLAINT_KEYWORDS):
        return COMPLAINT_REPLY, ctx
    if _contains_any(norm, MEDICAL_KEYWORDS):
        return MEDICAL_REPLY, ctx
    if _contains_any(norm, ESCALATE_KEYWORDS):
        return HUMAN_REPLY, ctx
    if "foto" in norm.split():
        return (
            "Gracias por la foto, se la paso al doctor para una primera orientación. "
            "El plan y el presupuesto exacto se dan en la valoración presencial.",
            ctx,
        )
    # Booking in progress (topic "reserva"): the bot asked mornings
    # or afternoons, or which day. Follow the patient's rhythm.
    if ctx.get("topic") == "reserva":
        if ctx.get("stage") == "part":
            part = _part_of_day(norm)
            if part:
                return ("Perfecto. ¿Qué día te vendría bien?",
                        {"topic": "reserva", "stage": "day", "part": part})
            return ("¿Prefieres por las mañanas o por las tardes?", ctx)
        if ctx.get("stage") == "day":
            # If she answers with mornings/afternoons again, update
            # the preference and ask for the day again - do not treat
            # "por la mañana" as the day, or the reply garbles both.
            part = _part_of_day(norm)
            if part:
                return ("Perfecto. ¿Qué día te vendría bien?",
                        {"topic": "reserva", "stage": "day", "part": part})
            # Day given; the bot cannot check Docfav live, so it
            # passes the preference to the team to confirm the slot.
            part = ctx.get("part") or "mañana"
            return (
                "Perfecto. Le paso al equipo que quieres venir %s por "
                "la %s para la valoración y te confirman el hueco."
                % (text.strip(), part),
                {"topic": "reserva", "stage": "done"},
            )
    # Patient asks for availability: she already showed interest in
    # booking, so now it is right to ask for a day and time. When she
    # names a month or a day, ask mornings or afternoons FIRST
    # (Agustin, 9 December 2026), before offering days or times. The
    # bot cannot check Docfav live itself, so for a month it says
    # there is availability (February 2027 is almost empty).
    if _contains_any(norm, ("disponibilidad", "disponible", "hueco",
                            "huecos", "cuando puedo", "cuando podria",
                            "que dias", "que dia", "agenda")):
        if _mentions_day(norm):
            return ("Sí, tenemos disponibilidad. ¿Prefieres por las "
                    "mañanas o por las tardes?",
                    {"topic": "reserva", "stage": "part"})
        return ("Para la próxima semana tenemos huecos. ¿Prefieres por "
                "las mañanas o por las tardes? Así miro qué día te "
                "viene mejor para la valoración.",
                {"topic": "reserva", "stage": "part"})
    # Patient just names the month or day they want.
    if _mentions_day(norm):
        return ("¿Prefieres por las mañanas o por las tardes?",
                {"topic": "reserva", "stage": "part"})
    # The bot asked a question (stage "asked") and this message is the
    # answer to it: stay in that treatment's context, even if the
    # answer contains a word that is also another treatment's keyword
    # (e.g. "ojeras" answering which zone for polinucleótidos). Only a
    # clear switch ("mejor", "cambiar", "prefiero"...) changes topic.
    if (ctx.get("stage") == "asked"
            and not _wants_price_or_more_info(norm)
            and not _contains_any(norm, ("mejor", "cambiar", "en vez de",
                                         "prefiero", "no quiero"))):
        answered = _context_reply(norm, ctx)
        if answered is not None:
            return answered
    # Topic switch (Agustin, simulation 9 December 2026): if the
    # patient was talking about one treatment and now raises a
    # different one (e.g. ojeras after labios), do NOT mix them and
    # do NOT jump straight into the new treatment. Ask first whether
    # they want to talk about it now or leave it for the valoración.
    if ctx.get("stage") == "switch":
        pending = ctx.get("pending")
        if _contains_any(norm, ("ahora", "si", "vale", "claro", "hablemos")) \
                or (pending == "Botox" and _contains_any(norm, BOTOX_KEYWORDS)) \
                or (pending == "Labios" and _contains_any(norm, ("labios", "relleno de labios", "aumento de labios"))):
            if pending == "Ojeras":
                return (
                    "Hablemos de las ojeras ahora. En la valoración el "
                    "doctor mira si es más pigmento, hundimiento o "
                    "retención, y según eso te explica qué puede ayudar "
                    "y cómo sería el abordaje, siempre de forma natural.",
                    {"topic": "ojeras", "stage": "informed"},
                )
            if pending == "Botox":
                return _botox_reply(norm, is_new), {"topic": "botox", "stage": "informed"}
            if pending == "Labios":
                return _labios_reply(norm), {"topic": "labios", "stage": "asked"}
            svc = next((s for s in SERVICES if s["name"] == pending), None)
            if svc is not None:
                return _service_reply(norm, svc, ctx)
            return ("Claro, hablemos de eso ahora.", ctx)
        if _contains_any(norm, ("valoracion", "despues", "luego", "mas tarde", "otro dia")):
            return (
                "Perfecto, lo dejamos para la valoración, sin mezclarlo "
                "con lo que estábamos hablando.",
                {"topic": ctx.get("topic"), "stage": "informed"},
            )
        return ("¿Te gustaría que hablemos de eso ahora o prefieres "
                "dejarlo para la valoración?", ctx)
    if ctx.get("topic") and ctx.get("stage") in ("informed", "priced"):
        new_topic = None
        if _contains_any(norm, BOTOX_KEYWORDS):
            new_topic = "Botox"
        elif _contains_any(norm, ("labios", "relleno de labios", "aumento de labios", "russian lips")):
            new_topic = "Labios"
        else:
            svc = _find_service(norm)
            if svc is not None:
                new_topic = svc["name"]
        old_topic = ctx["topic"]
        old_name = {"botox": "Botox", "labios": "Labios"}.get(old_topic, old_topic)
        if new_topic and new_topic != old_name:
            return (
                "Entiendo, eso ya es otro tema, sin mezclarlo con lo de "
                "%s. ¿Te gustaría que hablemos de eso ahora o prefieres "
                "dejarlo para la valoración?" % old_name.lower(),
                {"topic": old_topic, "stage": "switch", "pending": new_topic},
            )
    if _contains_any(norm, BOTOX_KEYWORDS):
        # A Botox message always starts/refreshes the Botox context.
        # _botox_reply returns the text; the topic is Botox.
        if _zone_count(norm) is not None or _wants_price_or_more_info(norm):
            return _botox_reply(norm, is_new), {"topic": "botox", "stage": "informed"}
        return _botox_reply(norm, is_new), {"topic": "botox", "stage": "asked"}
    if _contains_any(norm, ("labios", "relleno de labios", "aumento de labios", "russian lips")):
        reply = _labios_reply(norm)
        if _asks_duration(norm):
            return reply, {"topic": "labios", "stage": "informed"}
        if _wants_price_or_more_info(norm):
            return reply, {"topic": "labios", "stage": "priced"}
        if _contains_any(norm, ("hidrat", "volumen", "altura", "definir",
                                "contorno", "asimetr", "perfil", "grueso",
                                "gruesa", "fino", "fina", "natural",
                                "russian")):
            return reply, {"topic": "labios", "stage": "informed"}
        return reply, {"topic": "labios", "stage": "asked"}
    service = _find_service(norm)
    if service is not None:
        return _service_reply(norm, service, ctx)
    # No treatment keyword in this message: answer in the context of
    # the treatment already discussed, instead of the generic fallback.
    answered = _context_reply(norm, ctx)
    if answered is not None:
        return answered
    if _is_greeting(norm) and not _asks_about_treatment(norm):
        return _greeting(is_new) + "¿En qué te puedo ayudar?", ctx
    return "¿Por qué tratamiento preguntas?", ctx


_lock = threading.Lock()
_deliveries = []
_next_id = 1
_seen_message_ids = set()
_last_activity = {}
_human_takeover_until = {}
# Message ids the bot itself sent (wamid...). A status webhook for one
# of these is the bot's own message, not a manual reply. Anything else
# in a status webhook is a manual reply from Agustin / the team.
_bot_sent_ids = set()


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
        # Restore bot-sent ids and manual takeovers from the log, so a
        # restart does not mistake the bot's own messages for manual
        # replies, and a manual takeover survives a restart (when the
        # log file survives on disk).
        reply = record.get("reply")
        if isinstance(reply, dict) and reply.get("message_id"):
            with _lock:
                _bot_sent_ids.add(reply["message_id"])
        for customer in _extract_human_takeovers(data):
            with _lock:
                until = when + RESET_AFTER
                if _human_takeover_until.get(customer) is None or until > _human_takeover_until[customer]:
                    _human_takeover_until[customer] = until


def _load_manual_takeovers_from_env():
    """Seed takeovers from env vars MANUAL_TAKEOVER_<number>=ISO time.

    Used when a manual reply is known (e.g. Agustin replied to a
    patient before the bot was (re)started) and the webhook that
    proves it will not arrive again. The number is never in the
    code/repo, only in the host's environment.
    """
    for name, value in os.environ.items():
        if not name.startswith("MANUAL_TAKEOVER_"):
            continue
        number = name[len("MANUAL_TAKEOVER_"):].lstrip("+")
        if not number.isdigit():
            continue
        try:
            until = datetime.fromisoformat(value.strip())
        except ValueError:
            continue
        if until.tzinfo is None:
            until = until.replace(tzinfo=timezone.utc)
        with _lock:
            _human_takeover_until[number] = until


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
            with _lock:
                _bot_sent_ids.add(messages[0]["id"])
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
# _extract_text_messages and _extract_human_takeovers exist.
# (Moved here: _load_last_activity_from_log also restores takeovers.)


def _extract_human_takeovers(data):
    """Yield customer numbers where the business replied manually.

    Two ways Meta tells the bot about a manual reply:
    1. A message in the webhook whose sender is the business number
       itself. The customer is taken from the contacts list.
    2. A status webhook (sent/delivered/read) for an outgoing
       message. Agustin replying in the WhatsApp app / Web does NOT
       produce a message event, only status events for his messages,
       so this is the signal that actually arrives in practice
       (this is what happened with Noelia on 2026-12-10: her
       conversation was already being handled manually, the bot only
       saw status events for Agustin's messages and replied anyway).
       A status for a message id the bot itself sent is ignored.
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
            for status in value.get("statuses") or []:
                wamid = status.get("id") or ""
                recipient = (status.get("recipient_id") or "").lstrip("+")
                if not recipient or not wamid:
                    continue
                with _lock:
                    is_bot = wamid in _bot_sent_ids
                if not is_bot:
                    yield recipient


_load_last_activity_from_log()
_load_manual_takeovers_from_env()


def _batch_wait_seconds():
    """How long to wait for the patient to finish writing.

    Patients often send several short messages in a row. Replying to
    each one separately spams them with one reply per message. Instead
    the bot collects all messages from a sender for this long after
    their last message, then sends ONE reply based on all of them.
    Agustin, 10 December 2026: replies should arrive in about 10-15
    seconds, so the wait is 12 seconds (was 2 minutes, which was too
    slow and made replies arrive after the conversation had moved on).
    Override with BATCH_WAIT_SECONDS.
    """
    override = _env("BATCH_WAIT_SECONDS")
    if override:
        try:
            return max(5.0, float(override))
        except ValueError:
            pass
    return 12.0


# Pending message batches, one per sender: {"texts": [...],
# "is_new": bool, "entry": first delivery entry, "timer": Timer}.
_pending_batches = {}
# Per-sender conversation context: {"topic": treatment name or
# "botox"/"labios", "stage": "asked"|"informed"|"priced"}. Set when a
# treatment reply is generated, so a follow-up with no treatment
# keyword ("¿me podrías decir el precio?", "vale", "en qué consiste?")
# is answered in that treatment's context instead of the fallback.
# Reset when the conversation starts fresh (24h reset).
_sender_context = {}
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
    # If Agustin took over this conversation while the batch was
    # waiting (he replied manually in the 2-minute window), do NOT
    # send: the conversation is his for 24h.
    if _is_human_takeover(sender):
        entry = batch["entry"]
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
        return
    combined = " ".join(batch["texts"])
    # A fresh conversation (24h reset) starts with no context.
    with _lock:
        ctx = {} if batch["is_new"] else dict(_sender_context.get(sender, {}))
    reply_text, new_ctx = generate_reply(
        combined, is_new=batch["is_new"], ctx=ctx)
    with _lock:
        _sender_context[sender] = new_ctx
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
            # Cancel any reply already waiting for this customer:
            # Agustin is handling the conversation now.
            batch = _pending_batches.pop(customer, None)
        if batch is not None and batch.get("timer") is not None:
            batch["timer"].cancel()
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
