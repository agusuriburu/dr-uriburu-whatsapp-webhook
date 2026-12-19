"""Regression suite: every real failing case, run before each deploy.
python3 test_regression.py  (exit 1 on any failure)"""
import importlib.util, sys
spec = importlib.util.spec_from_file_location('bot', 'bot.py')
bot = importlib.util.module_from_spec(spec); spec.loader.exec_module(bot)
fails = []
def check(name, cond):
    print(('OK  ' if cond else 'FAIL'), name)
    if not cond: fails.append(name)

# Claudia: pedir informacion no es pedir cita
m = ("Hola Me gustaria pedir informacion sobre la rinomodelacion y "
     "los tratamientos de vitaminas faciales. Queria saber que "
     "precios tienen y si disponeis de alguna promocion.")
n = bot._norm(m)
check('Claudia no entra a reserva',
      bot._booking_intent(n, {}, m, bot._detect_topics(n))[0] is None)
check('Claudia temas', bot._detect_topics(n) == ['Rinomodelación', 'Mesoterapia'])
m2 = 'Me gustaria pedir una cita para rinomodelacion'
check('pedir una cita si entra',
      bot._booking_intent(bot._norm(m2), {}, m2,
                          bot._detect_topics(bot._norm(m2)))[0] is not None)
# Pepi: aceptacion sin presentacion
check('Pepi cierre',
      bot._agreement_close_reply(
          bot._norm('Claro, en cuanto llegue al trabajo lo hago'), {})
      == 'Genial, muchas gracias. Quedamos atentos.')
# Sofia: patron de disponibilidad
pat = bot._availability_pattern(bot._norm(
    'Por las mananas lunes martes o miercoles o por las tardes jueves o viernes'))
check('Sofia patron', pat is not None and len(pat) >= 2)
# Validador: bloquea mananas/tardes si pidio informacion
out = bot._validate_replies(
    ['Hola Claudia. Prefieres por las mananas o por las tardes? Asi te busco un hueco libre.'],
    m, {})
check('validador info sin cita', 'tardes' not in ' '.join(out))
out = bot._validate_replies(
    ['Hola, soy Alba, la asistente del doctor. Genial, muchas gracias.'],
    'Claro, lo hago', {'history': ['x']})
check('validador sin re-presentacion', 'Alba' not in ' '.join(out) and 'Rumba' not in ' '.join(out))
out = bot._validate_replies(['Cuesta 320 euros. Quieres que lo dejemos reservado?'],
                            'precio?', {})
check('validador sin cierre reservado', 'reservado' not in ' '.join(out))
for m in ['Confirmo!', 'Movercita.', 'No podre asistir']:
    check('recordatorio sin respuesta ' + m,
          bot.generate_replies(m, {}, sender=None)[0] == [])
# Agustin test 16 Dec: days stated, then part -> hours, no day loop
from datetime import datetime, timedelta, timezone
def _mock_slots(day):
    base = datetime(day.year, day.month, day.day, 15, 0,
                    tzinfo=timezone.utc)
    return [{"from_utc": (base + timedelta(minutes=15 * i)).isoformat(),
             "available": True} for i in range(16)]
bot._docfav_day_slots = _mock_slots
st = {"stage": "part", "topic": "reserva", "booking_for": "valoracion"}
r, st = bot._reserva_reply(
    bot._norm("Puedo la próxima semana Lunes Martes y miércoles"),
    st, "Puedo la próxima semana Lunes Martes y miércoles", "34600000000")
check("dias luego parte pregunta parte", "mañanas o por las tardes" in r)
r, st = bot._reserva_reply(bot._norm("Tardes"), st, "Tardes",
                           "34600000000")
check("tardes ofrece horas dias dichos",
      "tengo hueco el lunes" in r and "¿Qué día" not in r)
check("sin doble pregunta mananas",
      len(bot._validate_replies(
          ["Genial. ¿Prefieres por la mañana o por la tarde?",
           "¿Prefieres por las mañanas o por las tardes? Así te "
           "busco un hueco libre."], "lunes", {})) == 1)

# Casos historicos que Agustin marco: no pueden repetirse
check("saludo completo", "Un gusto, soy Alba, la asistente del doctor" in bot._greeting_text({}) and "Rumba" not in bot._greeting_text({})
      and any(d in bot._greeting_text({}).lower()
              for d in ("buenos días", "buenas tardes", "buenas noches")))
check("chiara handoff unico",
      bot._team_handoff_reply({"patient_name": "Chiara",
                               "is_patient": True}).count("doctor") >= 1
      and "al equipo" not in bot._team_handoff_reply(
          {"patient_name": "Chiara", "is_patient": True}))
check("turno existente detectado",
      bot._existing_appointment_question(
          bot._norm("Tengo turno el viernes, lo podria cambiar?")))
st = {"stage": "slots", "topic": "reserva",
      "booking_weekdays": [0, 1, 2], "part": "tarde",
      "booking_slots": [{"date": "2026-12-21", "time": "16:00"}],
      "booking_date": "2026-12-21"}
r, st = bot._reserva_reply(bot._norm("Ya te dije"), st, "Ya te dije",
                           "34600000000")
check("slots no reofrece identico", r is not None
      and "Segun los dias" not in bot._norm(r))

st = {"stage": "slots", "topic": "reserva",
      "booking_slots": [{"date": "2026-12-22", "time": "14:30"},
                        {"date": "2026-12-29", "time": "14:30"}]}
r, st = bot._slots_reply(bot._norm("14:30"), st, "14:30", "34600000000")
check("hora en dos dias pregunta dia", "de qué día" in r)
r, st = bot._slots_reply(bot._norm("El 22"), st, "El 22", "34600000000")
check("el 22 cierra ese hueco", "22 de diciembre a las 14:30" in r)

# Soledad: sintoma post-tratamiento presente -> un solo mensaje
# urgente y bot cerrado (takeover), sin seguir contestando
m = ("Hola doctor, se me puso el menton un tono verde/morado pero "
     "no me duele debo aplicarme hielo o esperar a como evoluciona "
     "manana? gracias")
r, st = bot.generate_replies(m, {}, sender=None)
check('Soledad un mensaje urgente', r == [bot.URGENT_REPLY])
check('Soledad bot cerrado', bool(st.get('takeover_until')))
r2, _ = bot.generate_replies(
    'Cuanto duran las bolitas o posibles moretones con '
    'polinucleotidos en el contorno de ojos?', {}, sender=None)
check('hipotetico no alarma', r2 != [bot.URGENT_REPLY])

# --- Auditoria 19 Dec: cada error historico, end-to-end ---
def gen(m, st=None):
    return bot.generate_replies(m, dict(st or {}), sender=None)
r,_=gen("Claro, en cuanto llegue al trabajo lo hago")
check("Pepi fresco sin re-presentacion", r==["Genial, muchas gracias. Quedamos atentos."])
r,_=gen("Muchas gracias")
check("gracias fresco sin saludo", "Alba" not in r[0])
check("agreement no falso positivo", bot._agreement_close_reply(bot._norm("Claro que no lo hago"),{}) is None)
r,_=gen("Hola Me gustaria pedir informacion sobre la rinomodelacion y los tratamientos de vitaminas faciales. Queria saber que precios tienen y si disponeis de alguna promocion.")
check("Claudia script info precios", len(r)==2 and "320" in r[0] and "150" in r[1] and "promoción activa" in r[0] and "mañanas o por las tardes" not in " ".join(r))
r,_=gen("Me interesa el botox en entrecejo y frente, cuanto cuesta y cuanto dura?")
check("Sol precio+duracion sin cierre", "270" in r[0] and "4-6 meses" in r[0] and "cuente más" not in r[0])
r,_=gen("Hola, quiero información")
check("vaga solo pregunta zonas", r[0].endswith("¿En qué parte del rostro te gustaría trabajar o qué cosas te gustaría mejorar?"))
r,_=gen("Hola, quiero botox")
check("botox sin zona solo zona", r[0].endswith("¿En qué zona te gustaría trabajar el Botox?"))
r,_=gen("Hola, quiero información de labios")
check("labios solo resultado", r[0].endswith("¿Buscas más hidratación, o darles un poco más de altura y volumen?") and "290" not in r[0])
r,_=gen("¿Dónde?",{"topic":"botox","greeted":True,"history":["x"]})
check("donde contextual zona", "patas de gallo" in r[0] and "Saragossa" not in r[0])
r,_=gen("¿Dónde está la clínica?")
check("direccion si pide ubicacion", "Saragossa 58" in r[0])
r,_=gen("¿La cita tiene coste?")
check("sena variante coste", "valoración es gratuita" in r[0] and "30 euros de reserva" in r[0])
r,st=gen("Quiero hablar con una persona")
check("humana deriva y cierra", "al doctor" in r[0] and "equipo" not in r[0] and bool(st.get("takeover_until")))
r,st=gen("¿Hacen trasplante de cejas con pelo de la nuca?")
check("desconocida holding y cierre", bool(st.get("takeover_until")))
r,_=gen("Tengo flacidez, quiero información")
check("flacidez pregunta zona", "mejillas" in r[0] and "cuello" in r[0])
r,_=gen("Hola, quiero una valoración")
check("saludo no secuestra valoracion", "mañanas o por las tardes" in r[0])
r,st=gen("Botox en frente y labios")
r2,_=bot.generate_replies("¿Cuánto cuestan?",st,sender=None)
check("varios precio followup todos", len(r2)==2)
check("validador no reintroduce bloqueado", bot._validate_replies(["¿Prefieres por las mañanas o por las tardes?"],"quiero informacion precios",{})==[])
check("validador frases prohibidas", bot._validate_replies(["Sin mezclarlo, te paso con el equipo."],"hola",{"greeted":True})==[])
check("validador cierre Sol", "cuente" not in " ".join(bot._validate_replies(["Cuesta 320. ¿Quieres que te cuente más, o te paso el presupuesto?"],"cuanto cuesta?",{})))
check("validador miercoles y emoji", bot._validate_replies(["El miercoles 😊😊"],"hola",{})[0].count("😊")==1 and "miércoles" in bot._validate_replies(["El miercoles"],"hola",{})[0])
r,_=gen("Hola, tengo turno el viernes, lo podria cambiar?",{"patient_name":"chiara","is_patient":True})
check("Chiara nombre capitalizado Alba", "Hola Chiara" in r[0] and "Soy Alba, la asistente" in r[0] and r[0].count("le pasamos")==1)
# patron solo y proxima disponible (mock Docfav ya puesto arriba)
r,st=bot._booking_intent(bot._norm("Puedo la próxima semana lunes martes o miércoles por las tardes"),{},"Puedo la próxima semana lunes martes o miércoles por las tardes",[],sender="34600000000")
check("patron solo ofrece horas", r is not None and "tengo hueco" in r and "¿Qué día" not in r)
r,st=bot._booking_intent(bot._norm("Quiero cita, dime próxima cita disponible"),{},"Quiero cita, dime próxima cita disponible",[],sender="34600000000")
check("proxima disponible huecos reales", r is not None and "hueco" in r and "mañanas o por las tardes" not in r)
check("delay 15-30 aprox", all(12 <= bot._human_delay_seconds() <= 27 for _ in range(20)))
p=bot._claude_system_prompt({},"hola")
check("prompt Alba estilo sin precios IG", "soy Alba" in p or "Eres Alba" in p and "precios de ahí son viejos" in p and "Rumba" not in p)
check("prompt financiacion sin contradiccion", "ni financiación" not in p)

# Cita existente informativa + recordatorio (19 Dec)
st={"patient_checked":True,"is_patient":True,"patient_name":"Maria","next_date":"2026-12-22","next_time":"17:00","next_service":"revisión","greeted":True,"history":["x"]}
r,_=gen("¿Cuándo tengo cita?",st)
check("cuando tengo cita Docfav", "martes 22 de diciembre a las 17:00" in r[0] and "revisión" in r[0])
r,_=gen("¿A qué hora es mi cita?",st)
check("hora cita Docfav", "17:00" in r[0])
r,st2=gen("Por favor recuérdame cuándo tengo la cita, no me acuerdo",st)
check("recordatorio cita registrado", "recordártela" in r[0] and st2.get("reminder_requested",{}).get("date")=="2026-12-22")
r,_=gen("¿Cuándo tengo cita?",{"patient_checked":True,"greeted":True,"history":["x"]})
check("sin cita proxima honesto", "No veo una cita próxima" in r[0])
r,_=gen("Quiero mover mi cita",st)
check("mover cita deriva doctor", "le pasamos la conversación al doctor" in r[0])
r,_=gen("Confirmo, gracias")
check("recordatorio variante silencio", r==[])
r,_=gen("Tengo un hematoma")
check("adverso hematoma urgente", r==[bot.URGENT_REPLY])
check("patron rango", bot._availability_pattern(bot._norm("de lunes a viernes por las tardes"))=={i:["tarde"] for i in range(5)})
check("hora coloquial 4 tarde", bot._parse_time_in_text(bot._norm("a las 4"))=="16:00")
st={"stage":"slots","topic":"reserva","booking_slots":[{"date":"2026-12-22","time":"16:00"},{"date":"2026-12-29","time":"16:00"}]}
r,st=bot._slots_reply(bot._norm("16"),st,"16","34600000000")
check("bare 16 dos dias pregunta", "de qué día" in r)
r,st=bot._slots_reply(bot._norm("el martes"),st,"el martes","34600000000")
check("pendiente martes cierra", "22 de diciembre" in r)

sys.exit(1 if fails else 0)

