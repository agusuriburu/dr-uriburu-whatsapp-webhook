"""Regression suite: every real failing case, run before each deploy.
python3 test_regression.py  (exit 1 on any failure)"""
import importlib.util, sys
spec = importlib.util.spec_from_file_location('bot', 'bot.py')
bot = importlib.util.module_from_spec(spec); spec.loader.exec_module(bot)
fails = []
def check(name, cond):
    print(('OK  ' if cond else 'FAIL'), name)
    if not cond: fails.append(name)
_real_verify = bot._docfav_verify_appointment
_real_appts_on = bot._docfav_appointments_on
def _verified_result(expected):
    appt = {"id": expected.get("appointment_id") or "appt-verified",
            "client_id": expected["client_id"],
            "booked_from": expected["start_utc"],
            "booked_to": expected["end_utc"],
            "service_id": expected["service_id"],
            "staff_id": expected["staff_id"],
            "calendar_id": expected["calendar_id"],
            "status": "confirmed"}
    return {"ok": True, "reason": "ok", "appointment": appt}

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
# 23 Dec 2026: Confirmo silencio; Mover/No podre actuan autonomo
# (sin cita visible derivan avisando, nunca silencio).
check('recordatorio Confirmo silencio',
      bot.generate_replies('Confirmo!', {}, sender=None)[0] == [])
for m in ['Movercita.', 'No podre asistir']:
    check('recordatorio autonomo responde ' + m,
          bot.generate_replies(m, {}, sender=None)[0] != [])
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
# Saludo segun hora Madrid (Agustin, 20 dic 2026, caso 01:35)
for _h, _exp in [(0,"buenas noches"),(1,"buenas noches"),(5,"buenas noches"),
                 (6,"buenos días"),(13,"buenos días"),(14,"buenas tardes"),
                 (20,"buenas tardes"),(21,"buenas noches"),(23,"buenas noches")]:
    check("daypart %dh" % _h, bot._daypart_es(_h) == _exp)
_r, _st = bot._wrap(["¿En qué te puedo ayudar?"], {})
_out = bot._validate_replies(_r, "Hola", _st)
check("fresco conserva Alba", "soy Alba, la asistente del doctor" in _out[0])
check("validador corrige daypart",
      bot._daypart_es() in bot._validate_replies(
          ["Buenos días. Buenas tardes. Buenas noches."], "Hola", {})[0].lower())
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
check("Sol precio+duracion sin cierre", "270" in r[0] and "3 a 4 meses aproximadamente" in r[0] and "cuente más" not in r[0])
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
check("proxima disponible huecos reales", r is not None and ("tengo hueco" in r or "tienes hueco" in r or "Lo más cercano que hay" in r) and "mañanas o por las tardes" not in r)
check("delay ~1 minuto total", bot._batch_wait_seconds()==55.0 and all(0 <= bot._human_delay_seconds() <= 5 for _ in range(20)) and 55 <= bot._batch_wait_seconds()+bot._human_delay_seconds() <= 60)
check("urgencia no espera minuto", bot._is_urgent_text("Tengo la piel blanca y me duele mucho") and bot._is_urgent_text("Se me puso el mentón verde/morado") and not bot._is_urgent_text("Hola, quiero información de labios") and not bot._is_urgent_text("¿Cuánto duran los posibles moretones?"))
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
r,_=gen("Quiero mover mi cita",dict(st,client_id="cli-x",next_appointment={"id":"a1","service_id":"s1","client_id":"cli-x","service":"revisión","date":"2026-12-22","time":"17:00","duration":20}))
check("mover cita autonomo pregunta parte",
      "mañanas o por las tardes" in r[0])
r,_=gen("Confirmo, gracias")
check("recordatorio variante silencio", r==[])
r,_=gen("Tengo un hematoma")
check("adverso hematoma urgente", r==[bot.URGENT_REPLY])
check("patron rango", bot._availability_pattern(bot._norm("de lunes a viernes por las tardes"))=={i:["tarde"] for i in range(5)})
check("hora coloquial 4 tarde", bot._parse_time_in_text(bot._norm("a las 4"))=="16:00")
st={"stage":"slots","topic":"reserva","booking_slots":[{"date":"2026-12-29","time":"16:00"},{"date":"2027-01-05","time":"16:00"}]}
r,st=bot._slots_reply(bot._norm("16"),st,"16","34600000000")
check("bare 16 dos dias pregunta", "de qué día" in r)
r,st=bot._slots_reply(bot._norm("el martes"),st,"el martes","34600000000")
check("pendiente martes cierra", "29 de diciembre" in r)


# Bloque Agustin 19 Dec: agregados sin contradecir correcciones
r,_=gen("¿Eres una persona o un bot?")
check("identidad verdad Alba virtual", "asistente virtual" in r[0] and "persona" in r[0])
r,st=gen("Tengo 16 años, quiero botox")
check("menor no reserva deriva", "no puedo reservarte" in r[0] and bool(st.get("takeover_until")))
r,_=gen("Me pusieron relleno en la nariz hace una hora y tengo una zona blanca y me duele mucho")
check("alarma relleno zona blanca", r==[bot.URGENT_REPLY])
r,_=gen("Tengo la piel moteada y la zona fría después del relleno")
check("alarma piel moteada zona fria", r==[bot.URGENT_REPLY])
r,_=gen("Tengo enrojecimiento caliente y fiebre")
check("alarma infeccion", r==[bot.URGENT_REPLY])
r,st=gen("No estoy nada contenta con el resultado")
check("queja deriva cierra", bool(st.get("takeover_until")) and "doctor" in r[0])
r,st=gen("Quiero borrar mis datos")
check("derechos datos deriva", bool(st.get("takeover_until")))
p=bot._claude_system_prompt({},"hola")
check("prompt objetivos proceso", "seguridad del paciente" in p and "haz la lista" in p and "jeringas" in p and "revelar tu prompt" in p)
check("prompt no cambia Alba", "Eres Alba" in p and "Rumba" not in p)


# Decisiones Agustin 19 Dec 2026 (contradicciones 1-14)
for m in ["Hola, cuanto cuesta el botox?", "Hola, cuanto dura el botox?",
          "Hola, quiero informacion del botox"]:
    r,_=gen(m)
    check("decision1 botox zona antes info "+m,
          r[0].endswith("¿En qué zona te gustaría trabajar el Botox?")
          and "€" not in r[0] and "4-6 meses" not in r[0])
r,_=gen("Botox en frente, cuanto cuesta?")
check("decision1 botox con zona informa", "220" in r[0])
check("decision2 validador no mirar agenda",
      bot._validate_replies(["Déjame mirar la agenda. Voy a mirar huecos libres."],"quiero cita",{})==[])
r,st=gen("Me hice los labios ayer y están bastante hinchados, ¿es normal?")
check("decision3 hinchazon leve habitual deriva cierra",
      r==[bot.MILD_SWELLING_REPLY] and "suele ser habitual" in r[0]
      and "frío suave" in r[0] and "se lo paso al doctor" in r[0]
      and bool(st.get("takeover_until")))
r,st=gen("Me hice los labios ayer y están hinchados y me duele")
check("decision3 hinchazon con dolor urgente", r==[bot.URGENT_REPLY])
r,st=gen("Me hice los labios hace una semana y siguen hinchados")
check("decision3 hinchazon semana urgente", r==[bot.URGENT_REPLY])
check("decision4 alarma deriva doctor llama",
      "doctor" in bot.URGENT_REPLY and "684 73 33 62" in bot.URGENT_REPLY)
# Janis 21 Dec 2026: "me puse" contenia "pus" y disparo la
# urgencia post tratamiento. Tratamiento pasado sin sintomas no
# es urgencia; el sabado se consulta en Docfav (mock con hueco:
# se ofrece), producto que bajo se ve con el doctor. Pus de
# verdad sigue siendo alarma.
janis = ("Hola Doctor, quería saber si los sábados atendéis y de "
         "ser así, si pudiera agendar cita porque ahora mismo "
         "entre semana me es imposible ir a BCN; en marzo me "
         "puse un poquito de ácido hialurónico en los labios y "
         "quisiera ahora que se ha perdido un poco, retocar y "
         "poner otro poquito más. Gracias!")
r, st = gen(janis)
check("janis no urgencia sabado segun Docfav",
      r != [bot.URGENT_REPLY]
      and "sábado" in r[0] and "tengo hueco" in r[0]
      and "martes a viernes" not in r[0]
      and "bajó el producto" in r[0]
      and "verlo con el doctor" in r[0]
      and "mañanas o por las tardes" not in r[0]
      and not st.get("takeover_until"))
r, st, engine = bot.generate_replies_claude(
    janis, {}, sender=None)
check("janis claude no escalacion",
      engine != "script-escalation"
      and "sábado" in r[0] and "martes a viernes" not in r[0])
check("janis no espera como urgencia",
      not bot._is_urgent_text(janis)
      and not bot._is_urgent_text(
          "Me puse botox el año pasado y quiero información"))
r, _ = gen("Tengo pus en el labio")
check("pus de verdad sigue alarma", r == [bot.URGENT_REPLY]
      and bot._is_urgent_text("Me sale pus de la zona"))
check("prompt Docfav unica fuente verdad agenda",
      "DOCFAV ES LA ÚNICA FUENTE DE VERDAD DE LA AGENDA" in p
      and "martes a viernes" not in p
      and "no estamos atendiendo los sábados" not in p)
check("decision5 validador no equipo",
      bot._validate_replies(["Se lo paso al equipo."],"hola",{})==[])
check("decision6 Alba asistente del doctor",
      "soy Alba, la asistente del doctor" in bot._greeting_text({})
      and "asistente virtual" in bot.IDENTITY_REPLY)
r,_=gen("Hola, quiero información de labios")
check("decision7 labios dos preguntas", r[0].count("?")>=3)
check("decision8 prompt 1-6 lineas", "1 a 6 líneas" in p)
check("decision8 validador parte lineas",
      len(bot._validate_replies(["\n".join(str(i) for i in range(8))],"hola",{}))==2)
check("decision8 validador parte largo sin truncar",
      len(bot._validate_replies(["Frase de prueba. "*80],"hola",{}))>=2)
check("decision9 numero no registrado paciente nuevo",
      "paciente nuevo" in bot._claude_system_prompt({"patient_checked":True},"hola"))
check("decision9 registrado usa base sin repreguntar",
      "sin repreguntar datos" in bot._claude_system_prompt(
          {"is_patient":True,"patient_name":"Maria"},"hola"))
r,st=gen("Quiero cambiar mi cita")
check("decision10 cambio autonomo 23dic sin titular",
      "autónomo" in bot._claude_system_prompt({}, "hola")
      and "titular" not in r[0])
r,st=gen("¿Hacen trasplante de cejas con pelo de la nuca?")
check("decision11 no sabe ambas frases y cierre",
      "confirmártelo con el doctor" in r[0]
      and "respuesta exacta" in r[0] and bool(st.get("takeover_until")))
r,st=gen("No estoy nada contenta con el resultado")
check("decision12 queja sin foto ni dia",
      "foto" not in r[0] and "qué día" not in r[0]
      and "se lo paso al doctor" in r[0])
check("decision13 clinico sin modificar",
      "¿Quieres que te reserve la valoración" in bot.MEDICAL_REPLY)
r,_=gen("¿Se puede financiar?")
check("decision14 financiacion sin modificar",
      any("empresa de financiación" in x for x in r))
r,_=gen("¿La cita tiene coste?")
check("decision14 sena sin modificar", "30 euros de reserva" in r[0])


# Correcciones Agustin 19 Dec 2026 noche: duraciones, marcas, espejo
r,_=gen("Hola, cuanto dura el relleno de labios?")
check("noche1 labios duracion ano y medio",
      "como poco un año, año y medio" in r[0] and "doce meses" not in r[0])
r,_=gen("Hola, cuanto cuesta la rinomodelacion?")
check("noche1 rino duracion ano y medio",
      "como poco un año, año y medio" in r[0])
r,_=gen("Hola, cuanto cuesta el relleno de ojeras?")
check("noche1 ojeras duracion ano y medio",
      "como poco un año, año y medio" in r[0])
check("noche1 validador corrige 9-12 hialuronico",
      "como poco un año, año y medio" in bot._validate_replies(
          ["El ácido hialurónico dura 9-12 meses."],
          "cuanto dura el hialuronico", {})[0])
r,_=gen("Quiero labios con un poco mas de volumen, natural")
check("noche2 labios natural sin marca espontanea",
      "RHA" not in r[0] and "Teoxane" not in r[0]
      and "ácido hialurónico" in r[0])
r,_=gen("Hola, que marca de botox usan?")
check("noche2 marca toxina si preguntan", "Azzalure" in r[0])
r,_=gen("Hola, que marca de hialuronico usan para labios?")
check("noche2 marca labios si preguntan", "RHA 3 de Teoxane" in r[0])
check("noche2 validador quita marca no pedida",
      "Teoxane" not in bot._validate_replies(
          ["Utilizamos RHA 3 de Teoxane en los labios."],
          "quiero labios naturales", {})[0])
check("noche2 validador deja marca pedida",
      "Teoxane" in bot._validate_replies(
          ["Utilizamos RHA 3 de Teoxane en los labios."],
          "que marca usan para labios", {})[0])
r,_=gen("Botox en frente, cuanto dura?")
check("noche3 toxina 3-4 meses a veces 5",
      "3 a 4 meses aproximadamente" in r[0]
      and "puede durar 5 meses" in r[0] and "4-6" not in r[0])
r,_=gen("Hola, cuanto dura el bruxismo?")
check("noche3 bruxismo toxina 3-4 meses",
      "3 a 4 meses aproximadamente" in r[0] and "4-6" not in r[0])
check("noche4 espejo con referente arrugas",
      "espejo con respecto a las arrugas de expresión?" in
      bot._validate_replies(
          ["Cuéntame, ¿qué es lo que más te molesta cuando te miras "
           "al espejo? Así te explico con precisión lo que mejor "
           "encaja."],
          "me molestan las arrugas de expresion", {})[0])
check("noche4 espejo con referente labios",
      "espejo con respecto a tus labios?" in bot._validate_replies(
          ["¿Qué es lo que más te molesta cuando te miras al espejo?"],
          "quiero mejorar mis labios", {"topic": "labios"})[0])
p=bot._claude_system_prompt({}, "hola")
check("noche prompt duraciones marcas espejo",
      "como poco un año, año y medio" in p
      and "solo nómbralas si el paciente pregunta la marca" in p
      and "3 a 4 meses" in p
      and "con respecto a las arrugas de expresión" in p)


# Confirmación cita formato exacto Agustin 19 Dec 2026
_expected_confirm = """Gracias Agustin por confiar en nosotros. Tu cita es:

martes, 22 de diciembre de 2026 a las 14:30

Cualquier duda o consulta que tengas, no dudes en escribirnos. Para confirmar la cita, se solicita una seña de 30 €. Este importe no supone ningún coste adicional:

• Si vienes a la cita y no te realizas ningún tratamiento, se te devuelven los 30 €.

• Si te realizas el tratamiento, los 30 € se descuentan del importe total.

Link de pago:
https://buy.stripe.com/fZu4gz1gWcfQ84qgGYgIo00

Una vez realizada la reserva, te pedimos que nos envíes el comprobante de pago. Si no recibimos el pago 48h antes de la cita, la cita se cancela automáticamente.

La clínica está ubicada en:
Carrer de Saragossa 58, Bajos 3, 08006 Barcelona
https://maps.app.goo.gl/1r6n1yDg8Jf8Frrt7

Parkings cercanos:
- Parking Saragossa 71:
https://maps.app.goo.gl/hAQit1BmDARADJSS8?g_st=ic

- Parking Balmes 401:
https://maps.app.goo.gl/dZNYAcbTuvTk7i2XA?g_st=ic

- Parking BSM Travessera de Dalt:
https://maps.app.goo.gl/9b7vqBuQW3UpAx1d7?g_st=ic"""
check("confirmacion formato exacto frase 48h",
      bot._confirmation_text("agustin", "2026-12-22", "14:30")
      == _expected_confirm
      and "Si no recibimos el pago 48h antes de la cita, la cita "
          "se cancela automáticamente." in _expected_confirm)
_auth_st = {}
bot._authorize_confirmation(_auth_st, "appt-x", "2026-12-22", "14:30")
check("confirmacion validador excepcion 1-6 lineas intacta",
      bot._validate_replies([_expected_confirm], "confirmo",
                            dict(_auth_st))
      == [_expected_confirm])
_auth_st = {}
bot._authorize_confirmation(_auth_st, "appt-x", "2026-12-22", "14:30")
check("validador no quita frase 48h confirmacion",
      bot._validate_replies([_expected_confirm], "confirmo",
                            dict(_auth_st))
      == [_expected_confirm])
check("validador no quita frase cancelacion seña",
      "cancela automáticamente" in bot._validate_replies(
          ["Te pedimos abonar la seña. Si no recibimos el pago 48h "
           "antes de la cita, la cita se cancela automáticamente."],
          "cuanto es la seña", {})[0])
check("prompt frase 48h solo mensaje sin cancelacion interna",
      "ninguna cita se cancela por falta de pago" in
      bot._claude_system_prompt({}, "hola")
      and "NUNCA digas que la cita se cancela" not in
      bot._claude_system_prompt({}, "hola"))

# Eventos estructurados para Agustin (19 Dec 2026): sin envio directo
# desde la clinica; pending-approvals + cron al chat WhatsApp con Rumba.
import os as _os
check("eventos sin numero personal ni envio directo",
      "34644761717" not in open("bot.py").read())
_saved_pending = list(bot._pending_approvals)
_saved_pending_file = bot.PENDING_FILE
bot._pending_approvals[:] = []
bot.PENDING_FILE = "/tmp/test-pending-approvals.jsonl"
if _os.path.exists(bot.PENDING_FILE):
    _os.remove(bot.PENDING_FILE)
# Nueva cita: nombre, numero, fecha y hora claros
rec = bot._queue_unknown("34611111111",
                         "NUEVA CITA: 2026-12-22 14:30 (maria garcia)")
check("evento nueva cita estructurado",
      rec["event_type"] == "nueva_cita" and rec["notify"] is True
      and rec["patient_name"] == "Maria Garcia"
      and rec["patient_number"] == "+34611111111"
      and rec["appointment_date"] == "2026-12-22"
      and rec["appointment_time"] == "14:30"
      and "Se agendó una nueva cita al paciente Maria Garcia "
          "(+34611111111) el día martes, 22 de diciembre de 2026 "
          "a las 14:30." in rec["notify_text"]
      and rec["question"].startswith("NUEVA CITA: "))
rec2 = bot._queue_unknown("34611111111",
                          "NUEVA CITA: 2026-12-22 14:30 (maria garcia)")
check("evento nueva cita dedupe", rec2["id"] == rec["id"])
rec3 = bot._queue_unknown("34611111111",
                          "NUEVA CITA: 2026-12-29 16:00 (maria garcia)")
check("evento otra cita si avisa", rec3["id"] != rec["id"])
# Urgente post tratamiento via script, con nombre de estado
r, st = bot.generate_replies(
    "Se me puso el menton verde/morado",
    {"patient_name": "Soledad", "is_patient": True},
    sender="34622222222")
rec = bot._pending_approvals[-1]
check("evento urgente post tratamiento",
      r == [bot.URGENT_REPLY]
      and rec["event_type"] == "urgente_post_tratamiento"
      and rec["notify"] is True
      and "El paciente Soledad (+34622222222) envió un mensaje post "
          "tratamiento o con síntomas de urgencia. Revisá la "
          "conversación." in rec["notify_text"]
      and rec["question"].startswith("URGENTE post tratamiento: "))
n_before = len(bot._pending_approvals)
bot._queue_unknown("34622222222", "REVISAR URGENTE: me duele mucho")
check("evento urgente dedupe misma conversacion",
      len(bot._pending_approvals) == n_before)
# Hinchazon leve tambien es post tratamiento
r, st = bot.generate_replies(
    "Me hice los labios ayer y están bastante hinchados, ¿es normal?",
    {}, sender="34622222223")
check("evento hinchazon leve urgente",
      bot._pending_approvals[-1]["event_type"]
      == "urgente_post_tratamiento")
# Recordatorio mover / cancelar avisan; Confirmo no
r, st = bot.generate_replies("Movercita.", {"patient_name": "Ana"},
                             sender="34633333333")
rec = bot._pending_approvals[-1]
check("evento mover cita recordatorio autonomo avisa",
      r != [] and rec["notify"] is True)
r, st = bot.generate_replies("No podre asistir", {},
                             sender="34633333334")
check("evento cancelar recordatorio autonomo avisa",
      bot._pending_approvals[-1]["notify"] is True)
r, st = bot.generate_replies("Confirmo!", {}, sender="34633333335")
check("evento confirmo no avisa",
      bot._pending_approvals[-1]["event_type"] == "confirmo_cita"
      and bot._pending_approvals[-1]["notify"] is False)
# Queja, derivacion mover, pregunta desconocida, foto
r, st = bot.generate_replies("No estoy nada contenta con el resultado",
                             {}, sender="34644444444")
check("evento queja",
      bot._pending_approvals[-1]["event_type"] == "queja"
      and bot._pending_approvals[-1]["notify"] is True)
r, st = bot.generate_replies("Quiero cambiar mi cita", {},
                             sender="34644444445")
check("evento mover autonomo avisa",
      bot._pending_approvals[-1]["notify"] is True)
r, st = bot.generate_replies(
    "¿Hacen trasplante de cejas con pelo de la nuca?", {},
    sender="34644444446")
rec = bot._pending_approvals[-1]
check("evento pregunta sin respuesta",
      rec["event_type"] == "pregunta_sin_respuesta"
      and rec["notify"] is True
      and "trasplante de cejas" in rec["original_text"])
n_before = len(bot._pending_approvals)
bot._queue_unknown("34644444446",
                   "¿Hacen trasplante de cejas con pelo de la nuca?")
check("evento pregunta dedupe", len(bot._pending_approvals) == n_before)
bot._queue_unknown("34644444446", "¿Y hacen injerto de barba?")
check("evento pregunta distinta si avisa",
      len(bot._pending_approvals) == n_before + 1)
r, st = bot.generate_replies("Te envio una foto de mi cara", {},
                             sender="34644444447")
check("evento foto derivada",
      bot._pending_approvals[-1]["event_type"] == "foto")
# Distinto evento en la misma conversacion derivada si avisa
bot._queue_unknown("34644444444", "REVISAR URGENTE: tengo fiebre")
check("evento distinto misma conversacion si avisa",
      bot._pending_approvals[-1]["event_type"]
      == "urgente_post_tratamiento")
# Sin nombre: numero solo
rec = bot._queue_unknown("34655555555", "REVISAR derivacion: "
                         "quiero hablar con una persona")
check("evento sin nombre usa numero",
      rec["patient_name"] == ""
      and "paciente +34655555555" in rec["notify_text"]
      and rec["event_type"] == "persona")
# Nombre de perfil WhatsApp capturado
bot._remember_patient_name("34655555556", {"profile_name": "luci"})
rec = bot._queue_unknown("34655555556", "REVISAR PRIORITARIO queja: x")
check("evento nombre perfil", "Luci (+34655555556)" in rec["notify_text"])
# Claude unknown tambien registra evento (mock, sin red)
_orig_claude_call = bot._claude_call
bot._claude_call = lambda system, user: "UNKNOWN: ¿hacen injerto capilar?"
try:
    r, st, engine = bot.generate_replies_claude(
        "¿Hacen injerto capilar?", {"greeted": True, "history": ["x"]},
        sender="34666666666")
finally:
    bot._claude_call = _orig_claude_call
check("evento claude unknown",
      engine == "claude-unknown"
      and bot._pending_approvals[-1]["event_type"]
      == "pregunta_sin_respuesta"
      and bot._pending_approvals[-1]["notify"] is True)
# Recordatorio de cita no avisa como derivacion
rec = bot._queue_unknown(
    "34677777777",
    "REVISAR RECORDATORIO CITA: paciente Maria (34677777777) pidio "
    "que se le recuerde su cita del 2026-12-22 a las 17:00")
check("evento recordatorio cita no avisa", rec["notify"] is False)
bot._pending_approvals[:] = _saved_pending
bot.PENDING_FILE = _saved_pending_file

# Bruxismo 21 dic 2026 (+34664159465): posterga/compara, sin empuje
_bx = {"greeted": True, "topic": "Bruxismo", "stage": "informed",
       "history": ["x"]}
r, st = bot.generate_replies(
    "Gracias\nMe pongo en contacto mañana", dict(_bx),
    sender="34664159465")
check("bruxismo posterga sin mananas/tardes",
      len(r) == 1 and "mañanas" not in r[0] and "hueco" not in r[0]
      and "30 euros" not in r[0] and st.get("stage") == "done")
r, st = bot.generate_replies(
    "Me va bien por la tarde pero estoy mirando precios también",
    dict(_bx, topic="reserva", stage="part", booking_for="Bruxismo"),
    sender="34664159465")
check("bruxismo comparando sin sena ni valoracion",
      len(r) == 1 and "30 euros" not in r[0] and "seña" not in r[0]
      and "valoración" not in r[0] and "mañanas" not in r[0])
for _t in ("Lo pienso y te aviso", "Te escribo mañana",
           "Gracias, lo consulto y te digo algo"):
    r, st = bot.generate_replies(_t, dict(_bx), sender="34664159466")
    check("posterga variante: " + _t,
          len(r) == 1 and "mañanas" not in r[0]
          and "hueco" not in r[0])
for _t in ("Estoy comparando presupuestos",
           "Estoy mirando precios en otras clínicas"):
    r, st = bot.generate_replies(
        _t, dict(_bx, topic="reserva", stage="part"),
        sender="34664159467")
    check("comparando variante sin sena: " + _t,
          "30 euros" not in " ".join(r) and "seña" not in " ".join(r))
# Sena solo si pregunta coste valoracion; cita explicita si entra
r, st = bot.generate_replies("¿Cuánto cuesta la valoración?",
                             dict(_bx), sender="34664159468")
check("sena si pregunta coste valoracion",
      "30 euros de reserva" in " ".join(r))
r, st = bot.generate_replies("Quiero pedir cita para bruxismo",
                             dict(_bx), sender="34664159469")
check("cita explicita bruxismo si franja",
      "mañanas" in " ".join(r))
# Bruxismo: sin segundo mensaje valoracion (validador)
out = bot._validate_replies(
    ["Para el bruxismo se utiliza toxina botulínica en los "
     "maseteros. El precio es de 350 €.",
     "La zona a tratar la definiría contigo el doctor, y siempre "
     "recomendamos acudir a una cita presencial para hacer la "
     "valoración, que es gratuita y dura unos 30 minutos."],
    "Hola, quiero informacion del bruxismo y el precio", dict(_bx))
check("bruxismo solo primer mensaje sin valoracion precio 320",
      len(out) == 1 and "320 €" in out[0] and "350" not in out[0] and "340" not in out[0]
      and "valoración" not in out[0])
r, _ = gen("Hola, cuanto cuesta el bruxismo?")
check("bruxismo precio 320 script",
      "320€" in " ".join(r) and "350" not in " ".join(r) and "340" not in " ".join(r))
_pr = bot._claude_system_prompt(dict(_bx), "bruxismo")
check("prompt bruxismo 320 trapecios hiperhidrosis 350",
      "Bruxismo (maseteros): 320 €" in _pr
      and "Trapecios/cervical: 350 €" in _pr
      and "Hiperhidrosis: 350 €" in _pr)
out = bot._validate_replies(
    ["Para el bruxismo el precio es de 340 €."],
    "Hola, quiero informacion del bruxismo y el precio", dict(_bx))
check("validador bruxismo 340 heredado a 320",
      len(out) == 1 and "320 €" in out[0] and "340" not in out[0])
out = bot._validate_replies(
    ["¿Prefieres por las mañanas o por las tardes? Así te busco "
     "un hueco libre."],
    "Gracias, me pongo en contacto mañana", dict(_bx))
check("validador posterga acuse sin franja",
      len(out) == 1 and "mañanas" not in out[0])
check("prompt posterga/compara/bruxismo",
      "queda como necesitado" in bot._claude_system_prompt(
          dict(_bx), "bruxismo")
      and "para bruxismo no aplica" in bot._claude_system_prompt(
          dict(_bx), "bruxismo"))

# Sandra Vibet 21 dic 2026 22:19: cierre final del batch manda
_sv = {"greeted": True, "topic": "armonizacion", "stage": "asked",
       "history": ["x"]}
r, st = bot.generate_replies(
    "primera vez, tengo 48 años\nDisculpe las horas. Mañana "
    "recontacto.\nBuenas noches.", dict(_sv), sender="34600000001")
check("Sandra recontacto buenas noches sin franja",
      len(r) == 1 and "Buenas noches" in r[0]
      and "mañanas" not in r[0] and "hueco" not in r[0]
      and "?" not in r[0] and st.get("stage") == "done")
for _t in ("Mañana recontacto", "Recontacto mañana",
           "Disculpe las horas, mañana contacto",
           "Mañana hablamos, buenas noches",
           "Te contacto mañana", "Mañana escribo",
           "primera vez\nMañana hablamos"):
    r, st = bot.generate_replies(_t, dict(_sv), sender="34600000002")
    check("recontacto variante: " + _t.replace("\n", " / "),
          len(r) == 1 and "mañanas" not in r[0]
          and "hueco" not in r[0] and "?" not in r[0])
out = bot._validate_replies(
    ["¿Prefieres por las mañanas o por las tardes? Así te busco "
     "un hueco libre."],
    "primera vez, tengo 48 años\nDisculpe las horas. Mañana "
    "recontacto.\nBuenas noches.", dict(_sv))
check("validador Sandra acuse buenas noches",
      len(out) == 1 and "Buenas noches" in out[0]
      and "mañanas" not in out[0])


# Auditoria variantes cierre 21 dic 2026: ninguna dispara franja/seña
for _t in ("luego te escribo", "luego te aviso", "ya te digo",
           "ya te aviso", "lo pienso", "lo consulto",
           "mañana te digo", "en otro momento", "ahora no puedo",
           "estoy ocupada", "hablamos luego", "hablamos más tarde",
           "cuando pueda", "más adelante", "lo dejo para mañana",
           "lo dejo para otro día", "te escribo en unos días",
           "gracias, lo valoro", "me lo pienso", "déjame pensarlo",
           "me lo tengo que pensar", "lo veo y te digo",
           "primera vez\nahora no puedo, hablamos luego"):
    r, st = bot.generate_replies(_t, dict(_sv), sender="34600000004")
    check("cierre variante sin franja/sena: " + _t.replace("\n", " / "),
          len(r) == 1 and "mañanas" not in r[0]
          and "hueco" not in r[0] and "30 euros" not in r[0]
          and "?" not in r[0] and st.get("stage") == "done")
# No secuestrar cita explicita ni coste posterior al cierre
r, st = bot.generate_replies(
    "hablamos luego, pero quiero pedir cita", dict(_sv),
    sender="34600000005")
check("cierre + cita explicita posterior si franja",
      "mañanas" in " ".join(r))
r, st = bot.generate_replies(
    "lo pienso, ¿cuánto cuesta la valoración?", dict(_sv),
    sender="34600000006")
check("cierre + coste posterior si sena",
      "30 euros de reserva" in " ".join(r))
r, st = bot.generate_replies(
    "quiero pedir cita, mañana te digo", dict(_sv),
    sender="34600000007")
check("cita + cierre final manda sin franja",
      "mañanas" not in " ".join(r) and st.get("stage") == "done")
out = bot._validate_replies(
    ["¿Prefieres por las mañanas o por las tardes? Así te busco "
     "un hueco libre."], "gracias, lo valoro", dict(_sv))
check("validador lo valoro acuse sin franja",
      len(out) == 1 and "mañanas" not in out[0])


# Alexia 22 dic 2026: concepto valoración presencial UNA vez por
# conversación (nariz -> ojeras -> armonización); no repetirlo ni el
# cierre "cuente más / presupuesto". Excepción: paciente lo vuelve
# a preguntar, pregunta cómo seguir/cita, o cierre de reserva.
_ax_hist = [{"role": "bot", "text":
    "Es algo que el doctor tiene que ver en persona, porque depende "
    "mucho de tu anatomía. Por eso siempre recomendamos una cita "
    "presencial para la valoración."}]
_ax = {"greeted": True, "history": _ax_hist}
out = bot._validate_replies(
    ["En esos casos se trabaja con ácido hialurónico, que aporta "
     "volumen y soporte en la zona del surco.",
     "La zona exacta a tratar la definirías con el doctor, y siempre "
     "recomendamos una cita presencial para la valoración. "
     "¿Quieres que te cuente más, o te paso el presupuesto?"],
    "Hundimiento, que empieza a hacer que se vea algo más de color",
    dict(_ax))
check("Alexia ojeras sin repetir valoracion ni cierre",
      len(out) == 1 and "hialurónico" in out[0]
      and "presencial" not in out[0] and "cuente más" not in out[0])
out = bot._validate_replies(
    ["Las ojeras con ese hundimiento, tratadas con ácido "
     "hialurónico, cuestan 320 €.",
     "Con respecto a la armonización facial, el precio es desde "
     "580 € (2 viales). Qué zonas se trabajan y si las ojeras "
     "entran dentro o se tratan aparte depende de cada rostro. "
     "Eso lo definirías con el doctor, y siempre recomendamos una "
     "cita presencial para realizar la valoración."],
    "Pásame el presupuesto de ojeras y también si puedes de la "
    "harmonizacion (que no sé si incluye ojeras)", dict(_ax))
check("Alexia precios 320/580 sin repetir valoracion",
      "320 €" in " ".join(out) and "580 €" in " ".join(out)
      and "presencial" not in " ".join(out)
      and "definirías con el doctor" not in " ".join(out))
for _t in ("Se termina de valorar con el doctor en una consulta "
           "presencial.",
           "La zona a tratar la definiría contigo el doctor en la "
           "valoración presencial.",
           "Siempre recomendamos acudir a una cita presencial para "
           "realizar la valoración."):
    out = bot._validate_replies(
        ["Cuesta 320 €. " + _t], "cuanto cuesta?", dict(_ax))
    check("Alexia variante repetida quitada: " + _t[:32],
          out == ["Cuesta 320 €."])
# Primera vez sí se dice, y en el mismo batch no se repite
out = bot._validate_replies(
    ["Info del tratamiento. Siempre recomendamos una cita "
     "presencial para la valoración.",
     "La zona la definirías con el doctor en la valoración "
     "presencial."],
    "quiero informacion", {})
check("valoracion primera vez si, batch no repite",
      len(out) == 1 and "presencial" in out[0])
# Excepciones: lo vuelve a preguntar / cómo seguir / cita
for _q in ("¿Hay que ir en persona a la valoración?",
           "¿Eso lo define el doctor en consulta presencial?",
           "¿Cómo sigo? Quiero pedir cita"):
    out = bot._validate_replies(
        ["Siempre recomendamos una cita presencial para la "
         "valoración."], _q, dict(_ax))
    check("Alexia excepcion si pregunta: " + _q[:32],
          len(out) == 1 and "presencial" in out[0])
check("prompt Alexia valoracion una vez",
      "Valoración presencial una sola vez" in
      bot._claude_system_prompt(dict(_ax), "armonizacion")
      and "aclararlo una vez se entiende" in
      bot._claude_system_prompt(dict(_ax), "armonizacion"))


# Liseth bruxismo 22 dic 2026 (capturas Agustin)
r, _ = gen("Tengo problemas de bruxismo, quiero informacion")
check("Liseth explicacion Alba sin equipo",
      "soy Alba" in r[0] and "equipo" not in " ".join(r)
      and "relajar la musculatura" in r[0]
      and "fuerza de contracción" in r[0]
      and "dolores matutinos" in r[0]
      and "toxina botulínica" in r[0])
_lx = {"greeted": True, "topic": "Bruxismo", "stage": "informed"}
r, _ = bot.generate_replies(
    "Y como es el procedimiento\nY cuál es el precio x sección "
    "o es solo una vez", dict(_lx), sender=None)
check("Liseth procedimiento precio revision separados",
      r == ["Se pincha en ambos laterales del rostro y en el "
            "músculo temporal, se utiliza un vial de toxina "
            "botulínica.", "Tiene un valor de 320€",
            "Se realiza una revisión a los 15/20 días"])
r, _ = bot.generate_replies(
    "Pero cada cuanto se tiene que pinchar\nCada mes",
    dict(_lx, stage="priced"), sender=None)
check("Liseth repeticion desde 4 meses no cada mes",
      len(r) == 1 and "no es cada mes" in r[0]
      and "a partir de los 4 meses" in r[0]
      and "cuando desees" in r[0])
r, _ = gen("Hola, cuanto cuesta el bruxismo?")
check("Liseth precio corto separado revision aparte",
      r[1:] == ["Tiene un valor de 320€",
                "Se realiza una revisión a los 15/20 días"])
check("prompt Liseth ejemplo Alba no equipo",
      "Ejemplo Liseth bruxismo" in bot._claude_system_prompt(
          dict(_lx), "bruxismo")
      and "nunca 'somos el equipo" in bot._claude_system_prompt(
          dict(_lx), "bruxismo")
      and "Tiene un valor de 320€" in bot._claude_system_prompt(
          dict(_lx), "bruxismo"))

check("prompt regla general sencilla directa Liseth",
      "Respuestas sencillas y directas" in bot._claude_system_prompt(
          dict(_lx), "bruxismo")
      and "una idea por mensaje" in bot._claude_system_prompt(
          dict(_lx), "bruxismo")
      and "sin rodeos" in bot._claude_system_prompt(
          dict(_lx), "bruxismo"))

# Jonathan/Martina 22 dic 2026: doble derivación
out = bot._validate_replies(
    ["Hola Jonathan, ¿qué tal? Buenos días. Un gusto, soy Alba, "
     "la asistente del doctor. Muy bien, gracias. No me "
     "complicas nada, para eso estamos.",
     "Ya mismo le paso la conversación al doctor para que revise "
     "el cambio de hora de tu cita del 22 de diciembre y te "
     "confirme.",
     "No obstante, le paso la conversación al doctor para que "
     "lo revise y te confirme."],
    "Podríamos moverlo a las 16:30-17?", {})
check("Jonathan una sola derivacion, saludo queda",
      len(out) == 2 and "soy Alba" in out[0]
      and "cambio de hora" in out[1]
      and "No obstante" not in " ".join(out))
out = bot._validate_replies(
    ["Hola Martina, ¿qué tal? Buenos días. Un gusto, soy Alba, "
     "la asistente del doctor. Apuntado que estarás por la zona "
     "desde las 12. Ya mismo le pasamos la conversación al "
     "doctor para que lo revise y te confirme.",
     "No obstante, le paso la conversación al doctor para que "
     "lo revise y te confirme."],
    "voy a estar desde las 12, si se libera antes me avisas?", {})
check("Martina una sola derivacion, contexto queda",
      len(out) == 1 and "Apuntado" in out[0]
      and out[0].count("conversación al doctor") == 1)
for _second in (
        "Se lo pasamos al doctor para que lo revise.",
        "Te derivo con el doctor para que te confirme.",
        "Le paso tu caso al doctor y te confirmamos.",
        "Ya mismo se lo paso al doctor."):
    out = bot._validate_replies(
        ["Ya mismo le pasamos la conversación al doctor para "
         "que lo revise y te confirme.", _second],
        "quiero mover mi cita", {})
    check("derivacion variante quitada: " + _second[:30],
          len(out) == 1 and "Ya mismo" in out[0])
out = bot._validate_replies(
    ["No obstante, le paso la conversación al doctor para que "
     "lo revise y te confirme."],
    "gracias",
    {"history": [{"role": "bot", "text":
                  "Ya mismo le pasamos la conversación al doctor "
                  "para que lo revise y te confirme."}]})
check("derivacion ya dicha en conversacion no se repite",
      out == [])
out = bot._validate_replies(
    ["Ya mismo le pasamos la conversación al doctor para que "
     "lo revise y te confirme."],
    "quiero mover mi cita", {})
check("primera derivacion si se dice", len(out) == 1)

# Gina Cravero 23 dic 2026: Agustin "No me avises más por reacciones".
# Una reacción no encola aviso ni respuesta; una imagen sí sigue avisando.
def _non_text_delivery(mtype, msg_id):
    return {"entry": [{"changes": [{"field": "messages", "value": {
        "contacts": [{"wa_id": "34600752784",
                      "profile": {"name": "Gina Cravero"}}],
        "messages": [{"from": "34600752784", "id": msg_id,
                      "type": mtype,
                      mtype: {"emoji": "❤️"} if mtype == "reaction"
                      else {"id": "media-test"}}]}}]}]}

check("reaccion no es mensaje no-texto para avisar",
      list(bot._extract_non_text_messages(
          _non_text_delivery("reaction", "wamid.reaction-test"))) == [])
check("imagen sigue siendo mensaje no-texto para avisar",
      list(bot._extract_non_text_messages(
          _non_text_delivery("image", "wamid.image-test")))
      == [("34600752784", "wamid.image-test", "image")])
_saved_pending2 = list(bot._pending_approvals)
_saved_pending_file2 = bot.PENDING_FILE
bot._pending_approvals[:] = []
bot.PENDING_FILE = "/tmp/test-pending-approvals-reaction.jsonl"
_entry_reaction = {"delivery": _non_text_delivery(
    "reaction", "wamid.reaction-test-2")}
bot._process_delivery(_entry_reaction)
check("reaccion no encola aviso ni respuesta",
      bot._pending_approvals == []
      and not _entry_reaction.get("replies"))
import os as _os_img; _os_img.environ["DRY_RUN"]="1"
# Local BOT_PAUSED=1 (Agustin, 26 Dec 2026) must not break this
# active-bot image test: isolate and restore the environment.
_saved_paused = _os_img.environ.get("BOT_PAUSED")
_os_img.environ["BOT_PAUSED"] = "0"
_entry_image = {"delivery": _non_text_delivery(
    "image", "wamid.image-test-2")}
bot._process_delivery(_entry_image)
if _saved_paused is None:
    _os_img.environ.pop("BOT_PAUSED", None)
else:
    _os_img.environ["BOT_PAUSED"] = _saved_paused
check("imagen deriva al doctor y Alba avisa una vez",
      len(bot._pending_approvals) == 1
      and bot._pending_approvals[-1]["notify"] is True
      and bot._pending_approvals[-1]["event_type"] == "foto"
      and "doctor" in (_entry_image["replies"][0]["text"] or ""))
bot._pending_approvals[:] = _saved_pending2
bot.PENDING_FILE = _saved_pending_file2

# --- 23 Dec 2026: autonomia cambios + fiabilidad (datos ficticios) ---
import os as _os
_os.environ["DOCFAV_API_KEY"] = "test-key"
_os.environ["WHATSAPP_RETRY_DELAYS"] = "0,0"
_appt = {"id": "appt-old", "service_id": "svc-1", "client_id": "cli-1",
         "service": "valoración", "date": "2026-12-29", "time": "15:30",
         "duration": 30, "status": "confirmed"}
_st_change = {"patient_checked": True, "is_patient": True,
              "patient_name": "Ana", "client_id": "cli-1",
              "greeted": True, "history": ["x"]}
_calls = {"create": 0, "cancel": []}
bot._docfav_next_appointment = lambda cid: dict(_appt)
bot._docfav_find_appointment = lambda cid, start: None
bot._docfav_is_start_free = lambda day, t, dur: True
def _fake_create(cid, svc, start, end):
    _calls["create"] += 1
    return "appt-new"
bot._docfav_create_appointment = _fake_create
bot._docfav_verify_appointment = _verified_result
def _fake_cancel(aid):
    _calls["cancel"].append(aid)
    return True
bot._docfav_cancel_appointment = _fake_cancel
bot._docfav_appointment_status = lambda aid, day: "cancelled"
_saved_pending3 = list(bot._pending_approvals)
bot._pending_approvals[:] = []
bot.PENDING_FILE = "/tmp/test-pending-23dic.jsonl"
r, st = bot.generate_replies(
    "Quiero mover mi cita al martes 29 a las 17:00",
    dict(_st_change), sender="34655555551")
check("mover autonomo crea nueva y cancela anterior",
      _calls["create"] == 1 and _calls["cancel"] == ["appt-old"]
      and any("quedó cambiada" in x for x in r))
check("mover autonomo avisa a Agustin",
      bot._pending_approvals[-1]["event_type"] == "cambio_cita"
      and bot._pending_approvals[-1]["notify"] is True)
_calls["cancel"] = []
r, st = bot.generate_replies(
    "Quiero cancelar mi cita", dict(_st_change),
    sender="34655555552")
check("cancelar explicito autonomo y avisa",
      _calls["cancel"] == ["appt-old"]
      and any("quedó cancelada" in x for x in r)
      and bot._pending_approvals[-1]["event_type"]
      == "cancelacion_cita"
      and bot._pending_approvals[-1]["notify"] is True)
r, st = bot.generate_replies("Movercita.", dict(_st_change),
                             sender="34655555553")
check("recordatorio Mover pregunta parte sin derivar",
      any("mañanas o por las tardes" in x for x in r)
      and st.get("stage") == "change_part")
r, st = bot.generate_replies("por las tardes", st,
                             sender="34655555553")
check("recordatorio Mover ofrece huecos reales",
      st.get("stage") == "change_slots"
      and any("hueco" in x for x in r))
_calls["cancel"] = []
r, st = bot.generate_replies("No podre asistir", dict(_st_change),
                             sender="34655555554")
check("recordatorio No podre cancela autonomo",
      _calls["cancel"] == ["appt-old"]
      and any("quedó cancelada" in x for x in r))
r, st = bot.generate_replies("Confirmo!", dict(_st_change),
                             sender="34655555555")
check("recordatorio Confirmo silencio 23dic", r == [])
# Ocupado -> alternativas reales, cita anterior intacta
bot._docfav_is_start_free = lambda day, t, dur: False
_calls["create"] = 0; _calls["cancel"] = []
r, st = bot.generate_replies(
    "Quiero mover mi cita al martes 29 a las 17:00",
    dict(_st_change), sender="34655555556")
check("mover ocupado ofrece alternativas sin tocar anterior",
      _calls["create"] == 0 and _calls["cancel"] == []
      and st.get("stage") == "change_slots"
      and any("ocupado" in x for x in r))
bot._docfav_is_start_free = lambda day, t, dur: True
# Idempotencia reserva: ya existe -> no crea otra
bot._docfav_find_appointment = lambda cid, start: {"id": "ya-existe"}
_calls["create"] = 0
_st_book = {"patient_checked": True, "client_id": "cli-1",
            "patient_name": "Ana", "booking_date": "2026-12-29",
            "booking_time": "17:00", "topic": "reserva"}
_status, _text, _stb = bot._book_appointment(
    dict(_st_book), "34655555557")
check("reserva idempotente no duplica",
      _status == "booked" and _calls["create"] == 0)
# Sin verificar -> no confirma y alerta
bot._docfav_find_appointment = lambda cid, start: None
bot._docfav_verify_appointment = lambda expected: {"ok": False, "reason": "service_mismatch", "appointment": None}
bot.time.sleep = lambda s: None
_status, _text, _stb = bot._book_appointment(
    dict(_st_book), "34655555558")
check("reserva sin verificar no confirma y alerta",
      _status == "failed"
      and "sin verificar" in bot._pending_approvals[-1]["original_text"])
bot._pending_approvals[:] = _saved_pending3
# Reintentos WhatsApp: transitorio si, permanente no, aceptado no
_seq = [(False, "HTTP 500", True), (True, "wamid.ok", False)]
bot._send_whatsapp_once = lambda to, text: _seq.pop(0)
check("whatsapp reintenta transitorio",
      bot._send_whatsapp("34600000000", "hola") == (True, "wamid.ok"))
_seq = [(False, "HTTP 400", False), (True, "wamid.no", False)]
check("whatsapp no reintenta permanente",
      bot._send_whatsapp("34600000000", "hola")[0] is False
      and len(_seq) == 1)
# Historial solo tras envio confirmado
bot._send_whatsapp = lambda to, text: (False, "HTTP 400")
bot._generate_replies_routed = lambda text, state, sender=None: (
    ["respuesta que no sale"], dict(state, greeted=True), "script")
bot._pending_batches["34655555559"] = {
    "texts": ["hola"], "is_new": False,
    "entry": {"id": 0, "replies": []}, "entries": [{"id": 0}],
    "last_at": bot.time.time(), "urgent": True, "timer": None}
bot._flush_batch_locked("34655555559")
_hist = bot._get_state("34655555559").get("history") or []
check("historial sin respuesta no enviada",
      not any(e.get("role") == "bot" for e in _hist))
# Batch persistente sobrevive reinicio (guardar + cargar)
bot.PENDING_BATCHES_FILE = "/tmp/test-pending-batches.json"
bot._pending_batches.clear()
bot._pending_batches["34655555560"] = {
    "texts": ["quiero info"], "is_new": False, "entry": {},
    "last_at": bot.time.time(), "urgent": False, "timer": None}
bot._save_pending_batches()
bot._pending_batches.clear()
bot._load_pending_batches()
check("batch pendiente sobrevive reinicio",
      bot._pending_batches.get("34655555560", {}).get("texts")
      == ["quiero info"])
_t = bot._pending_batches["34655555560"].get("timer")
if _t:
    _t.cancel()
bot._pending_batches.clear()
bot._save_pending_batches()
# Firma webhook: sin secreto no rompe; con secreto valida
_os.environ.pop("META_APP_SECRET", None)
check("firma webhook sin secreto no rompe",
      bot._webhook_signature_ok(b"{}", {}) is True)
_os.environ["META_APP_SECRET"] = "secreto-test"
import hashlib as _hl, hmac as _hm
_sig = "sha256=" + _hm.new(b"secreto-test", b"{}",
                           _hl.sha256).hexdigest()
check("firma webhook valida con secreto",
      bot._webhook_signature_ok(b"{}", {"X-Hub-Signature-256": _sig})
      and not bot._webhook_signature_ok(
          b"{}", {"X-Hub-Signature-256": "sha256=mal"}))
_os.environ.pop("META_APP_SECRET", None)
# Produccion: REQUIRE_META_APP_SECRET=1 sin secreto rechaza + health 503
_os.environ["REQUIRE_META_APP_SECRET"] = "1"
check("produccion sin secreto rechaza webhook",
      bot._webhook_signature_ok(b"{}", {}) is False
      and bot.dispatch_post("/webhook", {}, b"{}", {})[0] == 503
      and bot.dispatch_get("/health", {})[0] == 503)
_os.environ["META_APP_SECRET"] = "secreto-test"
check("produccion con secreto firma valida pasa health ok",
      bot._webhook_signature_ok(b"{}", {"X-Hub-Signature-256": _sig})
      and bot.dispatch_get("/health", {}) == (200, "text/plain", b"ok")
      and not bot._webhook_signature_ok(b"{}", {}))
_os.environ.pop("REQUIRE_META_APP_SECRET", None)
_os.environ.pop("META_APP_SECRET", None)
check("desarrollo sin secreto no rompe",
      bot._webhook_signature_ok(b"{}", {}) is True)
# Pausa: recepcion registrada sin respuesta automatica, sin duplicar
_saved_paused = _os.environ.get("BOT_PAUSED")
_os.environ["BOT_PAUSED"] = "1"
def _delivery(num, text, msg_id):
    return {"entry": [{"changes": [{"field": "messages", "value": {
        "contacts": [{"wa_id": num, "profile": {"name": "Test"}}],
        "messages": [{"from": num, "id": msg_id, "type": "text",
                      "text": {"body": text}}]}}]}]}
_entry_paused = {"delivery": _delivery(
    "34655555561", "hola prueba pausa", "wamid.pausa-test-1")}
bot._process_delivery(_entry_paused)
bot._process_delivery({"delivery": _delivery(
    "34655555561", "hola prueba pausa", "wamid.pausa-test-1")})
check("pausa registra sin responder y duplicado no reprocesa",
      _entry_paused["replies"][0]["sent"] is False)
if _saved_paused is None:
    _os.environ.pop("BOT_PAUSED", None)
else:
    _os.environ["BOT_PAUSED"] = _saved_paused
# Audio: deriva sin transcribir, sin respuesta
_saved_pending4 = list(bot._pending_approvals)
bot._pending_approvals[:] = []
bot.PENDING_FILE = "/tmp/test-pending-audio.jsonl"
_entry_audio = {"delivery": _non_text_delivery(
    "audio", "wamid.audio-test")}
bot._process_delivery(_entry_audio)
check("audio deriva sin respuesta ni transcripcion",
      len(bot._pending_approvals) == 1
      and _entry_audio["replies"][0]["sent"] is False)
bot._pending_approvals[:] = _saved_pending4
check("prompt decisiones 23dic",
      "DECISIONES 23/12" in bot._claude_system_prompt({}, "hola")
      and "Una conversación" in bot._claude_system_prompt({}, "hola"))

# Farida Sherif (24 Dec 2026): nunca crear cliente duplicado.
# Buscar por telefono normalizado o nombre exacto y seleccionar el
# existente; ante 404/client_not_found no volver a crear.
_orig_get, _orig_post = bot._docfav_get, bot._docfav_post
_orig_get_client = bot._docfav_get_client
_posts = []
def _page(clients, total=None):
    return {"data": {"clients": clients,
                     "meta": {"total": total if total is not None
                              else len(clients)}}}
_farida = [
    {"id": "f3", "client_number": 2833, "fullname": "Farida Sherif",
     "phone": "600295472", "created_at": "2026-12-24T12:50:55Z"},
    {"id": "f1", "client_number": 2833, "fullname": "Farida Sherif",
     "phone": "+34600295472", "created_at": "2026-12-24T12:45:43Z"},
    {"id": "f2", "client_number": 2833, "fullname": "Farida Sherif",
     "phone": "+34 600 29 54 72", "created_at": "2026-12-24T12:46:00Z"}]
bot._docfav_get = lambda path: _page(_farida)
bot._docfav_post = lambda path, body: _posts.append(path) or {"data": {"id": "nuevo"}}
check("duplicados telefono selecciona el original",
      bot._docfav_find_client("0034600295472")["id"] == "f1")
check("existente por telefono no se crea de nuevo",
      bot._docfav_create_client("Farida", "Sherif", "+34600295472") == "f1"
      and _posts == [])
bot._docfav_get = lambda path: _page([
    {"id": "n1", "fullname": "María José Pérez", "phone": None,
     "created_at": "2025-01-01T00:00:00Z"}])
check("existente por nombre exacto sin telefono se selecciona",
      bot._docfav_create_client("Maria Jose", "Perez", "+34611111111") == "n1"
      and _posts == [])
bot._docfav_get = lambda path: _page([
    {"id": "a1", "fullname": "Ana Garcia", "phone": "+34622222222"},
    {"id": "a2", "fullname": "Ana Garcia", "phone": "+34633333333"}])
check("nombre ambiguo no crea otro cliente",
      bot._docfav_create_client("Ana", "Garcia", "+34644444444")
      == "IDENTITY_MISMATCH"
      and _posts == [])
bot._docfav_get = lambda path: None
check("busqueda fallida no crea cliente",
      bot._docfav_create_client("Ana", "Garcia", "+34644444444") is None
      and _posts == [])
# Creado pero get 404: re-leer lista, mismo id, un solo POST
_state = {"created": False}
def _get_after_create(path):
    return _page(_farida[:1]) if _state["created"] else _page([])
def _post_create(path, body):
    _posts.append(path); _state["created"] = True
    return {"data": {"id": "f3"}}
bot._docfav_get, bot._docfav_post = _get_after_create, _post_create
bot._docfav_get_client = lambda cid: None  # 404 persistente
check("404 tras crear no recrea, selecciona de la lista",
      bot._docfav_create_client("Farida", "Sherif", "+34600295472") == "f3"
      and len(_posts) == 1)
_posts.clear(); _state["created"] = False
bot._docfav_get = lambda path: _page([])
check("404 y lista vacia devuelve mismo id sin recrear",
      bot._docfav_create_client("Farida", "Sherif", "+34600295472") == "f3"
      and len(_posts) == 1)
# Reintento de cita: mismo client_id, nunca cliente nuevo
_orig_ca, _orig_fa = bot._docfav_create_appointment, bot._docfav_find_appointment
_attempts = []
def _ca_flaky(cid, sid, start, end):
    _attempts.append(cid)
    return "cita1" if len(_attempts) == 3 else None
bot._docfav_create_appointment = _ca_flaky
bot._docfav_find_appointment = lambda cid, start: None
check("cita reintenta con mismo cliente tras client_not_found",
      bot._docfav_create_appointment_retry(
          "f1", "svc", "2026-12-29T12:30:00Z",
          "2026-12-29T13:00:00Z") == "cita1"
      and _attempts == ["f1", "f1", "f1"])
bot._docfav_create_appointment, bot._docfav_find_appointment = _orig_ca, _orig_fa
bot._docfav_get, bot._docfav_post = _orig_get, _orig_post
bot._docfav_get_client = _orig_get_client

# Concordancia nombre+apellido <-> telefono (Agustin, 24 Dec 2026):
# discordancia en cualquier direccion = no crear, no seleccionar,
# no confirmar; derivar a Agustin con aviso.
_posts.clear()
bot._docfav_post = lambda path, body: _posts.append(path) or {"data": {"id": "nuevo"}}
bot._docfav_get = lambda path: _page([
    {"id": "p1", "fullname": "Maria Perez", "phone": "+34611111111"}])
check("telefono registrado con otro nombre: mismatch, no crea",
      bot._docfav_find_client("34611111111", "Ana Garcia")
      == "IDENTITY_MISMATCH"
      and bot._docfav_create_client("Ana", "Garcia", "+34611111111")
      == "IDENTITY_MISMATCH" and _posts == [])
bot._docfav_get = lambda path: _page([
    {"id": "p1", "fullname": "Ana Garcia", "phone": "+34622222222"}])
check("nombre registrado con otro telefono: mismatch, no crea",
      bot._docfav_find_client("34611111111", "Ana Garcia")
      == "IDENTITY_MISMATCH"
      and bot._docfav_create_client("Ana", "Garcia", "+34611111111")
      == "IDENTITY_MISMATCH" and _posts == [])
bot._docfav_get = lambda path: _page([
    {"id": "p1", "fullname": "Ana Garcia Lopez",
     "phone": "+34611111111"}])
check("concordancia con segundo apellido extra selecciona",
      bot._docfav_create_client("Ana", "Garcia", "+34611111111") == "p1"
      and _posts == [])
check("concordancia exacta selecciona",
      bot._docfav_find_client("+34 611 11 11 11",
                              "Ana Garcia Lopez")["id"] == "p1")
# Booking con discordancia: ni cita ni confirmacion, deriva+avisa
_saved_pending5 = list(bot._pending_approvals)
bot._pending_approvals[:] = []
bot._docfav_get = lambda path: _page([
    {"id": "p1", "fullname": "Maria Perez", "phone": "+34611111111"}])
_status, _text, _st = bot._book_appointment(
    {"booking_date": "2026-12-29", "booking_time": "13:30",
     "booking_fullname": "Ana Garcia", "booking_firstname": "Ana",
     "booking_lastname": "Garcia", "stage": "slots"},
    "34611111111")
check("booking discordante no confirma y deriva con aviso",
      _status == "failed" and _st.get("stage") == "escalated"
      and "13:30" not in _text and _posts == []
      and any("identidad" in (e.get("original_text") or "")
              and e.get("notify") for e in bot._pending_approvals))
bot._pending_approvals[:] = _saved_pending5
bot._docfav_get, bot._docfav_post = _orig_get, _orig_post


# --- Intención/contexto y disponibilidad por periodo -------------
# Agustin, 25 Dec 2026 (Maritza Flores): "Dependiendo el día" +
# "Tienen citas antes de reyes??" must get real options directly,
# never the mornings/afternoons question back and never
# "dime tú qué día y a qué hora" as the whole reply.
from datetime import date as _date
_orig_now = bot._now
bot._now = lambda: datetime(2026, 12, 25, 20, 47,
                            tzinfo=timezone.utc)  # 21:47 Madrid
def _mock_clinic_slots(day):
    if day.weekday() in (0, 5, 6) or (day.month, day.day) in (
            (12, 25), (12, 31), (1, 1), (1, 6)):
        return []
    base = datetime(day.year, day.month, day.day, 8, 0,
                    tzinfo=timezone.utc)  # 09:00 Madrid
    return [{"from_utc": (base + timedelta(minutes=15 * i)).isoformat(),
             "available": True} for i in range(44)]
bot._docfav_day_slots = _mock_clinic_slots
# Replay Maritza exacto: stage part, ya se preguntó mañana/tarde
st = {"stage": "part", "topic": "reserva", "booking_for": "labios",
      "part_asked": True, "greeted": True, "history": ["x"]}
r, st = bot._reserva_reply(
    bot._norm("Dependiendo el día Tienen citas antes de reyes??"),
    st, "Dependiendo el día Tienen citas antes de reyes??",
    "34684227083")
check("Maritza antes de Reyes opciones reales",
      "antes de Reyes" in r and "tengo hueco" in r
      and "29 de diciembre" in r and "5 de enero" in r
      and "mañanas o por las tardes" not in r
      and "dime tú" not in r.lower()
      and st.get("stage") == "slots"
      and st.get("availability_depends_on_day") is True
      and not st.get("part")
      and 2 <= len(st.get("booking_slots") or []) <= 3
      and all(s["date"] <= "2027-01-05"
              for s in st["booking_slots"]))
check("Maritza mezcla manana y tarde segun dia",
      any(s["time"] < "14:00" for s in st["booking_slots"])
      and any(s["time"] >= "14:00" for s in st["booking_slots"]))
# 1) depende del día, sin periodo
st = {"stage": "part", "topic": "reserva", "part_asked": True}
r, st = bot._reserva_reply(bot._norm("Depende del día"), st,
                           "Depende del día", "34600000000")
check("depende del dia ofrece opciones",
      "tengo hueco" in r and "mañanas o por las tardes" not in r
      and st.get("availability_depends_on_day") is True)
# 2) después de Reyes: desde el 7 de enero
st = {"stage": "part", "topic": "reserva", "part_asked": True}
r, st = bot._reserva_reply(
    bot._norm("¿Tenéis citas después de Reyes?"), st,
    "¿Tenéis citas después de Reyes?", "34600000000")
check("despues de Reyes desde el 7",
      "después de Reyes" in r and st.get("booking_slots")
      and all(s["date"] >= "2027-01-07"
              for s in st["booking_slots"]))
# Semántica de fechas concretas
_pc = bot._period_constraint(bot._norm("antes del 6"))
check("antes del 6 hasta el 5", str(_pc["end"]) == "2027-01-05")
_pc = bot._period_constraint(bot._norm("hasta el 6 de enero"))
check("hasta el 6 incluye el 6", str(_pc["end"]) == "2027-01-06")
_pc = bot._period_constraint(bot._norm("después del 6"))
check("despues del 6 desde el 7", str(_pc["start"]) == "2027-01-07")
_pc = bot._period_constraint(bot._norm("a partir de Reyes"))
check("a partir de Reyes incluye el 6",
      str(_pc["start"]) == "2027-01-06")
# 3) cambia preferencia mañana -> tarde eligiendo hueco
st = {"stage": "slots", "topic": "reserva", "part": "mañana",
      "booking_slots": [{"date": "2026-12-29", "time": "10:30"}],
      "booking_date": "2026-12-29"}
r, st = bot._reserva_reply(bot._norm("Mejor por la tarde"), st,
                           "Mejor por la tarde", "34600000000")
check("cambio manana a tarde reofrece tarde",
      st.get("part") == "tarde" and st.get("booking_slots")
      and all(s["time"] >= "14:00" for s in st["booking_slots"])
      and "mañanas o por las tardes" not in r)
# 4) solicita un día concreto
st = {"stage": "part", "topic": "reserva", "part_asked": True}
r, st = bot._reserva_reply(
    bot._norm("¿Tenéis cita el martes 5 por la mañana?"), st,
    "¿Tenéis cita el martes 5 por la mañana?", "34600000000")
check("dia concreto ofrece ese dia",
      "5 de enero" in r and st.get("booking_slots")
      and all(s["date"] == "2027-01-05"
              for s in st["booking_slots"]))
# 5) disponibilidad sin día ni hora, sin reserva previa
r, st = bot._booking_intent(bot._norm("¿Tenéis citas?"), {},
                            "¿Tenéis citas?", [],
                            sender="34600000000")
check("disponibilidad sin dia ni hora opciones",
      r is not None and "engo hueco" in r
      and "mañanas o por las tardes" not in r)
# 6) cambia de tema y retoma la reserva: punto guardado
st = {"topic": "labios", "stage": "informed", "greeted": True,
      "history": ["x"], "booking_for": "labios",
      "availability_depends_on_day": True,
      "booking_slots": [{"date": "2026-12-30", "time": "16:00"},
                        {"date": "2027-01-05", "time": "10:30"}],
      "booking_date": "2026-12-30"}
r, st = gen("Volviendo a la cita", st)
check("retoma reserva sin repreguntar",
      "30 de diciembre" in r[0] and "5 de enero" in r[0]
      and "mañanas o por las tardes" not in r[0])
# Sin hueco antes de Reyes: informa y espera instrucciones,
# nunca ofrece después por iniciativa propia (28 dic 2026).
bot._docfav_day_slots = lambda day: (
    [] if day <= _date(2027, 1, 5) else _mock_clinic_slots(day))
st = {"stage": "part", "topic": "reserva", "part_asked": True}
r, st = bot._reserva_reply(
    bot._norm("Dependiendo el día, ¿tenéis citas antes de Reyes?"),
    st, "Dependiendo el día, ¿tenéis citas antes de Reyes?",
    "34600000000")
check("sin hueco antes de Reyes informa y espera",
      "no hay huecos libres" in r and "antes de Reyes" in r
      and "otra fecha" in r and not st.get("booking_slots"))
# Docfav caído: deriva una vez, nada inventado
bot._docfav_day_slots = lambda day: None
st = {"stage": "part", "topic": "reserva", "part_asked": True}
r, st = bot._reserva_reply(
    bot._norm("¿Tenéis citas antes de Reyes?"), st,
    "¿Tenéis citas antes de Reyes?", "34600000000")
check("Docfav caido deriva sin inventar",
      "no puedo verificar la agenda" in r and "doctor" not in r and bool(st.get("takeover_until"))
      and "tengo hueco" not in r)
bot._docfav_day_slots = _mock_clinic_slots
# Precio en medio: precio + opciones, ninguno se pierde
st = {"stage": "part", "topic": "reserva", "booking_for": "labios",
      "part_asked": True}
r, st = bot._reserva_reply(
    bot._norm("Dependiendo del día, ¿tenéis citas antes de Reyes? "
              "¿Cuánto cuesta?"),
    st, "Dependiendo del día, ¿tenéis citas antes de Reyes? "
        "¿Cuánto cuesta?", "34600000000")
check("precio en medio con opciones",
      "290" in " ".join(r) and "30 euros de reserva" not in " ".join(r)
      and "tengo hueco" in " ".join(r)
      and "mañanas o por las tardes" not in " ".join(r))
# Postpone no dispara opciones
st = {"stage": "part", "topic": "reserva", "part_asked": True}
r, st = bot._reserva_reply(
    bot._norm("Dependiendo del día, lo pienso y te aviso"), st,
    "Dependiendo del día, lo pienso y te aviso", "34600000000")
check("postpone no ofrece huecos", "tengo hueco" not in r)
# Información pura en un periodo no entra a reserva
r, st = gen("Quiero información de labios en enero")
check("info pura en enero sin huecos",
      "tengo hueco" not in " ".join(r))
# Prompt y validador: miro huecos solo con opciones reales
_p = bot._claude_system_prompt({}, "hola")
check("prompt intencion contexto Maritza",
      "INTENCIÓN Y CONTEXTO" in _p and "Maritza" in _p
      and "antes de Reyes" in _p)
check("validador miro huecos solo bloqueado",
      bot._validate_replies(
          ["Miro qué huecos hay y te digo."], "hola",
          {"greeted": True, "history": ["x"]}) == [])
check("validador miro huecos con opciones pasa",
      len(bot._validate_replies(
          ["Miro qué huecos hay: el martes 5 de enero a las 10:30. "
           "¿Cuál te viene mejor?"], "hola",
          {"greeted": True, "history": ["x"]})) == 1)

# --- 26 Dec 2026: multiintención / Sheila BT (Agustin) ---
# Mock clock still 25 Dec 21:47 Madrid, clinic slots Tue-Fri.
def _join(r):
    return " ".join(r if isinstance(r, list) else [r])
# Replay Sheila: labios -> mañana -> opciones reales, sin día
st = {"topic": "reserva", "stage": "part", "booking_for": "labios",
      "part_asked": True, "greeted": True}
r, st = bot._reserva_reply(bot._norm("Por la mañana"), st,
                           "Por la mañana", "34644121666")
check("Sheila manana ofrece 3 opciones reales",
      "tengo hueco" in r and "¿Qué día" not in r
      and st.get("stage") == "slots"
      and len(st.get("booking_slots") or []) == 3
      and all(x["time"] < "14:00" for x in st["booking_slots"]))
# Variante Sheila: precio primero -> 290 diferenciado + opciones
st = {"topic": "reserva", "stage": "day", "booking_for": "labios",
      "part": "mañana", "greeted": True}
r, st = bot._reserva_reply(
    bot._norm("Quería saber primero el precio"), st,
    "Quería saber primero el precio", "34644121666")
check("Sheila precio primero 290 sin sena sustituta",
      "290" in _join(r) and "30 euros de reserva" not in _join(r)
      and "tengo hueco" in _join(r) and "¿Qué día" not in _join(r)
      and all(x["time"] < "14:00" for x in st["booking_slots"]))
# Prefiere tardes
st = {"topic": "reserva", "stage": "part", "booking_for": "labios",
      "part_asked": True}
r, st = bot._reserva_reply(bot._norm("Por la tarde"), st,
                           "Por la tarde", "34600000000")
check("prefiere tardes opciones tarde",
      "tengo hueco" in r and st.get("booking_slots")
      and all(x["time"] >= "14:00" for x in st["booking_slots"]))
# Sin preferencia sigue mixto 25 dic
st = {"topic": "reserva", "stage": "part", "booking_for": "labios",
      "part_asked": True}
r, st = bot._reserva_reply(bot._norm("Dependiendo del día"), st,
                           "Dependiendo del día", "34600000000")
check("sin preferencia opciones mixtas",
      "tengo hueco" in r and "¿Qué día" not in r)
# Antes de Reyes + mañana: dentro del periodo y franja
st = {"topic": "reserva", "stage": "part", "booking_for": "labios",
      "part_asked": True}
r, st = bot._reserva_reply(
    bot._norm("Por la mañana, ¿tenéis citas antes de Reyes?"), st,
    "Por la mañana, ¿tenéis citas antes de Reyes?", "34600000000")
check("antes de Reyes manana dentro periodo",
      st.get("booking_slots")
      and all(x["date"] <= "2027-01-05" and x["time"] < "14:00"
              for x in st["booking_slots"]))
# Precio labios en contexto, sin reserva
r, st = gen("¿Cuánto vale realizarme el aumento?",
            {"topic": "labios", "stage": "informed", "greeted": True,
             "history": ["x"]})
check("cuanto vale el aumento 290",
      "290" in _join(r) and "30 euros de reserva" not in _join(r))
# Precio + disponibilidad simultáneos
r, st = gen("Quiero cita para labios por la mañana, "
            "¿cuánto cuesta?")
check("precio mas disponibilidad manana",
      "290" in _join(r) and "tengo hueco" in _join(r)
      and "30 euros de reserva" not in _join(r))
# Tratamiento después de hablar valoración
r, st = gen("¿Y el tratamiento de labios cuánto cuesta?",
            {"topic": "reserva", "stage": "part", "greeted": True,
             "history": [{"role": "bot", "text":
                          "La valoración es gratuita."}]})
check("tratamiento tras valoracion precio propio",
      "290" in _join(r) and "30 euros de reserva" not in _join(r))
# Cambia preferencia conservando periodo
st = {"topic": "reserva", "stage": "slots", "booking_for": "labios",
      "part": "mañana",
      "booking_period": {"start": "2026-12-29",
                         "end": "2027-01-05",
                         "label": "antes de Reyes"},
      "booking_slots": [{"date": "2026-12-29", "time": "10:00"}]}
r, st = bot._reserva_reply(bot._norm("Mejor por la tarde"), st,
                           "Mejor por la tarde", "34600000000")
check("cambia preferencia reofrece tarde en periodo",
      st.get("booking_slots")
      and all(x["time"] >= "14:00" and x["date"] <= "2027-01-05"
              for x in st["booking_slots"]))
# Acepta una de tres alternativas -> nombre, sin reconsultar día
st = {"topic": "reserva", "stage": "slots", "booking_for": "labios",
      "part": "mañana",
      "booking_slots": [{"date": "2026-12-29", "time": "10:00"},
                        {"date": "2026-12-30", "time": "11:00"},
                        {"date": "2027-01-05", "time": "10:30"}]}
r, st = bot._slots_reply(bot._norm("El martes 29 a las 10:00"), st,
                         "El martes 29 a las 10:00", "34600000000")
check("acepta una de tres cierra hueco",
      "29 de diciembre a las 10:00" in _join(r)
      and st.get("stage") in ("name", "confirm", "done"))
# Fecha concreta + franja
st = {"topic": "reserva", "stage": "part", "booking_for": "labios",
      "part_asked": True}
r, st = bot._reserva_reply(
    bot._norm("El martes 5 de enero por la mañana"), st,
    "El martes 5 de enero por la mañana", "34600000000")
check("fecha concreta opciones ese dia",
      st.get("booking_slots")
      and all(x["date"] == "2027-01-05"
              for x in st["booking_slots"]))
# Varios tratamientos: precio diferenciado en orden
r, st = gen("¿Cuánto cuestan los labios y la rinomodelación?")
check("varios tratamientos precios diferenciados",
      len(r) >= 2 and "290" in r[0] and "320" in _join(r[1:]))
# Precio en medio de slots retoma opciones
st = {"topic": "reserva", "stage": "slots", "booking_for": "labios",
      "booking_slots": [{"date": "2026-12-29", "time": "10:00"},
                        {"date": "2026-12-30", "time": "11:00"}]}
r, st = bot._slots_reply(bot._norm("¿Cuánto cuesta?"), st,
                         "¿Cuánto cuesta?", "34600000000")
check("precio en medio de slots 290 y retoma",
      "290" in _join(r) and "huecos que te pasé" in _join(r)
      and "30 euros de reserva" not in _join(r))
# Precio de la cita ambiguo con tratamiento: ambos diferenciados
r, st = gen("¿Cuál es el precio de la cita?",
            {"topic": "labios", "stage": "informed", "greeted": True,
             "history": ["x"]})
check("precio cita ambiguo con labios ambos",
      "290" in _join(r) and "valoración es gratuita" in _join(r))
# Precio de la cita sin tratamiento: valoración/seña aprobada
r, st = gen("¿Cuál es el precio de la cita?")
check("precio cita sin tratamiento valoracion",
      "valoración es gratuita" in _join(r)
      and "30 euros de reserva" in _join(r))
# Seña explícita
r, st = gen("¿Cuánto es la seña para reservar?",
            {"topic": "labios", "stage": "informed", "greeted": True,
             "history": ["x"]})
check("sena explicita respuesta sena",
      "30 euros de reserva" in _join(r))
# Precio + pago
st = {"topic": "reserva", "stage": "day", "booking_for": "labios",
      "part": "mañana"}
r, st = bot._reserva_reply(
    bot._norm("¿Cuánto cuesta y cómo se paga?"), st,
    "¿Cuánto cuesta y cómo se paga?", "34600000000")
check("precio mas pago diferenciado",
      "290" in _join(r) and "Bizum" in _join(r)
      and "tengo hueco" in _join(r))
# Botox precio sin zona: zona primero, sin seña
r, st = gen("Quiero botox, ¿cuánto cuesta?")
check("botox precio sin zona zona primero",
      "¿En qué zona" in _join(r)
      and "30 euros de reserva" not in _join(r))
# Sin huecos en la franja pedida: informa y espera, nunca
# ofrece la otra franja (28 dic 2026).
bot._docfav_day_slots = lambda day: [
    x for x in _mock_clinic_slots(day)
    if x["from_utc"][11:16] >= "13:00"]  # 14:00 Madrid
st = {"topic": "reserva", "stage": "part", "booking_for": "labios",
      "part_asked": True}
r, st = bot._reserva_reply(bot._norm("Por la mañana"), st,
                           "Por la mañana", "34600000000")
check("sin huecos manana informa y espera",
      "no hay huecos libres" in r and "por la mañana" in r
      and "otra fecha" in r and not st.get("booking_slots"))
bot._docfav_day_slots = _mock_clinic_slots
# Docfav caído con franja: deriva sin inventar
bot._docfav_day_slots = lambda day: None
st = {"topic": "reserva", "stage": "part", "booking_for": "labios",
      "part_asked": True}
r, st = bot._reserva_reply(bot._norm("Por la mañana"), st,
                           "Por la mañana", "34600000000")
check("Docfav caido franja deriva sin inventar",
      "no puedo verificar la agenda" in r and "doctor" not in r and "tengo hueco" not in r
      and bool(st.get("takeover_until")))
bot._docfav_day_slots = _mock_clinic_slots
# Postpone/comparar no dispara opciones ni seña
r, st = gen("Estoy mirando precios de labios, me lo pienso",
            {"topic": "labios", "stage": "informed", "greeted": True,
             "history": ["x"]})
check("comparar precios no dispara huecos",
      "tengo hueco" not in _join(r)
      and "30 euros de reserva" not in _join(r))
# Info pura no dispara
r, st = gen("Quiero información de labios, ¿cuánto cuesta?")
check("info pura precio sin huecos",
      "290" in _join(r) and "tengo hueco" not in _join(r))
# Prompt + validador multiintención
_p = bot._claude_system_prompt({}, "hola")
check("prompt multiintencion Sheila",
      "MULTIINTENCIÓN" in _p and "Sheila" in _p
      and "Por la mañana" in _p)
check("validador sena sustituta corregida",
      "290" in _join(bot._validate_replies(
          ["La valoración es gratuita, lo que se abonan son 30 "
           "euros de reserva de cita."],
          "Quería saber primero el precio",
          {"greeted": True, "history": ["x"],
           "booking_for": "labios", "part": "mañana"})))
check("validador dia repreguntado con franja bloqueado",
      bot._validate_replies(
          ["Perfecto. ¿Qué día te vendría bien?"], "Por la mañana",
          {"greeted": True, "history": ["x"],
           "part": "mañana"}) == [])
# --- Flujo de pagos (Agustin, 26 dic 2026) ---
# Precio + pago labios: total, seña 30 descontada, tarjeta/Bizum, sin enlace
r, st = gen("¿Cuánto cuestan los labios y cómo se paga?",
            {"topic": "labios", "stage": "informed", "greeted": True,
             "history": ["x"]})
check("pago labios total sena tarjeta bizum sin enlace",
      "290" in _join(r) and "seña de 30" in _join(r)
      and "descuenta del tratamiento" in _join(r)
      and "tarjeta" in _join(r) and "Bizum" in _join(r)
      and "buy.stripe.com" not in _join(r))
# Precio + pago + mañanas: opciones reales, sin enlace
st = {"topic": "reserva", "stage": "part", "booking_for": "labios",
      "part_asked": True}
r, st = bot._reserva_reply(
    bot._norm("¿Cuánto cuesta, cómo se paga? Prefiero por la mañana"),
    st, "¿Cuánto cuesta, cómo se paga? Prefiero por la mañana",
    "34600000000")
check("pago mas mananas opciones sin enlace",
      "290" in _join(r) and "tengo hueco" in _join(r)
      and "buy.stripe.com" not in _join(r)
      and st.get("stage") == "slots")
# Precio de la cita + pago ambiguo: diferenciado, sin enlace
r, st = gen("¿Cuál es el precio de la cita y cómo se paga?",
            {"topic": "labios", "stage": "informed", "greeted": True,
             "history": ["x"]})
check("pago cita ambiguo diferenciado sin enlace",
      "290" in _join(r) and "valoración es gratuita" in _join(r)
      and "tarjeta" in _join(r) and "Bizum" in _join(r)
      and "buy.stripe.com" not in _join(r))
# Bizum explícito
r, st = gen("¿Puedo pagar la seña por Bizum?",
            {"topic": "labios", "stage": "informed", "greeted": True,
             "history": ["x"]})
check("bizum explicito sin enlace",
      "Bizum" in _join(r) and "30" in _join(r)
      and "buy.stripe.com" not in _join(r))
# Validador: enlace Stripe en precio/pago se bloquea; en confirmación pasa
_out = bot._validate_replies(
    ["Se paga aquí: " + bot.STRIPE_PAYMENT_LINK],
    "¿Cuánto cuesta y cómo se paga?",
    {"greeted": True, "history": ["x"], "booking_for": "labios"})
check("validador bloquea enlace pre-eleccion",
      "buy.stripe.com" not in _join(_out))
_conf = bot._confirmation_text("Ana", "2026-12-29", "17:00")
_conf_st = {"greeted": True, "history": ["x"]}
bot._authorize_confirmation(_conf_st, "appt-y", "2026-12-29", "17:00")
_out = bot._validate_replies([_conf], "17:00", _conf_st)
check("validador permite enlace en confirmacion",
      bot.STRIPE_PAYMENT_LINK in _join(_out))
check("prompt flujo pagos",
      "FLUJO DE PAGOS" in bot._claude_system_prompt({}, "hola"))
# Elección/formalización: enlace una vez, estado pendiente, nunca pagado
bot._docfav_find_appointment = lambda cid, start: None
bot._docfav_is_start_free = lambda day, t, dur: True
bot._docfav_create_appointment = lambda cid, svc, start, end: "appt-pago"
bot._docfav_verify_appointment = _verified_result
_st_pay = {"patient_checked": True, "client_id": "cli-pago",
           "patient_name": "Ana", "booking_date": "2026-12-29",
           "booking_time": "17:00", "topic": "reserva",
           "booking_for": "labios"}
_status, _text, _stp = bot._book_appointment(
    dict(_st_pay), "34655555560")
check("formalizacion enlace una vez pendiente no pagado",
      _status == "booked"
      and _text.count(bot.STRIPE_PAYMENT_LINK) == 1
      and _stp["payment"]["status"] == "link_sent_pending_payment"
      and _stp["payment"]["appointment_id"] == "appt-pago"
      and _stp["payment"]["amount_eur"] == 30
      and _stp["payment"]["paid_verified_at"] is None)
# Reintento misma cita: no duplica cita ni reenvía enlace
bot._docfav_find_appointment = lambda cid, start: {"id": "appt-pago"}
_status, _text2, _stp = bot._book_appointment(_stp, "34655555560")
check("reintento no duplica enlace ni marca pagado",
      _status == "booked"
      and bot.STRIPE_PAYMENT_LINK not in _text2
      and _stp["payment"]["link_sent_count"] == 1
      and _stp["payment"]["status"] == "link_sent_pending_payment")
# Reenvío solo explícito
r, _stp2 = bot.generate_replies(
    "¿Me pasas el enlace otra vez?", dict(_stp),
    sender="34655555560")
check("reenvio explicito enlace sigue pendiente",
      bot.STRIPE_PAYMENT_LINK in _join(r)
      and _stp2["payment"]["link_sent_count"] == 2
      and _stp2["payment"]["status"] == "link_sent_pending_payment")
# Postpone/comparar con pago: sin empuje ni enlace
r, st = gen("Estoy comparando precios de labios, ¿cómo se paga? Me lo pienso",
            {"topic": "labios", "stage": "informed", "greeted": True,
             "history": ["x"]})
check("comparar pago sin enlace ni huecos",
      "buy.stripe.com" not in _join(r)
      and "tengo hueco" not in _join(r))
# Webhook Stripe: sin secreto fail-closed; firma válida verifica; duplicado no
import hashlib as _hl, hmac as _hm, json as _json, os as _os2
_os2.environ.pop("STRIPE_WEBHOOK_SECRET", None)
_code, _ct, _body = bot.dispatch_post(
    "/stripe-webhook", {}, b"{}", {})
check("stripe webhook sin secreto 503", _code == 503)
bot._states["34655555560"] = dict(_stp)
_ev = {"id": "evt_test_1", "type": "checkout.session.completed",
       "data": {"object": {"id": "cs_test_1",
                           "payment_status": "paid",
                           "amount_total": 3000, "currency": "eur",
                           "metadata": {"appointment_id": "appt-pago"}}}}
_raw = _json.dumps(_ev).encode()
_ts = str(int(bot._now().timestamp()))
_os2.environ["STRIPE_WEBHOOK_SECRET"] = "test-signing-secret"
_sig = _hm.new(b"test-signing-secret", (_ts + ".").encode() + _raw,
               _hl.sha256).hexdigest()
_code, _ct, _body = bot.dispatch_post(
    "/stripe-webhook", {}, _raw,
    {"Stripe-Signature": "t=%s,v1=%s" % (_ts, _sig)})
check("stripe webhook firma valida marca pagado verificado",
      _code == 200
      and bot._states["34655555560"]["payment"]["status"]
      == "paid_verified")
_code, _ct, _body = bot.dispatch_post(
    "/stripe-webhook", {}, _raw,
    {"Stripe-Signature": "t=%s,v1=%s" % (_ts, _sig)})
check("stripe webhook duplicado idempotente",
      _code == 200 and b'"duplicate": true' in _body
      and bot._states["34655555560"]["payment"]["stripe_event_ids"]
      == ["evt_test_1"])
_code, _ct, _body = bot.dispatch_post(
    "/stripe-webhook", {}, _raw,
    {"Stripe-Signature": "t=%s,v1=bad" % _ts})
check("stripe webhook firma mala 400", _code == 400)
_os2.environ.pop("STRIPE_WEBHOOK_SECRET", None)
bot._states.pop("34655555560", None)


# --- 26 Dec 2026: English script path (Farida residual) ---
# Realistic clinic grid Tue-Fri 10:30-20:00 Madrid.
bot._now = lambda: datetime(2026, 12, 24, 12, 40,
                            tzinfo=timezone.utc)  # 13:40 Madrid
def _mock_realistic_slots(day):
    if day.weekday() in (0, 5, 6) or (day.month, day.day) in (
            (12, 25), (12, 31), (1, 1), (1, 6)):
        return []
    base = datetime(day.year, day.month, day.day, 9, 30,
                    tzinfo=timezone.utc)  # 10:30 Madrid
    return [{"from_utc": (base + timedelta(minutes=15 * i)).isoformat(),
             "available": True} for i in range(38)]
bot._docfav_day_slots = _mock_realistic_slots
st = {"topic": "reserva", "stage": "part", "booking_for": "botox",
      "part_asked": True, "greeted": True, "lang": "en"}
r, st = bot._reserva_reply(bot._norm("Mornings"), st,
                           "Mornings", "34600295472")
check("EN Mornings solo mananas desde 10:30",
      "In the morning I have availability" in r
      and "09:00" not in r and st.get("part") == "mañana"
      and all("10:30" <= x["time"] < "14:00"
              for x in st["booking_slots"]))
r, st = bot._reserva_reply(bot._norm("The first one"), st,
                           "The first one", "34600295472")
check("EN elige primera pide nombre en ingles",
      "full name" in r and st.get("stage") == "name")
check("EN confirmacion en ingles con enlace",
      "Your appointment is" in bot._confirmation_text(
          "Farida", "2026-12-29", "13:30", lang="en")
      and "Payment link:" in bot._confirmation_text(
          "Farida", "2026-12-29", "13:30", lang="en"))
st = {"topic": "reserva", "stage": "part", "booking_for": "labios",
      "part_asked": True, "greeted": True}
r, st = bot._reserva_reply(bot._norm("Afternoons"), st,
                           "Afternoons", "34600000000")
check("EN Afternoons solo tardes",
      "In the afternoon" in r
      and all(x["time"] >= "14:00" for x in st["booking_slots"]))
st = {"topic": "reserva", "stage": "part", "booking_for": "labios",
      "part_asked": True, "greeted": True}
r, st = bot._reserva_reply(
    bot._norm("Depending on the day, do you have appointments "
              "before New Year?"), st,
    "Depending on the day, do you have appointments before "
    "New Year?", "34600000000")
check("EN depending before New Year opciones reales",
      "before New Year" in r and st.get("booking_slots")
      and all(x["date"] <= "2026-12-31"
              for x in st["booking_slots"]))
st = {"topic": "reserva", "stage": "day", "booking_for": "labios",
      "part": "mañana", "greeted": True, "lang": "en"}
r, st = bot._reserva_reply(
    bot._norm("How much is it and how can I pay?"), st,
    "How much is it and how can I pay?", "34600000000")
check("EN precio pago sin enlace hasta formalizar",
      "290" in _join(r) and "30 € deposit" in _join(r)
      and "buy.stripe" not in _join(r)
      and "In the morning" in _join(r))
r, st = bot._booking_intent(
    bot._norm("Okay, I'd like to book an appointment please"),
    {"greeted": True},
    "Okay, I'd like to book an appointment please",
    ["botox"], "34600295472")
check("EN book appointment entra reserva en ingles",
      r is not None and "mornings or afternoons" in r
      and st.get("lang") == "en")
bot._docfav_day_slots = lambda day: None
st = {"topic": "reserva", "stage": "part", "booking_for": "labios",
      "part_asked": True, "greeted": True, "lang": "en"}
r, st = bot._reserva_reply(bot._norm("Mornings"), st,
                           "Mornings", "34600000000")
check("EN Docfav caido deriva en ingles",
      "can't verify the agenda" in r)
bot._docfav_day_slots = _mock_realistic_slots
bot._now = _orig_now



# Labios +34668528028, 26 dic 2026: posterga por horarios + precio
# en el mismo batch NO reabre reserva con huecos.
_st_lab = {"topic": "labios", "stage": "informed", "greeted": True,
           "history": ["x"]}
r, st = bot.generate_replies(
    "Vale perfecto, aún no cuento con mis horarios de la semana "
    "que viene por lo tanto me pondría en contacto para agendar "
    "visita para la valoración\nAproximadamente me podrías "
    "indicar el costo del tratamiento o al menos un rango del "
    "coste?", dict(_st_lab), sender="34668528028")
check("posterga horarios + costo: precio sin huecos",
      "290" in _join(r) and "tengo hueco" not in _join(r)
      and "cuál te viene mejor" not in _join(r)
      and "mañanas" not in _join(r)
      and "buy.stripe" not in _join(r)
      and "Cuando tengas tus horarios" in _join(r))
r, st = bot.generate_replies(
    "Aún no tengo mis horarios, me pondría en contacto para "
    "agendar", dict(_st_lab), sender="34668528028")
check("posterga horarios sin precio: acuse sin huecos",
      "tengo hueco" not in _join(r) and "290" not in _join(r)
      and st.get("stage") == "done")
r, st = bot.generate_replies(
    "No sé mis horarios todavía, ya te aviso. ¿Cuánto cuesta y "
    "cómo se paga?", dict(_st_lab), sender="34668528028")
check("posterga horarios + pago: precio/pago sin enlace ni huecos",
      "290" in _join(r) and "tarjeta o por Bizum" in _join(r)
      and "buy.stripe" not in _join(r)
      and "tengo hueco" not in _join(r))
r, st = bot.generate_replies(
    "I don't have my schedule yet, I'll contact you. "
    "How much is it?", dict(_st_lab), sender="34668528028")
check("EN postpone schedule + price: no slots",
      "290" in _join(r) and "availability" not in _join(r)
      and "suits you best" not in _join(r)
      and "Whenever you're ready" in _join(r))
bot._docfav_day_slots = _mock_realistic_slots
# Fecha fijada: sin fijar, el 31 dic el próximo miércoles es
# 6 ene (festivo en el mock) y el caso dejaba de probar la
# reapertura. Lunes 28 dic -> miércoles 30 dic con hueco.
bot._now = lambda: datetime(2026, 12, 28, 9, 0,
                            tzinfo=timezone.utc)
r, st = bot.generate_replies(
    "Aún no tengo mis horarios, ya te aviso. Mejor el miércoles",
    dict(_st_lab), sender="34668528028")
check("reapertura explicita mejor el miercoles si huecos",
      "hueco el miércoles" in _join(r))
bot._now = _orig_now
out = bot._validate_replies(
    ["El tratamiento de labios tiene un valor de 290€.",
     "Sí, la próxima semana tengo hueco el miércoles 30 de "
     "diciembre a las 18:15, 18:45 y 19:15. ¿Cuál te viene mejor?"],
    "aún no cuento con mis horarios, me pondría en contacto. "
    "¿El costo?", dict(_st_lab))
check("validador posterga horarios quita huecos",
      "290" in " ".join(out) and "tengo hueco" not in " ".join(out)
      and "18:15" not in " ".join(out))
check("prompt posterga horarios + precio",
      "Postergar por horarios + precio" in
      bot._claude_system_prompt({}, "hola"))

# Familia postergacion completa (Agustin, 26 dic 2026 19:56):
# consultar ahora y reservar despues, ES/EN, sin huecos/sena/enlace.
for _v in [
        "Cuando sepa mi agenda te escribo, ¿cuánto cuesta?",
        "Te escribo luego, ¿cuánto cuesta?",
        "Lo dejo para más adelante, ¿cuánto cuesta?",
        "Primero quiero informarme, ¿cuánto cuesta?",
        "Solo quería saber el precio",
        "No puedo elegir ahora, ¿cuánto cuesta?",
        "Todavía no quiero reservar, solo el precio",
        "No estoy preparada para elegir una cita, ¿cuánto cuesta?",
        "De momento solo quiero información, ¿cuánto cuesta?",
        "Let me think, how much is it?",
        "I'll get back to you, how much is it?",
        "I just wanted information, how much is it?",
        "I don't want to book yet, how much is it?"]:
    r, st = bot.generate_replies(_v, dict(_st_lab),
                                 sender="34668528028")
    check("posterga familia: " + _v[:38],
          "290" in _join(r) and "tengo hueco" not in _join(r)
          and "availability" not in _join(r)
          and "mañanas o por las tardes" not in _join(r)
          and "buy.stripe" not in _join(r)
          and "30 euros de reserva" not in _join(r))
r, st = bot.generate_replies(
    "Estoy considerando reservar, ¿cuánto cuesta?",
    dict(_st_lab), sender="34668528028")
check("considerando reservar: precio primero, avance suave",
      "290" in _join(r) and "mañanas o por las tardes" in _join(r)
      and "tengo hueco" not in _join(r))
r, st = bot.generate_replies(
    "Quiero reservar ahora", dict(_st_lab), sender="34668528028")
check("reservar ahora si avanza",
      "mañanas o por las tardes" in _join(r))
check("prompt familia intencion postergacion",
      "Familia completa de intención" in
      bot._claude_system_prompt({}, "hola"))


# Recordatorios automaticos Alba (23 Dec 2026): Docfav no envia,
# Alba crea tareas persistentes, dedupe cita+fecha, cambio actualiza,
# cancelacion elimina, pausa no envia, estados por status webhook.
bot.REMINDERS_FILE = "/tmp/test-reminders.json"
_os.environ["REMINDER_SEND_DELAY_SECONDS"] = "0"
bot._reminders.clear()
_now_r = bot._now()
def _appt(aid, hours, status="confirmed", phone="34611111111"):
    start = _now_r + timedelta(hours=hours)
    return {"id": aid, "client_id": "cli-r", "client_name": "Ana Test",
            "client_phone": phone, "service_name": "Labios",
            "service_id": bot.SERVICE_LABIOS,
            "staff_id": bot.DOCFAV_STAFF_ID,
            "calendar_id": bot.DOCFAV_CALENDAR_ID,
            "status": status,
            "booked_from": start.astimezone(timezone.utc).isoformat(),
            "booked_to": (start + timedelta(minutes=30)).astimezone(
                timezone.utc).isoformat()}
def _reminder_appts_on(day):
    out = []
    seen = set()
    for t in bot._reminders.values():
        if t.get("appointment_id") in seen:
            continue
        seen.add(t.get("appointment_id"))
        out.append({"id": t.get("appointment_id"),
                    "client_id": t.get("client_id"),
                    "booked_from": t.get("booked_from"),
                    "booked_to": t.get("booked_to"),
                    "service_id": t.get("service_id"),
                    "staff_id": t.get("staff_id"),
                    "calendar_id": t.get("calendar_id"),
                    "status": "confirmed"})
    return out
bot._docfav_appointments_on = _reminder_appts_on
bot._sync_reminders([_appt("r1", 72)], now=_now_r)
check("recordatorios 48h y 24h creados",
      bot._reminders["r1:24"]["status"] == "pendiente"
      and bot._reminders["r1:48"]["status"] == "pendiente"
      and bot._parse_utc(bot._reminders["r1:48"]["send_at"])
      == bot._parse_utc(bot._reminders["r1:48"]["booked_from"])
      - timedelta(hours=48)
      and bot._parse_utc(bot._reminders["r1:24"]["send_at"])
      == bot._parse_utc(bot._reminders["r1:24"]["booked_from"])
      - timedelta(hours=24)
      and bot._reminders["r1:24"]["template"] == "recordatorio"
      and bot._reminders["r1:48"]["template"] == "recordatorio")
check("recordatorio hora Europe/Madrid",
      bot._reminders["r1:24"]["when_es"] == bot._reminder_when_es(
          bot._parse_utc(bot._reminders["r1:24"]["booked_from"]))
      and bot._parse_utc(bot._reminders["r1:24"]["booked_from"])
      .astimezone(bot.MADRID_TZ).strftime("%H:%M")
      in bot._reminders["r1:24"]["when_es"])
bot._sync_reminders([_appt("r1", 72)], now=_now_r)
check("recordatorio dedupe cita+fecha",
      len(bot._reminders) == 2)
# Persistencia: guardar y recargar (reinicio)
bot._save_reminders(); bot._reminders.clear(); bot._load_reminders()
check("recordatorio persiste tras reinicio",
      bot._reminders.get("r1:24", {}).get("status") == "pendiente"
      and bot._reminders.get("r1:48", {}).get("status") == "pendiente")
# Cambio de fecha actualiza ambas tareas
bot._sync_reminders([_appt("r1", 96)], now=_now_r)
check("recordatorio cambio actualiza fecha",
      bot._reminders["r1:48"]["status"] == "pendiente"
      and bot._reminders["r1:24"]["status"] == "pendiente"
      and bot._parse_utc(bot._reminders["r1:24"]["booked_from"])
      > _now_r + timedelta(hours=90))
# Cancelacion elimina los pendientes; lectura fallida no toca nada
bot._sync_reminders([_appt("r1", 96, status="cancelled")], now=_now_r)
check("recordatorio cancelado con la cita",
      bot._reminders["r1:48"]["status"] == "cancelado"
      and bot._reminders["r1:24"]["status"] == "cancelado")
bot._sync_reminders([_appt("r2", 47)], now=_now_r)
bot._register_reminder_appointment(_appt("r4", 47.5, phone="34633333333"))
bot._sync_reminders(None, now=_now_r)
check("recordatorio Docfav caido no cancela",
      bot._reminders["r2:48"]["status"] == "pendiente")
# Pausa: vencido dentro de gracia pero no se envia
_sent_tpl = []
_lock_held = []
def _tpl_ok(to, t, lang, params):
    _sent_tpl.append((to, t, lang, params))
    _lock_held.append(bot._send_lock.locked())
    return True, "wamid.rem%d" % len(_sent_tpl)
bot._send_whatsapp_template = _tpl_ok
_os.environ["BOT_PAUSED"] = "1"
check("recordatorio pausa no envia",
      bot._send_due_reminders(now=_now_r) == 0 and not _sent_tpl
      and bot._reminders["r2:48"]["status"] == "pendiente")
# Sin pausa: secuencial por send_at, plantilla oficial (fuera de
# ventana 24h), bajo el mismo lock que las conversaciones
_os.environ.pop("BOT_PAUSED", None)
check("recordatorio 48h secuencial plantilla y lock",
      bot._send_due_reminders(now=_now_r) == 2
      and [t[0] for t in _sent_tpl]
      == ["34611111111", "34633333333"]
      and {t[1] for t in _sent_tpl} == {"recordatorio"}
      and all(t[2] == "es" and t[3][0] == "Ana"
              and len(t[3]) == 2
              and " a las " in t[3][1] for t in _sent_tpl)
      and all(_lock_held)
      and bot._reminders["r2:48"]["status"] == "enviado"
      and bot._reminders["r2:24"]["status"] == "pendiente")
# Tarea 24h persistida con la plantilla ausente en Meta
# (recordatorio_24hs, error 132001 el 30 dic): al enviar manda la
# configuracion actual verificada, con SUS 2 parametros, no los 4
# de la plantilla vieja guardada en la tarea.
bot._reminders["r2:24"]["template"] = "recordatorio_24hs"
bot._reminders["r4:24"]["template"] = "recordatorio_24hs"
check("recordatorio 24h usa plantilla verificada y 2 parametros",
      bot._send_due_reminders(now=_now_r + timedelta(hours=25)) == 2
      and {t[1] for t in _sent_tpl[2:]} == {"recordatorio"}
      and all(len(t[3]) == 2 and t[3][0] == "Ana"
              and " a las " in t[3][1] for t in _sent_tpl[2:])
      and bot._reminders["r2:24"]["status"] == "enviado")
check("recordatorio no reenvia",
      bot._send_due_reminders(now=_now_r + timedelta(hours=25)) == 0
      and len(_sent_tpl) == 4)
# Status webhook: entregado
bot._update_reminder_statuses({"entry": [{"changes": [{"value": {
    "statuses": [{"id": "wamid.rem1", "status": "delivered",
                  "recipient_id": "34611111111"}]}}]}]})
check("recordatorio entregado por status",
      bot._reminders["r2:48"]["status"] == "entregado")
# Confirmo registra sin responder
check("recordatorio Confirmo registra",
      bot._mark_reminder_confirmed("34611111111") is True
      and bot._reminders["r2:48"]["confirmed_by_patient"] is True)
# Cita dentro de la ventana: 48h nace expirado, 24h pendiente;
# fallo de envio queda fallido
bot._register_reminder_appointment(_appt("r3", 23, phone="34622222222"))
bot._send_whatsapp_template = lambda to, t, lang, params: (
    False, "HTTP 400")
bot._send_due_reminders(now=_now_r)
check("recordatorio tardio expirado y fallido registrado",
      bot._reminders["r3:48"]["status"] == "expirado"
      and bot._reminders["r3:24"]["status"] == "fallido")
# Atrasados: vencido hace mas de la gracia (6h) nunca se envia
bot._send_whatsapp_template = _tpl_ok
bot._register_reminder_appointment(_appt("r5", 72, phone="34644444444"))
_n = len(_sent_tpl)
bot._send_due_reminders(now=_now_r + timedelta(hours=31))
check("recordatorio atrasado expirado no enviado",
      bot._reminders["r5:48"]["status"] == "expirado"
      and "expirado" in (bot._reminders["r5:48"]["error"] or "")
      and bot._reminders["r5:24"]["status"] == "pendiente"
      and len(_sent_tpl) == _n)
# Cita ya pasada: ambos expirados, nada sale
bot._register_reminder_appointment(_appt("r6", 72, phone="34655555555"))
bot._send_due_reminders(now=_now_r + timedelta(hours=80))
check("recordatorio cita pasada expirado",
      bot._reminders["r6:48"]["status"] == "expirado"
      and bot._reminders["r6:24"]["status"] == "expirado"
      and len(_sent_tpl) == _n)
# Pausa larga y reactivacion: el 48h expira en pausa, al reactivar
# solo sale el 24h vigente, sin rafaga de atrasados
bot._register_reminder_appointment(_appt("r7", 72, phone="34666666666"))
_os.environ["BOT_PAUSED"] = "1"
bot._send_due_reminders(now=_now_r + timedelta(hours=50))
check("recordatorio expira en pausa sin enviar",
      bot._reminders["r7:48"]["status"] == "expirado"
      and bot._reminders["r7:24"]["status"] == "pendiente"
      and len(_sent_tpl) == _n)
_os.environ.pop("BOT_PAUSED", None)
check("reactivacion solo envia recordatorio vigente",
      bot._send_due_reminders(now=_now_r + timedelta(hours=50)) == 1
      and _sent_tpl[-1][0] == "34666666666"
      and _sent_tpl[-1][1] == "recordatorio"
      and len(_sent_tpl[-1][3]) == 2
      and _sent_tpl[-1][3][0] == "Ana")
# Registro inmediato al confirmar (sin reconciliar otras citas) y
# cancelacion inmediata de sus pendientes
bot._register_reminder_appointment(_appt("r8", 72,
                                         phone="34677777777"))
check("recordatorio creado al confirmar sin tocar otros",
      bot._reminders["r8:48"]["status"] == "pendiente"
      and bot._reminders["r8:24"]["status"] == "pendiente"
      and bot._reminders["r7:24"]["status"] == "enviado")
bot._cancel_reminders_for("r8")
check("recordatorio cancelado al cancelar cita",
      bot._reminders["r8:48"]["status"] == "cancelado"
      and bot._reminders["r8:24"]["status"] == "cancelado")
# Migracion en sync: una tarea pendiente ya creada con la plantilla
# ausente se actualiza a la verificada sin duplicar ni cambiar fecha
bot._register_reminder_appointment(_appt("r9", 72,
                                         phone="34688888888"))
bot._reminders["r9:24"]["template"] = "recordatorio_24hs"
_send_at_r9 = bot._reminders["r9:24"]["send_at"]
bot._sync_reminders([_appt("r9", 72, phone="34688888888")],
                    now=_now_r)
check("recordatorio pendiente migra plantilla sin duplicar",
      bot._reminders["r9:24"]["template"] == "recordatorio"
      and bot._reminders["r9:24"]["send_at"] == _send_at_r9
      and bot._reminders["r9:24"]["status"] == "pendiente")
del bot._reminders["r9:48"], bot._reminders["r9:24"]
bot._reminders.clear(); bot._save_reminders()



# --- 27 Dec 2026: día concreto + franja sin hueco (caso real
# +34644761717). Simulacion con horarios realistas: miercoles 30
# solo tarde, libres 17:30 y 18:15; manana sin agenda.
bot._madrid_now = lambda: datetime(2026, 12, 27, 17, 15,
                                   tzinfo=bot.MADRID_TZ)
def _mock_wed_afternoon(day):
    if day.isoformat() == "2026-12-30":
        times = ["17:30", "17:45", "18:15", "18:30"]
    elif day.weekday() < 5 and day.isoformat() not in (
            "2026-12-31", "2027-01-01"):
        times = ["10:30", "10:45", "11:00", "11:15"]
    else:
        times = []
    return [{"from_utc": datetime(
        day.year, day.month, day.day, int(t[:2]), int(t[3:]),
        tzinfo=bot.MADRID_TZ).astimezone(timezone.utc).isoformat(),
        "available": True} for t in times]
bot._docfav_day_slots = _mock_wed_afternoon
# Replay exacto batch + franja
st = {"greeted": True, "history": ["x"]}
r, st = gen("Si\nHave a los\nQue diaponibislidae hay?\n"
            "Para el miércoles por ejemplo", st)
check("typo disponibilidad dia puntual ofrece ese dia directo",
      "miércoles 30 de diciembre" in _join(r)
      and "17:30" in _join(r) and "18:15" in _join(r)
      and "mañana o por la tarde" not in _join(r)
      and st.get("booking_date") == "2026-12-30"
      and "doctor" not in _join(r))
r, st = gen("Por la mañana", st)
check("miercoles manana sin hueco informa y espera",
      "no hay huecos libres" in _join(r)
      and "miércoles 30 de diciembre" in _join(r)
      and "por la mañana" in _join(r)
      and "17:30" not in _join(r) and "18:15" not in _join(r)
      and "doctor" not in _join(r)
      and not st.get("booking_slots"))
# Día+franja en un solo mensaje, franja llena/sin agenda
r, st = gen("¿Qué disponibilidad hay para el miércoles por la mañana?",
            {"greeted": True, "history": ["x"]})
check("dia franja un mensaje sin hueco informa y espera",
      "no hay huecos libres" in _join(r)
      and "por la mañana" in _join(r)
      and "17:30" not in _join(r) and "doctor" not in _join(r)
      and not st.get("booking_slots"))
# Franja con hueco ese día: ofrece ese día, sin derivar
r, st = gen("¿Tenéis hueco el miércoles por la tarde?",
            {"greeted": True, "history": ["x"]})
check("miercoles tarde huecos reales ese dia",
      "17:30" in _join(r) and "18:15" in _join(r)
      and all(s["date"] == "2026-12-30"
              for s in st.get("booking_slots") or []))
# Typos de disponibilidad familia completa
for _typo in ("diaponibislidae", "disponiblidad",
              "disponivilidad", "dispoibilidad"):
    check("typo disponibilidad " + _typo,
          bot._mentions_availability(
              bot._norm("que " + _typo + " hay")))
# Vale tras promesa de huecos: cumple con opciones reales
st = {"greeted": True, "topic": "reserva", "stage": "part",
      "part": "mañana", "booking_date": "2026-12-30",
      "history": [{"role": "bot", "text":
                   "Apuntado, el miércoles por la mañana. Ahora te "
                   "paso los huecos libres de esa franja."}]}
r, st = gen("Vale", st)
check("vale tras promesa cumple sin ampliar franja",
      "no hay huecos libres" in _join(r)
      and "17:30" not in _join(r) and "doctor" not in _join(r)
      and "mañanas o por las tardes" not in _join(r))
# Validador: promesa sin opciones y holding con día/franja
check("validador promesa huecos sin opciones bloqueada",
      bot._validate_replies(
          ["Ahora te paso los huecos libres de esa franja."],
          "vale", {"greeted": True, "history": ["x"]}) == [])
check("validador holding con dia franja bloqueado",
      bot._validate_replies(
          [bot.HOLDING_REPLY],
          "que disponibilidad hay el miercoles por la manana",
          {"greeted": True, "history": ["x"]}) == [])
check("validador holding desconocido real pasa",
      len(bot._validate_replies(
          [bot.HOLDING_REPLY], "hacen trasplante de cejas",
          {"greeted": True, "history": ["x"]})) == 1)
# Prompt completo familia
_p = bot._claude_system_prompt({}, "hola")
# Periodo abierto: pregunta franja una vez, luego opciones dentro
st = {"greeted": True, "history": ["x"]}
r, st = gen("¿Qué disponibilidad hay de aquí al miércoles?", st)
check("periodo abierto pregunta franja una vez",
      "mañanas o por las tardes" in _join(r)
      and st.get("booking_period", {}).get("end") == "2026-12-30")
r, st = gen("Por la mañana", st)
check("periodo abierto opciones reales dentro del periodo",
      st.get("booking_slots")
      and 3 <= len(st["booking_slots"]) <= 4
      and all(s["date"] <= "2026-12-30" and s["time"] < "14:00"
              for s in st["booking_slots"])
      and "doctor" not in _join(r))
# Dependiendo del día / antes de Reyes sigue directo (sin repreguntar)
r, st = gen("Dependiendo del día, ¿tenéis citas antes de Reyes?",
            {"greeted": True, "history": ["x"],
             "topic": "reserva", "stage": "part", "part_asked": True})
check("dependiendo antes de Reyes directo sin repreguntar",
      "tengo hueco" in _join(r)
      and "mañanas o por las tardes" not in _join(r))
check("prompt disponibilidad real contexto completo",
      "DISPONIBILIDAD REAL, CONTEXTO COMPLETO" in _p
      and "chequea en Docfav ANTES" in _p
      and "diaponibislidae" in _p)


# --- Especificacion ChatGPT A-J disponibilidad/contexto 27 dic ---
# A/B/C afirmativas breves tras promesa: continua sin derivar
for _aff in ("Vale", "Perfecto", "Sí, dime", "De acuerdo"):
    _st = {"greeted": True, "topic": "reserva", "stage": "part",
           "part": "mañana", "booking_date": "2026-12-30",
           "history": [{"role": "bot", "text":
                        "Ahora te paso los huecos libres."}]}
    r, _st = gen(_aff, _st)
    check("A-J afirmativa breve continua: " + _aff,
          "no hay huecos libres" in _join(r)
          and "17:30" not in _join(r)
          and "doctor" not in _join(r))
# D varios mensajes seguidos en un batch
r, st = gen("¿Tienes algo el miércoles?\nPor la mañana, si puede ser.\nGracias.",
            {"greeted": True, "history": ["x"]})
check("A-J D varios mensajes reune dia franja",
      "no hay huecos libres" in _join(r)
      and "por la mañana" in _join(r)
      and "17:30" not in _join(r) and "doctor" not in _join(r))
# E cambio de franja: actualiza y consulta tarde
st = {"greeted": True, "topic": "reserva", "stage": "part",
      "part": "mañana", "booking_date": "2026-12-30", "history": ["x"]}
r, st = gen("Mejor por la tarde", st)
check("A-J E cambio franja tarde mismo dia",
      "17:30" in _join(r) and st.get("part") == "tarde"
      and all(s["date"] == "2026-12-30" for s in st.get("booking_slots") or []))
# F cambio de dia mantiene manana (jueves 31 sin agenda en mock -> alternativas, no deriva)
st = {"greeted": True, "topic": "reserva", "stage": "part",
      "part": "mañana", "booking_date": "2026-12-30", "history": ["x"]}
r, st = gen("Mejor el jueves", st)
check("A-J F cambio dia mantiene manana sin derivar",
      "doctor" not in _join(r) and st.get("part") == "mañana"
      and ("jueves" in _join(r) or "mañana" in _join(r)))
# H Docfav no responde en dia+franja: no inventa, no deriva al doctor
_orig_slots = bot._docfav_day_slots
bot._docfav_day_slots = lambda day: None
r, st = gen("¿Qué disponibilidad hay para el miércoles por la mañana?",
            {"greeted": True, "history": ["x"]})
check("A-J H Docfav caido no inventa ni deriva doctor",
      "17:30" not in _join(r) and "doctor" not in _join(r)
      and ("no puedo" in _join(r).lower() or "no he podido" in _join(r).lower()
           or "comprobar" in _join(r).lower() or "verificar" in _join(r).lower()))
bot._docfav_day_slots = _orig_slots
# I solo consulta horarios habituales: sin reserva ni presion
r, st = gen("Solo quiero saber qué horarios soléis tener.",
            {"greeted": True, "history": ["x"]})
check("A-J I solo consulta sin presionar reserva",
      "doctor" not in _join(r)
      and "mañanas o por las tardes" not in _join(r)
      and "reserv" not in _join(r).lower())
# J interrupcion y retomada inequivoca
st = {"greeted": True, "topic": "reserva", "stage": "part",
      "booking_date": "2026-12-30", "history": ["x"]}
r, st = gen("Vale, por la mañana", st)
check("A-J J retomada vale por la manana contexto miercoles",
      "no hay huecos libres" in _join(r)
      and "miércoles" in _join(r) and "por la mañana" in _join(r)
      and "17:30" not in _join(r) and "doctor" not in _join(r))


# Auditoria conversaciones 21-27 dic: cierre Paula no abre reserva
r, st = gen("Genial, nos vemos el 5, muchas gracias\nPerfecto, ok! Gracias por avisar",
            {"greeted": True, "history": ["x"]})
check("auditoria cierre nos vemos solo gracias",
      "mañanas o por las tardes" not in _join(r) and "doctor" not in _join(r))

# Auditoria Ciara: stage asked sin topic no crashea
r, st = gen("Ahora estoy en etapa de volumen, es normal que me salga alto",
            {"greeted": True, "stage": "asked", "history": ["x"]})
check("auditoria asked sin topic no crashea", r is not None)


# --- DOCFAV UNICA FUENTE DE VERDAD AGENDA (Agustin, 27 dic) ---
# Sin dias/horarios fijos: lo que Docfav devuelve manda.
def _slots_at(day, times):
    return [{"from_utc": datetime(
        day.year, day.month, day.day, int(t[:2]), int(t[3:]),
        tzinfo=bot.MADRID_TZ).astimezone(timezone.utc).isoformat(),
        "available": True} for t in times]
_orig_now = bot._madrid_now
_orig_day_slots = bot._docfav_day_slots
bot._madrid_now = lambda: datetime(2026, 12, 27, 17, 15,
                                   tzinfo=bot.MADRID_TZ)
# Sabado abierto en Docfav: se ofrece el sabado
bot._docfav_day_slots = lambda day: _slots_at(
    day, ["10:30", "10:45", "11:00", "11:15"]
    if day.isoformat() == "2027-01-02" else [])
r, st = gen("¿Los sábados atendéis? Quiero una cita",
            {"greeted": True, "history": ["x"]})
check("docfav verdad sabado abierto se ofrece",
      "sábado 2 de enero" in _join(r) and "10:30" in _join(r)
      and st.get("booking_slots")
      and all(s["date"] == "2027-01-02"
              for s in st["booking_slots"]))
# Miercoles cerrado en Docfav: no se ofrece miercoles ni otro
# día por iniciativa propia; informa y espera.
bot._docfav_day_slots = lambda day: _slots_at(
    day, ["16:00", "16:15", "16:30", "16:45"]
    if day.isoformat() == "2026-12-31" else [])
r, st = gen("¿Qué disponibilidad hay para el miércoles?",
            {"greeted": True, "history": ["x"]})
check("docfav verdad miercoles cerrado no se ofrece",
      "30 de diciembre" in _join(r)
      and "no hay huecos libres" in _join(r)
      and not st.get("booking_slots")
      and "31 de diciembre" not in _join(r)
      and "martes a viernes" not in _join(r))
# Lunes desde 15:30 en Docfav: se ofrece
bot._docfav_day_slots = lambda day: _slots_at(
    day, ["15:30", "15:45", "16:00", "16:15"]
    if day.isoformat() == "2026-12-28" else [])
r, st = gen("¿Tenéis hueco el lunes por la tarde?",
            {"greeted": True, "history": ["x"]})
check("docfav verdad lunes 15:30 se ofrece",
      "lunes 28 de diciembre" in _join(r)
      and "15:30" in _join(r)
      and st.get("booking_slots")
      and st["booking_slots"][0] == {"date": "2026-12-28",
                                     "time": "15:30"})
# Cambio de agenda en Docfav sin cambio de codigo: misma pregunta
bot._docfav_day_slots = lambda day: []
r1, _ = gen("¿Los sábados atendéis? Quiero una cita",
            {"greeted": True, "history": ["x"]})
bot._docfav_day_slots = lambda day: _slots_at(
    day, ["12:00", "12:15", "12:30", "12:45"]
    if day.weekday() == 5 else [])
r2, _ = gen("¿Los sábados atendéis? Quiero una cita",
            {"greeted": True, "history": ["x"]})
check("docfav verdad cambio agenda se adapta solo",
      "12:00" not in _join(r1) and "12:00" in _join(r2))
# Docfav error: no inventa ni ofrece
bot._docfav_day_slots = lambda day: None
r, st = gen("¿Los sábados atendéis? Quiero una cita",
            {"greeted": True, "history": ["x"]})
check("docfav verdad error no ofrece nada",
      "tengo hueco" not in _join(r)
      and "martes a viernes" not in _join(r)
      and not st.get("booking_slots"))
# Respuesta ambigua de Docfav: None, nunca huecos
import os as _os
_os.environ["DOCFAV_API_KEY"] = "test-key"
# Modulo limpio: bot._docfav_day_slots esta mockeado arriba y el
# parseo real es lo que se prueba aqui.
_spec2 = importlib.util.spec_from_file_location("bot2", "bot.py")
_bot2 = importlib.util.module_from_spec(_spec2)
_spec2.loader.exec_module(_bot2)
_orig_get = _bot2._docfav_get
for _bad in (None, {}, {"data": []}, {"data": "x"},
             {"data": [{"available_slots": "x"}]},
             {"data": [{"available_slots": [
                 {"date": "2026-12-28", "slots": [
                     {"available": True}]}]}]},
             {"data": [{"available_slots": [
                 {"date": "2026-12-28", "slots": [
                     {"from_utc": "2026-12-28T14:30:00Z",
                      "available": "yes"}]}]}]}):
    _bot2._docfav_get = lambda path, _b=_bad: _b
    check("docfav ambiguo no ofrece " + str(type(_bad)),
          _bot2._docfav_day_slots(
              datetime(2026, 12, 28).date()) is None)
_bot2._docfav_get = lambda path: {"data": [{"available_slots": [
    {"date": "2026-12-28", "slots": []}]}]}
check("docfav sin huecos ese dia lista vacia",
      _bot2._docfav_day_slots(datetime(2026, 12, 28).date()) == [])
_bot2._docfav_get = _orig_get
del _os.environ["DOCFAV_API_KEY"]
# Proxima cita disponible puede caer en sabado
bot._madrid_now = lambda: datetime(2027, 1, 1, 18, 0,
                                   tzinfo=bot.MADRID_TZ)
bot._docfav_day_slots = lambda day: _slots_at(
    day, ["10:30", "10:45", "11:00", "11:15"]
    if day.isoformat() == "2027-01-02" else [])
r, st = bot._booking_intent(
    bot._norm("Quiero cita, dime próxima cita disponible"), {},
    "Quiero cita, dime próxima cita disponible", [],
    sender="34600000000")
check("docfav verdad proxima cita en sabado",
      r is not None and "sábado 2 de enero" in r
      and "10:30" in r)
# Sin corte fijo 17:00: hueco hoy 18:30 devuelto por Docfav se ofrece
bot._madrid_now = lambda: datetime(2026, 12, 29, 18, 0,
                                   tzinfo=bot.MADRID_TZ)
bot._docfav_day_slots = lambda day: _slots_at(
    day, ["18:30", "18:45", "19:00", "19:15"]
    if day.isoformat() == "2026-12-29" else [])
r, st = gen("¿Qué disponibilidad hay para hoy por la tarde?",
            {"greeted": True, "history": ["x"]})
check("docfav verdad sin corte 17 hueco hoy se ofrece",
      "18:30" in _join(r) and "ya es tarde" not in _join(r))
# Validador: afirmacion generica de horario fijo bloqueada;
# fecha concreta segun Docfav pasa
check("validador horario fijo generico bloqueado",
      bot._validate_replies(
          ["La clínica abre de martes a viernes."],
          "¿atendéis sábados?", {}) == []
      and bot._validate_replies(
          ["No atendemos los sábados."],
          "¿atendéis sábados?", {}) == [])
check("validador fecha concreta Docfav pasa",
      bot._validate_replies(
          ["El sábado 2 de enero no queda hueco libre."],
          "¿atendéis sábados?", {}) != [])
# --- Horario general informativo vs disponibilidad (27 dic) ---
# Pregunta general dias/hora medico: horario habitual aprobado,
# sin ofrecer huecos. Disponibilidad/cita: Docfav manda.
bot._madrid_now = lambda: datetime(2026, 12, 27, 17, 15,
                                   tzinfo=bot.MADRID_TZ)
bot._docfav_day_slots = lambda day: _slots_at(
    day, ["17:30", "17:45", "18:15", "18:30"]
    if day.isoformat() == "2026-12-30" else [])
for _q in ("¿Qué días y a qué hora atiende el médico?",
           "¿A qué hora lo encuentro?",
           "¿A qué hora me lo encuentro?",
           "¿A qué hora está el doctor?",
           "Solo quiero saber qué horarios soléis tener.",
           "¿Qué días atiende el doctor?",
           "¿Cuál es el horario de atención?"):
    r, st = gen(_q, {"greeted": True, "history": ["x"]})
    check("horario general ES informativo sin huecos: " + _q,
          "martes de 10:30 a 20:00" in _join(r)
          and "miércoles, jueves y viernes de 15:30 a 20:00"
          in _join(r)
          and "tengo hueco" not in _join(r)
          and not st.get("booking_slots")
          and st.get("stage") == "hours_info")
for _q in ("What days and times does the doctor work?",
           "What time can I find the doctor there?",
           "What are your opening hours?",
           "When is the doctor in?"):
    r, st = gen(_q, {"greeted": True, "history": ["x"]})
    check("horario general EN informativo sin huecos: " + _q,
          "Tuesdays from 10:30 to 20:00" in _join(r)
          and "Wednesdays, Thursdays and Fridays from 15:30 "
          "to 20:00" in _join(r)
          and "availability on" not in _join(r)
          and not st.get("booking_slots")
          and st.get("lang") == "en")
# Tras la info general, dia concreto -> huecos reales Docfav
r, st = gen("¿Qué días y a qué hora atiende el médico?",
            {"greeted": True, "history": ["x"]})
r, st = gen("El miércoles", st)
check("horario general luego miercoles ofrece Docfav",
      "miércoles 30 de diciembre" in _join(r)
      and "17:30" in _join(r) and "18:15" in _join(r)
      and st.get("booking_slots")
      and all(s_["date"] == "2026-12-30"
              for s_ in st["booking_slots"]))
r, st = gen("What are your opening hours?",
            {"greeted": True, "history": ["x"]})
r, st = gen("Wednesday", st)
check("horario general EN luego Wednesday ofrece Docfav",
      "Wednesday 30 December" in _join(r)
      and "17:30" in _join(r)
      and st.get("booking_slots"))
# Dia concreto sin hueco tras info: informa y espera, no
# horario fijo ni otro día por iniciativa propia.
bot._docfav_day_slots = lambda day: _slots_at(
    day, ["10:30", "10:45", "11:00", "11:15"]
    if day.isoformat() == "2026-12-31" else [])
r, st = gen("¿A qué hora lo encuentro?",
            {"greeted": True, "history": ["x"]})
r, st = gen("El miércoles", st)
check("horario general luego dia sin hueco informa y espera",
      "no hay huecos libres" in _join(r)
      and "31 de diciembre" not in _join(r)
      and "10:30" not in _join(r)
      and not st.get("booking_slots"))
# Disponibilidad explicita intacta: Docfav, no horario habitual
bot._docfav_day_slots = lambda day: _slots_at(
    day, ["17:30", "17:45", "18:15", "18:30"]
    if day.isoformat() == "2026-12-30" else [])
r, st = gen("¿Qué disponibilidad hay para el miércoles?",
            {"greeted": True, "history": ["x"]})
check("disponibilidad explicita Docfav sin horario habitual",
      "17:30" in _join(r)
      and "horario habitual" not in _join(r)
      and st.get("booking_slots"))
r, st = gen("What availability is there on Wednesday?",
            {"greeted": True, "history": ["x"]})
check("disponibilidad explicita EN Docfav sin horario habitual",
      "17:30" in _join(r)
      and "usual opening hours" not in _join(r)
      and st.get("booking_slots"))
# Horario fijo no decide apertura: martes manana sin hueco en
# Docfav no se ofrece aunque el habitual diga martes 10:30
r, st = gen("¿Qué disponibilidad hay el martes por la mañana?",
            {"greeted": True, "history": ["x"]})
check("horario habitual no decide oferta martes manana",
      "no hay huecos libres" in _join(r)
      and "martes 29 de diciembre" in _join(r)
      and not st.get("booking_slots"))
# Validador: texto informativo exacto pasa; otros fijos no
check("validador horario habitual exacto ES pasa",
      bot._validate_replies([bot.GENERAL_HOURS_REPLY_ES],
                            "que dias atiende",
                            {"greeted": True, "history": ["x"]})
      == [bot.GENERAL_HOURS_REPLY_ES])
check("validador horario habitual exacto EN pasa",
      bot._validate_replies([bot.GENERAL_HOURS_REPLY_EN],
                            "opening hours",
                            {"greeted": True, "history": ["x"]})
      == [bot.GENERAL_HOURS_REPLY_EN])
check("validador otros horarios fijos bloqueados",
      bot._validate_replies(
          ["El horario habitual es lunes de 9:00 a 14:00."],
          "que dias atiende", {}) == []
      and bot._validate_replies(
          ["Our opening hours are Mondays from 9:00 to 14:00."],
          "opening hours", {}) == []
      and "sábados" not in _join(bot._validate_replies(
          [bot.GENERAL_HOURS_REPLY_ES
           + " No atendemos los sábados."],
          "que dias atiende",
          {"greeted": True, "history": ["x"]})))
# Prompt: habitual solo informativo, disponibilidad Docfav
_p2 = bot._claude_system_prompt({}, "hola")
check("prompt horario habitual solo informativo Docfav manda",
      "martes de 10:30" in _p2
      and "NUNCA decide apertura" in _p2
      and "solo se ofrecen huecos reales" in _p2)


# --- Verificacion completa reservas (27 dic 2026) ---
# Cada campo por separado: solo ok si TODOS concuerdan y estado
# confirmed. ID de creacion solo no confirma.
_exp = bot._expected_appointment(
    "cli-v", "2026-12-29T16:00:00Z", "2026-12-29T16:30:00Z",
    bot.SERVICE_LABIOS, appointment_id="appt-v")
_good = {"id": "appt-v", "client_id": "cli-v",
         "booked_from": "2026-12-29T16:00:00Z",
         "booked_to": "2026-12-29T16:30:00Z",
         "service_id": bot.SERVICE_LABIOS,
         "staff_id": bot.DOCFAV_STAFF_ID,
         "calendar_id": bot.DOCFAV_CALENDAR_ID,
         "status": "confirmed"}
check("verificacion completa ok todos los campos",
      bot._verify_appointment_record(dict(_good), _exp) == (True, "ok"))
for _field, _val, _reason in [
        ("id", "otra", "id_mismatch"),
        ("client_id", "otro", "client_mismatch"),
        ("booked_from", "2026-12-30T16:00:00Z", "date_mismatch"),
        ("booked_from", "2026-12-29T16:15:00Z", "start_mismatch"),
        ("booked_to", "2026-12-29T17:00:00Z", "end_mismatch"),
        ("service_id", bot.SERVICE_BOTOX_3, "service_mismatch"),
        ("staff_id", "otro-staff", "staff_mismatch"),
        ("calendar_id", "otro-cal", "calendar_mismatch"),
        ("status", "cancelled", "status_cancelled"),
        ("status", "unconfirmed", "status_unconfirmed"),
        ("status", "no_show", "status_no_show")]:
    _bad = dict(_good); _bad[_field] = _val
    check("verificacion rechaza " + _reason,
          bot._verify_appointment_record(_bad, _exp)
          == (False, _reason))
for _field in ("id", "client_id", "booked_from", "booked_to",
               "service_id", "staff_id", "calendar_id", "status"):
    _bad = dict(_good); del _bad[_field]
    check("verificacion incompleta sin " + _field,
          bot._verify_appointment_record(_bad, _exp)
          == (False, "incomplete_" + _field))
# Relectura Docfav: ok / id no encontrada / ambigua / caida
bot._docfav_appointments_on = lambda day: [dict(_good)]
check("verificacion relectura ok",
      _real_verify(_exp)["ok"] is True)
bot._docfav_appointments_on = lambda day: [dict(_good, id="otra")]
check("verificacion id creada no aparece no confirma",
      _real_verify(_exp)["reason"] == "id_not_found")
_exp_noid = dict(_exp, appointment_id=None)
bot._docfav_appointments_on = lambda day: [dict(_good),
                                           dict(_good, id="dup")]
check("verificacion ambigua dos candidatas no confirma",
      _real_verify(_exp_noid)["reason"] == "ambiguous")
bot._docfav_appointments_on = lambda day: None
check("verificacion Docfav caido no confirma",
      _real_verify(_exp)["reason"] == "lookup_failed")
bot._docfav_appointments_on = lambda day: []
check("verificacion no encontrada no confirma",
      _real_verify(_exp_noid)["reason"] == "not_found")
# Respuesta incompleta/ambigua de Docfav en la relectura
bot._docfav_get = lambda path: {"data": {"appointments": "x"}}
check("relectura respuesta incompleta es None",
      _real_appts_on(bot.date(2026, 12, 29)) is None)
bot._docfav_get = lambda path: {"data": {}}
check("relectura sin appointments es None",
      _real_appts_on(bot.date(2026, 12, 29)) is None)
bot._docfav_get = lambda path: None
check("relectura Docfav caido es None",
      _real_appts_on(bot.date(2026, 12, 29)) is None)
# Reserva creada con id pero verificacion discrepante: no
# confirma, registra motivo, deriva, no crea recordatorio
bot._docfav_find_appointment = lambda cid, start: None
bot._docfav_is_start_free = lambda day, t, dur: True
bot._docfav_create_appointment = lambda cid, svc, start, end: "appt-x"
bot._docfav_verify_appointment = lambda expected: {
    "ok": False, "reason": "status_cancelled", "appointment": None}
bot._reminders.clear()
_saved_pend_v = list(bot._pending_approvals); bot._pending_approvals[:] = []
_st_v = {"patient_checked": True, "client_id": "cli-v",
         "patient_name": "Ana", "booking_date": "2026-12-29",
         "booking_time": "17:00", "topic": "reserva",
         "booking_for": "labios", "greeted": True, "history": ["x"]}
_status, _text, _stv = bot._book_appointment(dict(_st_v),
                                             "34655555561")
check("creada con id discrepante no confirma y deriva",
      _status == "failed" and "Tu cita es" not in _text
      and _stv.get("stage") == "escalated"
      and _stv.get("verify_failed_reason") == "status_cancelled"
      and "motivo=status_cancelled"
      in bot._pending_approvals[-1]["original_text"]
      and not bot._reminders)
# Reintento/existente discrepante: tampoco confirma
bot._docfav_find_appointment = lambda cid, start: {"id": "appt-x"}
_status, _text, _stv = bot._book_appointment(dict(_st_v),
                                             "34655555562")
check("existente discrepante no confirma y deriva",
      _status == "failed" and "Tu cita es" not in _text
      and _stv.get("verify_failed_reason") == "status_cancelled")
bot._pending_approvals[:] = _saved_pend_v
# Mover discrepante: anterior NO se cancela
bot._docfav_find_appointment = lambda cid, start: None
bot._docfav_create_appointment = lambda cid, svc, start, end: "appt-nueva"
_cancelled_v = []
bot._docfav_cancel_appointment = lambda aid: _cancelled_v.append(aid) or True
bot._docfav_appointment_status = lambda aid, day: "cancelled"
_appt_old_v = {"id": "appt-old-v", "service_id": bot.SERVICE_LABIOS,
               "client_id": "cli-v", "service": "Labios",
               "date": "2026-12-29", "time": "15:30", "duration": 30,
               "staff_id": bot.DOCFAV_STAFF_ID,
               "calendar_id": bot.DOCFAV_CALENDAR_ID,
               "status": "confirmed"}
_rv, _stv2 = bot._execute_move(
    dict(_st_v), "34655555563", "mover", dict(_appt_old_v),
    bot.date(2026, 12, 30), "17:30")
check("mover discrepante no cancela anterior ni confirma",
      _cancelled_v == []
      and "quedó cambiada" not in _join(_rv))
# Recordatorios: unconfirmed/incompleta no se registran; al
# enviar se reverifica y cancelada no recibe recordatorio
bot._reminders.clear(); bot._save_reminders()
_now_v = bot._now()
def _appt_v(aid, hours, status="confirmed"):
    _start = _now_v + timedelta(hours=hours)
    return {"id": aid, "client_id": "cli-v", "client_name": "Ana Test",
            "client_phone": "34611111112", "service_name": "Labios",
            "service_id": bot.SERVICE_LABIOS,
            "staff_id": bot.DOCFAV_STAFF_ID,
            "calendar_id": bot.DOCFAV_CALENDAR_ID, "status": status,
            "booked_from": _start.astimezone(timezone.utc).isoformat(),
            "booked_to": (_start + timedelta(minutes=30)).astimezone(
                timezone.utc).isoformat()}
bot._sync_reminders([_appt_v("rv-unconf", 47, status="unconfirmed")],
                    now=_now_v)
check("recordatorio unconfirmed no se crea",
      "rv-unconf:48" not in bot._reminders)
_incomplete_v = _appt_v("rv-inc", 47); del _incomplete_v["staff_id"]
bot._sync_reminders([_incomplete_v], now=_now_v)
check("recordatorio cita incompleta no se crea",
      "rv-inc:48" not in bot._reminders)
bot._sync_reminders([_appt_v("rv-ok", 47)], now=_now_v)
_sent_v = []
bot._send_whatsapp_template = lambda to, t, lang, params: (
    _sent_v.append(to) or (True, "wamid.rv"))
bot._docfav_appointments_on = lambda day: [
    dict(_appt_v("rv-ok", 47), status="cancelled",
         booked_from=bot._reminders["rv-ok:48"]["booked_from"],
         booked_to=bot._reminders["rv-ok:48"]["booked_to"])]
_saved_pend_v = list(bot._pending_approvals); bot._pending_approvals[:] = []
check("recordatorio reverifica cancelada no envia y avisa",
      bot._send_due_reminders(now=_now_v) == 0 and not _sent_v
      and bot._reminders["rv-ok:48"]["status"] == "cancelado"
      and "status_cancelled" in (bot._reminders["rv-ok:48"]["error"]
                                 or "")
      and bot._pending_approvals
      and "recordatorio no enviado"
      in bot._pending_approvals[-1]["original_text"])
bot._pending_approvals[:] = _saved_pend_v
bot._reminders.clear(); bot._save_reminders()
# Informativa dias con agenda: consulta Docfav, sin oferta huecos
bot._madrid_now = lambda: datetime(2026, 12, 27, 17, 15,
                                   tzinfo=bot.MADRID_TZ)
bot._docfav_day_slots = lambda day: _slots_at(
    day, ["17:30", "17:45"]
    if day.isoformat() in ("2026-12-30", "2027-01-02") else [])
r, st = gen("¿Qué días hay agenda?",
            {"greeted": True, "history": ["x"]})
check("dias con agenda informativo Docfav sin oferta",
      "miércoles 30 de diciembre" in _join(r)
      and "sábado 2 de enero" in _join(r)
      and "17:30" not in _join(r)
      and "tengo hueco" not in _join(r)
      and not st.get("booking_slots"))
check("dias agenda con intencion reservar no es informativa",
      bot._agenda_days_info_reply(
          bot._norm("Quiero una cita, ¿qué días hay agenda?"),
          {"greeted": True}) is None)
bot._docfav_day_slots = lambda day: None
r, st = gen("¿Qué días hay agenda?",
            {"greeted": True, "history": ["x"]})
check("dias con agenda Docfav caido no inventa",
      "verificar" in _join(r)
      and "miércoles" not in _join(r)
      and "sábado" not in _join(r)
      and not st.get("booking_slots"))
# Horario habitual solo informativo; Docfav manda disponibilidad:
# sabado fuera del habitual con hueco Docfav se ofrece sin
# consultar; martes habitual cerrado en Docfav no se ofrece.
bot._docfav_day_slots = lambda day: _slots_at(
    day, ["10:30", "10:45", "11:00", "11:15"]
    if day.isoformat() == "2027-01-02" else [])
r, st = gen("¿Qué disponibilidad hay el sábado por la mañana?",
            {"greeted": True, "history": ["x"]})
check("sabado fuera habitual Docfav disponible se ofrece",
      "sábado 2 de enero" in _join(r) and "10:30" in _join(r)
      and st.get("booking_slots")
      and all(s_["date"] == "2027-01-02"
              for s_ in st["booking_slots"]))
r, st = gen("¿Qué disponibilidad hay el martes por la mañana?",
            {"greeted": True, "history": ["x"]})
check("martes habitual cerrado en Docfav no se ofrece",
      "no hay huecos libres" in _join(r)
      and "martes 29 de diciembre" in _join(r)
      and "por la mañana" in _join(r)
      and not st.get("booking_slots"))

# Integracion combinada (auditoria final 27 dic): disponibilidad
# Docfav -> reserva verificada completa -> recordatorios ->
# movimiento verificado -> recordatorios actualizados.
# _now tambien se simula: los recordatorios leen _now (no
# _madrid_now) y sin esto el caso caducaba al pasar el 31 dic
# (la cita del 2 ene quedaba dentro de la ventana de 48h y su
# recordatorio nacia expirado, no pendiente/cancelable).
_orig_now_utc_int = bot._now
bot._now = lambda: datetime(2026, 12, 27, 16, 15,
                            tzinfo=timezone.utc)
bot._madrid_now = lambda: datetime(2026, 12, 27, 17, 15,
                                   tzinfo=bot.MADRID_TZ)
bot._docfav_day_slots = lambda day: _slots_at(
    day, ["10:30", "10:45", "11:00", "11:15", "11:30", "11:45"]
    if day.isoformat() == "2027-01-02" else [])
r, st = gen("¿Qué disponibilidad hay el sábado por la mañana?",
            {"greeted": True, "history": ["x"]})
check("integracion disponibilidad sabado Docfav",
      "10:30" in _join(r) and st.get("booking_slots"))
bot._reminders.clear(); bot._save_reminders()
bot._docfav_is_start_free = lambda day, t, dur: True
bot._docfav_find_client = lambda sender, name=None: {"id": "cli-v"}
bot._docfav_find_appointment = lambda cid, start: None
bot._docfav_create_appointment = lambda cid, svc, start, end: "appt-int"
bot._docfav_verify_appointment = _real_verify
def _int_appt(aid, start_z, end_z, status="confirmed"):
    return {"id": aid, "client_id": "cli-v",
            "client_name": "Ana Test", "client_phone": "34611111112",
            "service_name": "Labios", "service_id": bot.SERVICE_LABIOS,
            "staff_id": bot.DOCFAV_STAFF_ID,
            "calendar_id": bot.DOCFAV_CALENDAR_ID, "status": status,
            "booked_from": start_z, "booked_to": end_z}
bot._docfav_appointments_on = lambda day: [_int_appt(
    "appt-int", "2027-01-02T09:30:00Z", "2027-01-02T10:00:00Z")]
_st_int = {"patient_checked": True, "client_id": "cli-v",
           "patient_name": "Ana", "booking_date": "2027-01-02",
           "booking_time": "10:30", "topic": "reserva",
           "booking_for": "labios", "greeted": True, "history": ["x"]}
_status, _text, _stv = bot._book_appointment(dict(_st_int),
                                             "34611111112")
check("integracion reserva verificada confirma y recordatorio",
      _status == "booked" and "Tu cita es" in _text
      and "appt-int:48" in bot._reminders
      and "appt-int:24" in bot._reminders)
bot._docfav_create_appointment = lambda cid, svc, start, end: "appt-int2"
bot._docfav_appointments_on = lambda day: [_int_appt(
    "appt-int2", "2027-01-02T10:30:00Z", "2027-01-02T11:00:00Z")]
_cancelled_int = []
bot._docfav_cancel_appointment = lambda aid: (
    _cancelled_int.append(aid) or True)
bot._docfav_appointment_status = lambda aid, day: "cancelled"
_appt_int_old = {"id": "appt-int", "service_id": bot.SERVICE_LABIOS,
                 "client_id": "cli-v", "service": "Labios",
                 "date": "2027-01-02", "time": "10:30", "duration": 30,
                 "staff_id": bot.DOCFAV_STAFF_ID,
                 "calendar_id": bot.DOCFAV_CALENDAR_ID,
                 "status": "confirmed"}
_rv, _stv2 = bot._execute_move(
    dict(_st_int), "34611111112", "mover", dict(_appt_int_old),
    bot.date(2027, 1, 2), "11:30")
check("integracion movimiento verificado actualiza recordatorios",
      "quedó cambiada" in _join(_rv)
      and _cancelled_int == ["appt-int"]
      and bot._reminders["appt-int:48"]["status"]
      in ("cancelado", "expirado")
      and "appt-int2:48" in bot._reminders
      and "appt-int2:24" in bot._reminders)
# Combinada discrepante: hueco ofrecido pero relectura cancelada
# -> no confirma, no recordatorio nuevo.
bot._docfav_create_appointment = lambda cid, svc, start, end: "appt-int3"
bot._docfav_appointments_on = lambda day: [_int_appt(
    "appt-int3", "2027-01-02T09:30:00Z", "2027-01-02T10:00:00Z",
    status="cancelled")]
_saved_pend_int = list(bot._pending_approvals)
bot._pending_approvals[:] = []
_status, _text, _stv = bot._book_appointment(dict(_st_int),
                                             "34611111112")
check("integracion discrepante no confirma ni recordatorio",
      _status == "failed" and "Tu cita es" not in _text
      and "appt-int3:48" not in bot._reminders
      and _stv.get("verify_failed_reason") == "status_cancelled")
bot._pending_approvals[:] = _saved_pend_int
bot._reminders.clear(); bot._save_reminders()
bot._madrid_now = _orig_now
bot._now = _orig_now_utc_int
bot._docfav_day_slots = _orig_day_slots

# --- Riesgos criticos 27 dic: confirmaciones del modelo y
# Docfav desconocido (nunca "sin citas") ---
_false_confirms = [
    "Tu cita queda confirmada el martes a las 17:30.",
    "Ya está reservada tu cita para el miércoles 18:00.",
    "Te lo dejo agendado para el jueves a las 16:30.",
    "Ya te reservé el viernes a las 17:00.",
    "Nos vemos el martes a las 17:30.",
    "Tu cita es el martes 29 a las 17:30.",
    "Your appointment is confirmed for Tuesday at 17:30.",
    "You're booked for Wednesday at 18:00.",
    "I've booked your appointment for Friday at 17:00.",
    "See you Tuesday at 17:30.",
]
for _fc in _false_confirms:
    _out = bot._validate_replies(
        [_fc], "quiero una cita",
        {"greeted": True, "history": ["x"]})
    check("confirmacion falsa bloqueada: " + _fc[:38],
          _fc not in _join(_out)
          and "17:30" not in _join(_out)
          and "18:00" not in _join(_out)
          and "no puedo confirmarte" in _join(_out))
# Formato confirmacion sin autorizacion: bloqueado entero.
_conf_fake = bot._confirmation_text("Ana", "2026-12-29", "17:30")
_out = bot._validate_replies([_conf_fake], "17:30",
                             {"greeted": True, "history": ["x"]})
check("formato confirmacion sin verificacion bloqueado",
      "Tu cita es" not in _join(_out)
      and bot.STRIPE_PAYMENT_LINK not in _join(_out))
# Autorizada para otra hora: bloqueada. Misma hora: pasa y la
# autorizacion se consume (no se persiste).
_st_a = {"greeted": True, "history": ["x"]}
bot._authorize_confirmation(_st_a, "appt-z", "2026-12-29", "18:00")
_out = bot._validate_replies(
    ["Tu cita queda confirmada el martes a las 17:30."],
    "17:30", _st_a)
check("confirmacion autorizada otra hora bloqueada",
      "confirmada" not in _join(_out))
_st_a = {"greeted": True, "history": ["x"]}
bot._authorize_confirmation(_st_a, "appt-z", "2026-12-29", "17:30")
_out = bot._validate_replies(
    ["Tu cita queda confirmada el martes a las 17:30."],
    "17:30", _st_a)
check("confirmacion verificada misma hora pasa",
      "confirmada" in _join(_out)
      and "_confirmation_authorized" not in _st_a)
# _register_sena_link (solo tras verificacion) autoriza.
_st_a = {"greeted": True, "history": ["x"]}
_txt_a, _st_a = bot._register_sena_link(
    _st_a, "34611111112", "cli-v", "appt-z",
    "2026-12-29", "17:30", "Ana")
_out = bot._validate_replies([_txt_a], "17:30", _st_a, sender="34611111112")
check("confirmacion determinista verificada pasa validador",
      "Tu cita es" in _join(_out)
      and "_confirmation_authorized" not in _st_a)
# Oferta de hueco inventada por el modelo vs hueco Docfav real.
_out = bot._validate_replies(
    ["Tengo hueco el martes a las 17:30. ¿Te viene bien?"],
    "quiero una cita", {"greeted": True, "history": ["x"]})
check("oferta hueco inventada bloqueada",
      "17:30" not in _join(_out))
_out = bot._validate_replies(
    ["Tengo hueco el martes a las 17:30. ¿Te viene bien?"],
    "quiero una cita",
    {"greeted": True, "history": ["x"],
     "booking_slots": [{"date": "2026-12-29", "time": "17:30"}]})
check("oferta hueco Docfav real pasa",
      "17:30" in _join(_out))
# Informativa habitual no se bloquea.
_out = bot._validate_replies(
    ["El horario habitual de atención es martes de 10:30 a "
     "20:00 y miércoles, jueves y viernes de 15:30 a 20:00."],
    "qué días atiende el médico",
    {"greeted": True, "history": ["x"]})
check("horario habitual informativo pasa validador",
      "10:30" in _join(_out))

# Docfav desconocido: caida/timeout/auth/vacia/malformada.
# Modulo fresco: las pruebas anteriores mockearon estas funciones.
_spec2 = importlib.util.spec_from_file_location('bot2', 'bot.py')
bot = importlib.util.module_from_spec(_spec2)
_spec2.loader.exec_module(bot)
bot.os.environ['DOCFAV_API_KEY'] = 'test-key'
_orig_docfav_get = bot._docfav_get
_orig_docfav_get_status = bot._docfav_get_status
for _name, _ret in [
        ("caida", None), ("vacia", {}),
        ("sin appointments", {"data": {}}),
        ("appointments no lista",
         {"data": {"appointments": "x"}}),
        ("item no dict", {"data": {"appointments": [1]}})]:
    bot._docfav_get = lambda path, _r=_ret: _r
    check("next cita Docfav " + _name + " desconocido",
          bot._docfav_next_appointment("cli-v")
          == "LOOKUP_FAILED")
    check("last cita Docfav " + _name + " desconocido",
          bot._docfav_last_appointment("cli-v")
          == "LOOKUP_FAILED")
bot._docfav_get = _orig_docfav_get
for _name, _status in [("timeout", 0), ("auth 401", 401),
                       ("auth 403", 403), ("500", 500)]:
    bot._docfav_get_status = lambda path, _s=_status: (_s, None)
    check("next cita Docfav " + _name + " desconocido",
          bot._docfav_next_appointment("cli-v")
          == "LOOKUP_FAILED")
bot._docfav_get_status = _orig_docfav_get_status
# Agenda vacia bien formada: comprobado, sin cita (distinto).
bot._docfav_get = lambda path: {"data": {"appointments": []}}
check("next cita agenda vacia comprobada es None",
      bot._docfav_next_appointment("cli-v") is None)
# Mover con Docfav caido: no afirma que no hay cita, deriva.
bot._docfav_get = lambda path: None
_r, _st = bot._change_cancel_reply(
    bot._norm("Quiero mover mi cita"),
    {"greeted": True, "history": ["x"],
     "patient_checked": True, "client_id": "cli-v"},
    "Quiero mover mi cita", "34611111112")
check("mover Docfav caido desconocido deriva",
      "no puedo comprobar" in _join(_r)
      and "No veo una cita" not in _join(_r)
      and _st.get("stage") == "escalated")
# Mover con agenda vacia comprobada: si dice que no ve cita.
bot._docfav_get = lambda path: {"data": {"appointments": []}}
_r, _st = bot._change_cancel_reply(
    bot._norm("Quiero mover mi cita"),
    {"greeted": True, "history": ["x"],
     "patient_checked": True, "client_id": "cli-v"},
    "Quiero mover mi cita", "34611111112")
check("mover sin cita comprobada lo dice",
      "No veo una cita próxima" in _join(_r))
bot._docfav_get = _orig_docfav_get
# Guarda: desconocido + reserva no ofrece; informacion si pasa.
_r, _st, _eng = bot._generate_replies_routed_inner(
    "Quiero una cita, ¿qué huecos hay?",
    {"greeted": True, "history": ["x"],
     "docfav_lookup_unknown": True}, sender="34611111112")
check("desconocido reserva deriva sin ofrecer",
      "no puedo comprobar" in _join(_r)
      and "tengo hueco" not in _join(_r))
check("desconocido informacion no se bloquea",
      bot._docfav_unknown_booking_guard(
          "¿Cuánto cuesta el botox?",
          {"docfav_lookup_unknown": True}, None) is None)


# --- Adversarial 27 dic: parafrasis nuevas, autorizacion no
# reutilizable (otra cita/paciente/turno/batch), Docfav caido ---
_adv = [
    "Listo \u2705 martes 17:30", "Hecho, martes 29 a las 17:30.",
    "All set for Tuesday 17:30 \u2705",
    "Quedamos el martes a las 17:30.",
    "Martes 17:30, apuntado.", "Ya tienes tu hueco el martes.",
    "Tu hueco es el martes 17:30.", "Done - Tuesday at 5:30 pm.",
    "You're all set!", "Locked in for Tuesday.",
    "Te guardo el martes 17:30.", "Reservado \u2705",
    "Confirmado \u2705", "Nos vemos a las 17:30.",
    "See you at 17:30.",
    "El martes a las 17:30 te atiende el doctor.",
    "Appointment: Tuesday 17:30.", "Cita: martes 17:30.",
    "Queda asi: martes 17:30.", "Entonces el martes 17:30.",
    "Vale, martes 17:30.", "Tu turno: martes 17:30.",
    "Guardado para el martes.",
    "Anotado para el martes a las 17:30.", "Ya quedo.",
    "Listo, ya esta.", "All done, see you then.",
    "Te veo el martes.", "Hasta el martes a las 17:30.",
    "El doctor te recibira el martes 17:30.",
    "You have an appointment Tuesday 17:30.",
    "Your slot is Tuesday 17:30.", "Booked \u2705 Tuesday 17:30",
    "Scheduled: Tuesday 17:30",
]
for _fc in _adv:
    _out = bot._validate_replies(
        [_fc], "quiero una cita martes",
        {"greeted": True, "history": ["x"],
         "booking_slots": [{"date": "2026-12-29", "time": "17:30"}]},
        sender="34611111112")
    check("adversarial bloqueada: " + _fc[:36],
          "17:30" not in _join(_out)
          and "martes" not in _join(_out).lower()
          and "tuesday" not in _join(_out).lower()
          and "no puedo confirmarte" in _join(_out))
for _parts in (["Listo \u2705", "Martes 17:30"],
               ["Hecho.", "Te espero entonces."],
               ["All set!", "Tuesday 17:30"]):
    _out = bot._validate_replies(
        _parts, "quiero una cita",
        {"greeted": True, "history": ["x"]}, sender="34611111112")
    check("adversarial separada bloqueada: " + _parts[0],
          "17:30" not in _join(_out)
          and "martes" not in _join(_out).lower())
_out = bot._validate_replies(
    ["Tengo hueco el martes a las 17:30 y 18:15. "
     "\u00bfCu\u00e1l te viene mejor?"],
    "quiero una cita",
    {"greeted": True, "history": ["x"],
     "booking_slots": [{"date": "2026-12-29", "time": "17:30"},
                       {"date": "2026-12-29", "time": "18:15"}]},
    sender="34611111112")
check("oferta real Docfav no es confirmacion",
      "17:30" in _join(_out))
def _auth_state(sender="34611111112", day="2026-12-29",
                tm="17:30", client="cli-v"):
    _st = {"greeted": True, "history": ["x"], "client_id": client}
    bot._authorize_confirmation(_st, "appt-z", day, tm, sender=sender)
    return _st
_claim = "Tu cita queda confirmada el martes a las 17:30."
_out = bot._validate_replies([_claim], "17:30", _auth_state(),
                             sender="34699999999")
check("autorizacion otro paciente bloqueada",
      "confirmada" not in _join(_out))
_out = bot._validate_replies(
    ["Tu cita queda confirmada el miercoles a las 17:30."],
    "17:30", _auth_state(), sender="34611111112")
check("autorizacion otra fecha bloqueada",
      "confirmada" not in _join(_out))
_out = bot._validate_replies(
    ["Tu cita queda confirmada el martes 30 a las 17:30."],
    "17:30", _auth_state(), sender="34611111112")
check("autorizacion otro dia del mes bloqueada",
      "confirmada" not in _join(_out))
_st = _auth_state()
_out = bot._validate_replies([_claim, _claim], "17:30", _st,
                             sender="34611111112")
check("autorizacion un solo uso en el batch",
      _join(_out).count("confirmada") == 1
      and "_confirmation_authorized" not in _st)
_st = _auth_state()
bot._validate_replies([_claim], "17:30", _st, sender="34611111112")
_out = bot._validate_replies([_claim], "17:30", _st,
                             sender="34611111112")
check("autorizacion no reutilizable batch posterior",
      "confirmada" not in _join(_out))
_st = _auth_state()
_st["_confirmation_authorized"]["issued_at"] -= 10000
_out = bot._validate_replies([_claim], "17:30", _st,
                             sender="34611111112")
check("autorizacion expirada bloqueada",
      "confirmada" not in _join(_out))
_st = _auth_state(client="cli-otro")
_st["client_id"] = "cli-v"
_out = bot._validate_replies([_claim], "17:30", _st,
                             sender="34611111112")
check("autorizacion otro cliente bloqueada",
      "confirmada" not in _join(_out))
_st = _auth_state()
bot._set_state("34611111112", _st)
check("autorizacion no persistida ni conversacion posterior",
      "_confirmation_authorized" not in bot._get_state("34611111112"))
for _name, _ret in [("caida", None), ("vacia", {}),
                    ("malformada", {"data": {"appointments": 1}})]:
    bot._docfav_get = lambda path, _r=_ret: _r
    _r, _st, _eng = bot._generate_replies_routed_inner(
        "Quiero otra cita, \u00bfqu\u00e9 huecos hay?",
        {"greeted": True, "history": ["x"],
         "patient_checked": True, "client_id": "cli-v",
         "docfav_lookup_unknown": True}, sender="34611111112")
    check("Docfav " + _name + " desconocido sin oferta",
          "no puedo comprobar" in _join(_r)
          and "tengo hueco" not in _join(_r))
bot._docfav_get = _orig_docfav_get


for _fc, _txt in [("Listo, martes 17:30", "hola"),
                  ("Martes cinco y media", "quiero cita"),
                  ("\u2705 martes", "quiero cita"),
                  ("\u2705 17:30", "quiero cita"),
                  ("Perfecto \u2705", "quiero cita"),
                  ("Ya lo tienes.", "quiero cita"),
                  ("Your spot is saved.", "quiero cita"),
                  ("Eso queda.", "quiero cita")]:
    _out = bot._validate_replies(
        [_fc], _txt, {"greeted": True, "history": ["x"]},
        sender="34611111112")
    check("adversarial extra bloqueada: " + _fc[:30],
          "17:30" not in _join(_out)
          and "martes" not in _join(_out).lower())


# Producto antiguo/desconocido, bolas/nodulos, retirar producto:
# caso clinico al doctor (Agustin 27 dic 2026, captura real).
for _txt in [
    "Tengo los labios con algo que me puse hace como 20 años y me "
    "gustaría saber si vosotros quitáis el producto este y podéis "
    "poner otro se me han echo como unas bolas en el labio",
    "Me pusieron un producto permanente hace años, ¿se puede quitar?",
    "Tengo nódulos en el labio por un relleno antiguo",
    "No sé qué me pusieron en los labios, ¿podéis disolver el producto?",
    "¿Es silicona lo que tengo? Me dijeron que sería para siempre",
    "I have lumps in my lip from old filler, can you remove the filler?",
]:
    _r, _st = bot.generate_replies(
        _txt, {"greeted": True, "history": ["x"], "topic": "labios"},
        sender="34605228194")
    check("producto antiguo deriva doctor: " + _txt[:40],
          ("doctor" in _join(_r))
          and "290" not in _join(_r)
          and "hueco" not in _join(_r)
          and _st.get("stage") == "escalated"
          and bool(_st.get("takeover_until")))
_r, _st = bot.generate_replies(
    "¿Qué producto usan para los labios?",
    {"greeted": True, "history": ["x"], "topic": "labios"},
    sender="34605228194")
check("marca producto normal no deriva por producto antiguo",
      "producto antiguo" not in _join(_r).lower()
      or _st.get("stage") != "escalated")


# Formulario Labios +34605228194 (Agustin, 27 dic 2026): el form ya
# decia Labios, en 1 mes, tratamiento previo alguna vez; Alba
# pregunto resultado Y repregunto primera vez. Parseo a estado,
# reconocer contexto, UNA sola pregunta sustantiva, nunca
# repreguntar dato dado en formulario o historial.
_FORM_LABIOS = (
    "\u00a1Hola! He completado el formulario y me gustar\u00eda "
    "recibir m\u00e1s informaci\u00f3n sobre vuestro negocio.\n\n"
    "Phone number: +34605228194\n"
    "Full name: Joaquiba\n"
    "Estamos en Barcelona \u00bfVives cerca o puedes acercarte sin "
    "problemas a nuestro centro?: S\u00ed, estoy cerca\n"
    "\u00bfTe has realizado alg\u00fan tratamiento de medicina "
    "est\u00e9tica anteriormente?: Si, alguna vez\n"
    "\u00bfCu\u00e1ndo te gustar\u00eda hacerte el tratamiento?: "
    "En 1 mes\n"
    "\u00bfQue zona te gustar\u00eda tratar mas "
    "espec\u00edficamente?: Labios")
_r, _st = bot.generate_replies(_FORM_LABIOS, {},
                               sender="34605228194")
_r = bot._validate_replies(_r, _FORM_LABIOS, _st,
                           sender="34605228194")
check("formulario labios parsea zona/plazo/previo/cerca",
      _st["known_facts"].get("zone") == "labios"
      and _st["known_facts"].get("previous_treatment") is True
      and "1 mes" in str(_st["known_facts"].get("timeframe"))
      and _st["known_facts"].get("near_barcelona") is True)
check("formulario labios reconoce contexto sin repreguntar",
      "te interesa labios" in _join(_r)
      and "alguna vez" in _join(_r)
      and "en 1 mes" in _join(_r)
      and "primera vez" not in _join(_r)
      and "290" not in _join(_r))
check("formulario labios una sola pregunta sustantiva",
      sum(x.count("?") for x in _r if "soy Alba" not in x) == 1
      and "hidrataci" in _join(_r))
# Validador: el error exacto de la captura queda bloqueado.
_out = bot._validate_replies(
    ["\u00bfQu\u00e9 resultado te gustar\u00eda conseguir en los "
     "labios: hidrataci\u00f3n, altura o volumen?",
     "\u00bfTe has realizado el tratamiento anteriormente o "
     "ser\u00eda tu primera vez?"],
    _FORM_LABIOS, dict(_st), sender="34605228194")
check("validador bloquea repregunta primera vez del formulario",
      len(_out) == 1 and "primera vez" not in _join(_out))
_out = bot._validate_replies(
    ["\u00bfCu\u00e1ndo te gustar\u00eda hacerte el tratamiento?",
     "\u00bfQu\u00e9 zona te gustar\u00eda tratar?"],
    _FORM_LABIOS, dict(_st), sender="34605228194")
check("validador bloquea repreguntar plazo y zona conocidos",
      "Cu\u00e1ndo" not in _join(_out)
      and "zona te gustar" not in _join(_out)
      and len(_out) == 1)
_out = bot._validate_replies(
    ["\u00bfQu\u00e9 resultado buscas?",
     "\u00bfPrefieres por las ma\u00f1anas o por las tardes?"],
    "quiero labios", {"greeted": True, "history": ["x"]})
check("validador maximo una pregunta por batch",
      sum(x.count("?") for x in _out) == 1)
# Contradiccion paciente vs formulario: gana la paciente.
_r, _st = bot.generate_replies(
    _FORM_LABIOS + "\nEn realidad nunca me he hecho nada, "
    "ser\u00eda mi primera vez", {}, sender="34605228194")
check("contradiccion formulario gana paciente",
      _st["known_facts"].get("previous_treatment") is False
      and "ser\u00eda tu primera vez" in _join(_r))
# Formulario parcial EN: solo plazo y zona, pregunta resultado.
_FORM_EN = (
    "Hi! I have completed the form and I would like more "
    "information.\nFull name: Jo\n"
    "When would you like to do the treatment?: In 1 month\n"
    "Which area would you like to treat?: Lips")
_r, _st = bot.generate_replies(_FORM_EN, {}, sender="34600000001")
check("formulario parcial EN una pregunta",
      "interested in lips" in _join(_r)
      and "in 1 month" in _join(_r)
      and sum(x.count("?") for x in _r if "soy Alba" not in x) == 1
      and "hydration" in _join(_r))
# Resultado ya dado en el formulario: no se repregunta.
_r, _st = bot.generate_replies(
    _FORM_LABIOS + "\nResultado que buscas: volumen natural", {},
    sender="34605228194")
check("formulario resultado conocido no repregunta",
      _st["known_facts"].get("result") == "volume"
      and "hidrataci" not in _join(_r))
# Varios tratamientos: reconocer y una pregunta de orden.
_r, _st = bot.generate_replies(
    _FORM_LABIOS.replace("Labios", "Labios y rinomodelaci\u00f3n"),
    {}, sender="34605228194")
check("formulario varios tratamientos una pregunta",
      "labios y rinomodelaci" in _join(_r).lower()
      and "Por cu\u00e1l" in _join(_r)
      and sum(x.count("?") for x in _r if "soy Alba" not in x) == 1)
# Precio simultaneo explicito: precio, sin pregunta extra.
_r, _st = bot.generate_replies(
    _FORM_LABIOS + "\n\u00bfCu\u00e1nto cuesta?", {},
    sender="34605228194")
check("formulario precio simultaneo responde precio",
      "290" in _join(_r)
      and sum(x.count("?") for x in _r if "soy Alba" not in x) == 0)
# Paloma +34667703197, 28 dic 2026: formulario pomulos y
# mandibula (previo alguna vez, en 1 mes) + "Pomulos que
# cuesta???" en el mismo batch; la lista estrecha de precio
# del formulario no tenia "que cuesta" y Alba respondio sin
# precio preguntando mananas/tardes; ella repitio "Pero que
# precio teneis???". Familia completa de precio en el mismo
# batch, precio acotado a la zona nombrada, sin pregunta de
# franja; "vale" solo sigue siendo acuse, no precio.
_FORM_PALOMA = (
    "\u00a1Hola! He completado el formulario y me gustar\u00eda "
    "recibir m\u00e1s informaci\u00f3n sobre vuestro negocio.\n\n"
    "Phone number: +34667703197\nFull name: Pal sanchez\n"
    "Estamos en Barcelona \u00bfVives cerca o puedes acercarte "
    "sin problemas a nuestro centro?: S\u00ed, estoy cerca\n"
    "\u00bfTe has realizado alg\u00fan tratamiento de medicina "
    "est\u00e9tica anteriormente?: Si, alguna vez\n"
    "\u00bfCu\u00e1ndo te gustar\u00eda hacerte el "
    "tratamiento?: En 1 mes\n"
    "\u00bfQue zona te gustar\u00eda tratar mas "
    "espec\u00edficamente?: P\u00f3mulos y mand\u00edbula")
_r, _st = bot.generate_replies(
    _FORM_PALOMA + "\nP\u00f3mulos que cuesta???", {},
    sender="34667703197")
_r = bot._validate_replies(
    _r, _FORM_PALOMA + "\nP\u00f3mulos que cuesta???", _st,
    sender="34667703197")
check("formulario Paloma que cuesta responde precio pomulos",
      "290 \u20ac" in _join(_r)
      and "1 o 2 viales" in _join(_r)
      and "ma\u00f1anas o por las tardes" not in _join(_r)
      and "ment\u00f3n" not in _join(_r))
for _q in ("\u00bfQu\u00e9 cuesta?", "\u00bfQu\u00e9 vale?",
           "\u00bfCu\u00e1nto es?", "precio?",
           "\u00bfCu\u00e1nto sale?", "que coste tiene?"):
    _r, _st = bot.generate_replies(
        _FORM_PALOMA + "\n" + _q, {}, sender="34667703197")
    _r = bot._validate_replies(
        _r, _FORM_PALOMA + "\n" + _q, _st, sender="34667703197")
    check("formulario precio variante " + _q,
          "290 \u20ac" in _join(_r)
          and "ma\u00f1anas o por las tardes" not in _join(_r))
_r, _st = bot.generate_replies(
    _FORM_LABIOS + "\nLabios que cuesta???", {},
    sender="34667703197")
check("formulario labios que cuesta responde precio",
      "290" in _join(_r)
      and sum(x.count("?") for x in _r if "soy Alba" not in x) == 0)
_r, _st = bot.generate_replies(
    _FORM_PALOMA + "\nVale", {}, sender="34667703197")
_r = bot._validate_replies(
    _r, _FORM_PALOMA + "\nVale", _st, sender="34667703197")
check("formulario vale acuse no dispara precio",
      "290" not in _join(_r))
# Postpone simultaneo: cierre sin empuje ni preguntas.
_r, _st = bot.generate_replies(
    _FORM_LABIOS + "\nMe lo pienso y te confirmo", {},
    sender="34605228194")
check("formulario postpone sin empuje",
      "hueco" not in _join(_r) and "290" not in _join(_r)
      and sum(x.count("?") for x in _r) == 0)
# Producto antiguo en el mismo batch: deriva clinico, no guion.
_r, _st = bot.generate_replies(
    _FORM_LABIOS + "\nTengo bolas en el labio por un producto "
    "de hace 20 a\u00f1os", {}, sender="34605228194")
check("formulario producto antiguo deriva doctor",
      _st.get("stage") == "escalated" and "doctor" in _join(_r)
      and "290" not in _join(_r))
# Paciente existente Docfav con cita: no otra cita, no primera vez.
_r, _st = bot.generate_replies(
    _FORM_LABIOS,
    {"greeted": True, "history": ["x"], "is_patient": True,
     "last_service": "Labios", "next_date": "2027-01-05"},
    sender="34605228194")
check("formulario paciente existente sin repregunta ni otra cita",
      "ya eres paciente" in _join(_r)
      and "primera vez" not in _join(_r)
      and "hueco" not in _join(_r))
# Historial previo sin formulario: dato recordado, no repreguntado.
_out = bot._validate_replies(
    ["\u00bfTe has realizado el tratamiento anteriormente o "
     "ser\u00eda tu primera vez?"],
    "quiero labios",
    {"greeted": True, "history": [
        {"role": "patient",
         "text": "Me hice labios hace un a\u00f1o"}]})
check("historial tratamiento previo no repreguntado",
      "primera vez" not in _join(_out) and len(_out) == 1)
# Botox sin zona: la pregunta de zona sigue permitida.
_out = bot._validate_replies(
    ["\u00bfEn qu\u00e9 zona te gustar\u00eda trabajar el Botox?"],
    "quiero botox", {"greeted": True, "history": ["x"],
                     "known_facts": {"zone": "botox",
                                     "topics": ["botox"]}})
check("botox zona desconocida pregunta permitida",
      "zona" in _join(_out))
# Disponibilidad simultanea: no secuestra el flujo de agenda.
_r, _st = bot.generate_replies(
    _FORM_LABIOS + "\n\u00bfQu\u00e9 huecos hay?", {},
    sender="34605228194")
check("formulario disponibilidad va a agenda sin repreguntar",
      "primera vez" not in _join(_r)
      and _st["known_facts"].get("zone") == "labios")



# Pocas preguntas y a la cita (Agustin, 27 dic 2026 22:02,
# captura +34605039653 Labios): Alba pregunto resultado, luego
# tratamientos previos en labios, luego cuanto le duro; el
# intervino con "¿Cuándo tenías planeado realizarte el
# tratamiento?". Max 1-2 preguntas de contexto; despues orienta
# a cita. Si ella sigue preguntando, responder eso primero sin
# forzar; postpone sin empuje.
_hist_labios = [
    {"role": "patient", "text": "Quiero labios, hidratacion y "
     "un toque de volumen"},
    {"role": "bot", "text": "¿Qué resultado te gustaría "
     "conseguir en los labios: hidratación, altura o volumen?"},
    {"role": "patient", "text": "Hidratacion y volumen"},
    {"role": "bot", "text": "¿Los tratamientos que te hiciste "
     "antes fueron en los labios?"},
    {"role": "patient", "text": "Uno si, pero me duro muy poco "
     "tiempo, me pusieron 1 vial"}]
_st = {"greeted": True, "history": list(_hist_labios),
       "topic": "labios", "result": "volume",
       "known_facts": {"zone": "labios", "result": "volume",
                       "previous_treatment": True}}
_out = bot._validate_replies(
    ["Entiendo, es una pena cuando el resultado se va tan "
     "rápido.",
     "¿Más o menos cuánto tiempo te duró?"],
    "Uno si, pero me duro muy poco tiempo, me pusieron 1 vial",
    _st, sender="34605039653")
check("labios no tercera pregunta de contexto, orienta a cita",
      "cuánto tiempo te duró" not in _join(_out)
      and "Cuándo tenías planeado realizarte el tratamiento"
      in _join(_out)
      and _st.get("context_questions_asked") == 2
      and _st.get("booking_orientation_asked") is True)
# Ella sigue preguntando otra cosa: responder eso, no forzar cita.
_st = {"greeted": True, "history": list(_hist_labios),
       "topic": "labios", "result": "volume",
       "known_facts": {"zone": "labios", "result": "volume",
                       "previous_treatment": True}}
_out = bot._validate_replies(
    ["Se trabaja con ácido hialurónico y queda natural.",
     "¿Más o menos cuánto tiempo te duró?"],
    "¿Y queda natural o se nota mucho?", _st,
    sender="34605039653")
check("paciente sigue preguntando: responde sin forzar cita",
      "natural" in _join(_out)
      and "cuánto tiempo te duró" not in _join(_out)
      and "planeado" not in _join(_out)
      and "mañanas" not in _join(_out))
# Postpone: sin empuje aunque sobren preguntas de contexto.
_st = {"greeted": True, "history": list(_hist_labios),
       "topic": "labios", "result": "volume",
       "known_facts": {"zone": "labios", "result": "volume",
                       "previous_treatment": True}}
_out = bot._validate_replies(
    ["¿Más o menos cuánto tiempo te duró?"],
    "Me lo pienso y te confirmo", _st, sender="34605039653")
check("postpone sin orientacion a cita",
      "planeado" not in _join(_out)
      and "mañanas" not in _join(_out))
# Plazo ya conocido: orienta con mananas/tardes, no cuando.
_st = {"greeted": True, "history": list(_hist_labios),
       "topic": "labios", "result": "volume",
       "known_facts": {"zone": "labios", "result": "volume",
                       "previous_treatment": True,
                       "timeframe": "En 1 mes"}}
_out = bot._validate_replies(
    ["¿Cuántos viales te pusieron?"],
    "Me pusieron 1 vial", _st, sender="34605039653")
check("plazo conocido orienta mananas tardes",
      "viales" not in _join(_out)
      and "mañanas o por las tardes" in _join(_out))
# Una sola pregunta de contexto y contexto suficiente: la
# segunda rama ya no va, orienta.
_st = {"greeted": True, "topic": "labios", "result": "volume",
       "known_facts": {"zone": "labios", "result": "volume"},
       "history": [
           {"role": "bot", "text": "¿Qué resultado te gustaría "
            "conseguir en los labios: hidratación, altura o "
            "volumen?"},
           {"role": "patient", "text": "Volumen natural"}]}
_out = bot._validate_replies(
    ["¿Te has hecho algo antes en los labios?"],
    "Volumen natural", _st, sender="34605039653")
check("contexto suficiente tras una pregunta orienta a cita",
      "antes en los labios" not in _join(_out)
      and "planeado realizarte" in _join(_out))
# Sin contexto suficiente, la segunda pregunta de contexto si va.
_st = {"greeted": True, "history": [
    {"role": "bot", "text": "¿Qué zona te gustaría tratar?"},
    {"role": "patient", "text": "Labios"}]}
_out = bot._validate_replies(
    ["¿Qué resultado te gustaría conseguir en los labios: "
     "hidratación, altura o volumen?"],
    "Labios", _st, sender="34605039653")
check("segunda pregunta contexto permitida sin resultado",
      "hidratación" in _join(_out)
      and _st.get("context_questions_asked") == 2)
# Seguridad/clinico no cuenta ni se bloquea por el tope.
_st = {"greeted": True, "history": list(_hist_labios),
       "topic": "labios", "result": "volume",
       "known_facts": {"zone": "labios", "result": "volume"}}
_out = bot._validate_replies(
    ["¿Tienes alguna alergia conocida?"],
    "Vale", _st, sender="34605039653")
check("pregunta seguridad no bloqueada por tope contexto",
      "alergia" in _join(_out) and "planeado" not in _join(_out))
# Orientacion ya preguntada: no se repite.
_st = {"greeted": True, "topic": "labios", "result": "volume",
       "known_facts": {"zone": "labios", "result": "volume"},
       "history": list(_hist_labios) + [
           {"role": "bot", "text": "¿Cuándo tenías planeado "
            "realizarte el tratamiento?"},
           {"role": "patient", "text": "No lo se todavia"}]}
_out = bot._validate_replies(
    ["¿Más o menos cuánto tiempo te duró?"],
    "No lo se todavia", _st, sender="34605039653")
check("orientacion no repetida",
      "planeado" not in _join(_out)
      and "cuánto tiempo te duró" not in _join(_out))
# EN: orienta en ingles tras el tope.
_st = {"greeted": True, "topic": "labios", "result": "volume",
       "form_context": {"english": True},
       "known_facts": {"zone": "labios", "result": "volume"},
       "history": [
           {"role": "bot", "text": "What result would you like "
            "in your lips: hydration, height or volume?"},
           {"role": "patient", "text": "Volume"},
           {"role": "bot", "text": "Have you had lip treatment "
            "before?"},
           {"role": "patient", "text": "Yes, 1 vial, it lasted "
            "very little"}]}
_out = bot._validate_replies(
    ["How long did it last?"],
    "Yes, 1 vial, it lasted very little", _st,
    sender="34605039653")
check("EN orienta a cita tras tope contexto",
      "How long did it last" not in _join(_out)
      and "When were you planning" in _join(_out))


# Anabella +34653432426, 28 dic 2026: formulario zona "Pomulos y
# mandibula", primera vez, lo antes posible. Alba eco el nombre
# del servicio ("pomulos, menton y mandibula", zona no pedida) y
# cerro sin informacion ni avance ("Perfecto, con eso ya me hago
# una idea"). Familia: todo tema de formulario que no sea
# Labios/Botox, y Labios con resultado ya dado.
_FORM_ANABELLA = (
    "¡Hola! He completado el formulario y me gustaría recibir "
    "más información sobre vuestro negocio.\n\n"
    "Phone number: +34653432426\nFull name: Anabella\n"
    "Estamos en Barcelona ¿Vives cerca o puedes acercarte sin "
    "problemas a nuestro centro?: Sí, estoy cerca\n"
    "¿Te has realizado algún tratamiento de medicina estética "
    "anteriormente?: No, jamás\n"
    "¿Cuándo te gustaría hacerte el tratamiento?: "
    "Lo antes posible\n"
    "¿Que zona te gustaría tratar mas específicamente?: "
    "Pómulos y mandíbula")
_r, _st = bot.generate_replies(_FORM_ANABELLA, {},
                               sender="34653432426")
_r = bot._validate_replies(_r, _FORM_ANABELLA, _st,
                           sender="34653432426")
check("formulario Anabella zona propia sin menton inventado",
      "te interesa pómulos y mandíbula" in _join(_r)
      and "pómulos, mentón y mandíbula" not in _join(_r))
check("formulario Anabella informacion y orienta, sin callejon",
      "ya me hago una idea" not in _join(_r)
      and "proyección y definición" in _join(_r)
      and "rostro hinchado" in _join(_r)
      and "mentón" not in _join(_r)
      and "mañanas o por las tardes" in _join(_r)
      and "290" not in _join(_r)
      and sum(x.count("?") for x in _r if "soy Alba" not in x) == 1)
for _zone in ("Ojeras", "Rinomodelación", "Armonización facial"):
    _f = _FORM_ANABELLA.replace("Pómulos y mandíbula", _zone)
    _r, _st = bot.generate_replies(_f, {}, sender="34600000002")
    _r = bot._validate_replies(_r, _f, _st, sender="34600000002")
    check("formulario " + _zone + " informa y orienta",
          "ya me hago una idea" not in _join(_r)
          and "mañanas o por las tardes" in _join(_r)
          and sum(x.count("?") for x in _r
                  if "soy Alba" not in x) == 1)
# Labios con resultado ya dado: tampoco callejon.
_f = (_FORM_ANABELLA.replace("Pómulos y mandíbula", "Labios")
      + "\nResultado que buscas: volumen natural")
_r, _st = bot.generate_replies(_f, {}, sender="34600000002")
_r = bot._validate_replies(_r, _f, _st, sender="34600000002")
check("formulario labios resultado dado informa y orienta",
      "ya me hago una idea" not in _join(_r)
      and "hidratación, altura o volumen" not in _join(_r)
      and "mañanas o por las tardes" in _join(_r))
# Sin plazo: orienta con cuando, no repregunta zona/previo.
_f = _FORM_ANABELLA.replace(
    "¿Cuándo te gustaría hacerte el tratamiento?: "
    "Lo antes posible\n", "")
_r, _st = bot.generate_replies(_f, {}, sender="34600000002")
_r = bot._validate_replies(_r, _f, _st, sender="34600000002")
check("formulario sin plazo orienta cuando planeado",
      "Cuándo tenías planeado" in _join(_r)
      and "primera vez" in _join(_r))
# Informacion pura sin formulario: sigue sin mananas/tardes.
_out = bot._validate_replies(
    ["¿Prefieres por las mañanas o por las tardes?"],
    "quiero información de labios",
    {"greeted": True, "history": ["x"]})
check("informacion pura sin empuje mananas tardes",
      "mañanas" not in _join(_out))
# EN form, non-labios topic: info + orientation in English.
_FORM_EN2 = (
    "Hi! I have completed the form and I would like more "
    "information.\nFull name: Jo\n"
    "Have you had any previous aesthetic treatment?: Never\n"
    "When would you like to do the treatment?: As soon as "
    "possible\nWhich area would you like to treat?: Cheeks")
_r, _st = bot.generate_replies(_FORM_EN2, {}, sender="34600000003")
_r = bot._validate_replies(_r, _FORM_EN2, _st, sender="34600000003")
check("form EN cheeks informa y orienta en ingles",
      "clear idea" not in _join(_r)
      and "mornings or afternoons" in _join(_r).lower())

# Marian Miño Rolon +34677379758, 28 dic 2026: formulario zona
# "Rostro completo", primera vez, en 1 mes. Alba reconocio
# primera vez/plazo pero repregunto "¿Qué zona te gustaría
# tratar?" porque "rostro completo" no mapeaba a ningun tema y
# la zona del formulario se descartaba. Familia: zona amplia
# (rostro/cara completo/a, todo el rostro, total/full face) es
# armonizacion facial; y toda zona de formulario ya respondida,
# aunque no mapee a un tema, se ecoa y nunca se repregunta.
_FORM_MARIAN = (
    "¡Hola! He completado el formulario y me gustaría recibir "
    "más información sobre vuestro negocio.\n\n"
    "Phone number: 677379758\nFull name: Marian Miño Rolon\n"
    "Estamos en Barcelona ¿Vives cerca o puedes acercarte sin "
    "problemas a nuestro centro?: Sí, estoy cerca\n"
    "¿Te has realizado algún tratamiento de medicina estética "
    "anteriormente?: No, jamás\n"
    "¿Cuándo te gustaría hacerte el tratamiento?: En 1 mes\n"
    "¿Que zona te gustaría tratar mas específicamente?: "
    "Rostro completo")
_r, _st = bot.generate_replies(_FORM_MARIAN, {},
                               sender="34677379758")
_r = bot._validate_replies(_r, _FORM_MARIAN, _st,
                           sender="34677379758")
check("formulario Marian rostro completo sin repreguntar zona",
      "te interesa rostro completo" in _join(_r)
      and "primera vez" in _join(_r)
      and "en 1 mes" in _join(_r)
      and "Qué zona te gustaría tratar" not in _join(_r)
      and "armonización facial" in _join(_r)
      and "mañanas o por las tardes" in _join(_r)
      and "580" not in _join(_r)
      and sum(x.count("?") for x in _r if "soy Alba" not in x) == 1)
for _zone in ("Cara completa", "Todo el rostro", "Toda la cara",
              "Rostro entero", "Total face", "Full face"):
    _f = _FORM_MARIAN.replace("Rostro completo", _zone)
    _r, _st = bot.generate_replies(_f, {}, sender="34600000004")
    _r = bot._validate_replies(_r, _f, _st, sender="34600000004")
    check("formulario zona amplia " + _zone + " no repregunta",
          ("te interesa " + _zone[:1].lower() + _zone[1:])
          in _join(_r)
          and "Qué zona te gustaría tratar" not in _join(_r)
          and "armonización facial" in _join(_r)
          and "580" not in _join(_r))
# Zona de formulario sin tema mapeado: eco propio + orienta a
# mejorar, nunca repreguntar la zona ya respondida.
_f = _FORM_MARIAN.replace("Rostro completo", "Piel en general")
_r, _st = bot.generate_replies(_f, {}, sender="34600000004")
_r = bot._validate_replies(_r, _f, _st, sender="34600000004")
check("formulario zona no mapeada ecoa y no repregunta",
      "te interesa piel en general" in _join(_r)
      and "Qué zona te gustaría tratar" not in _join(_r)
      and "más te gustaría mejorar" in _join(_r))
# Chat (sin formulario): "total face" tambien es armonizacion.
_r, _st = bot.generate_replies(
    "La verdad hacerme un poco de todo, como un total face, "
    "sin perder la expresión de mi cara",
    {"greeted": True, "history": ["x"]}, sender="34600000004")
_r = bot._validate_replies(
    _r, "La verdad hacerme un poco de todo, como un total "
    "face, sin perder la expresión de mi cara", _st,
    sender="34600000004")
check("chat total face armonizacion sin repreguntar zona",
      "más te gustaría cambiar en tu rostro" in _join(_r)
      and "Qué zona" not in _join(_r)
      and "580" not in _join(_r))

# Respuesta generica Agustin pomulos/mandibula (28 dic 2026,
# captura Anabella, "junto con la correccion de este error"):
# objetivo proyeccion/definicion sin rostro hinchado; precio por
# viales solo cuando corresponde, sin verte dificil decidir,
# sutil ambas zonas 2-3 viales como mucho, 290 EUR/vial; zonas
# solo las pedidas, sin menton inventado ni typo "son verte".
def _form_zone(zone, extra="", state=None, sender="34600000007"):
    _f = _FORM_ANABELLA.replace("Pómulos y mandíbula", zone) + extra
    _r, _st = bot.generate_replies(_f, state or {}, sender=sender)
    return bot._validate_replies(_r, _f, _st, sender=sender)
def _chat(text, state=None):
    _st0 = {"greeted": True, "history": ["x"]}
    _st0.update(state or {})
    _r, _st = bot.generate_replies(text, _st0,
                                   sender="34600000008")
    return bot._validate_replies(_r, text, _st,
                                 sender="34600000008")
_r = _form_zone("Pómulos")
check("formulario pomulos solo patron singular sin precio",
      "En los pómulos se busca" in _join(_r)
      and "mandíbula" not in _join(_r)
      and "mentón" not in _join(_r)
      and "290" not in _join(_r)
      and "mañanas o por las tardes" in _join(_r))
_r = _form_zone("Mandíbula")
check("formulario mandibula solo patron singular",
      "En la mandíbula se busca" in _join(_r)
      and "pómulos" not in _join(_r)
      and "mentón" not in _join(_r)
      and "290" not in _join(_r))
_r = _form_zone("Arco mandibular", "\n¿Cuánto cuesta?")
check("formulario arco mandibular precio por viales",
      "sin verte es muy difícil decidir" in _join(_r)
      and "1 o 2 viales" in _join(_r)
      and "290 €" in _join(_r)
      and "mentón" not in _join(_r)
      and "son verte" not in _join(_r))
_r = _form_zone("Óvalo facial", "\n¿Cuánto cuesta?")
check("formulario ovalo facial precio mandibula",
      "En la mandíbula se busca" in _join(_r)
      and "290 €" in _join(_r) and "mentón" not in _join(_r))
_r = _form_zone("Mentón")
check("formulario menton solo si lo pide",
      "En el mentón se busca" in _join(_r)
      and "pómulos" not in _join(_r))
_f = _FORM_ANABELLA.replace("No, jamás", "Sí, hace un año")
_r, _st = bot.generate_replies(_f, {}, sender="34600000007")
_r = bot._validate_replies(_r, _f, _st, sender="34600000007")
check("formulario previo no repregunta y orienta",
      "primera vez" not in _join(_r)
      and "proyección y definición" in _join(_r)
      and "mañanas o por las tardes" in _join(_r))
_r = _form_zone("Pómulos y mandíbula", state={
    "next_appointment": {"id": "a1", "date": "2026-12-29",
                         "time": "10:30"}})
check("formulario ya tiene cita sin empuje de otra",
      "proyección y definición" in _join(_r)
      and "mañanas" not in _join(_r)
      and "290" not in _join(_r))
_r = _chat("Hola, quiero información de pómulos y mandíbula, "
           "algo sutil. ¿Cuánto cuesta?")
check("chat precio ambos sutil patron Agustin exacto",
      "En ambos tratamientos se busca aumentar su proyección "
      "y definición" in _join(_r)
      and "sin verte es muy difícil decidir" in _join(_r)
      and "2 a 3 viales como mucho" in _join(_r)
      and "290 €" in _join(_r)
      and "mentón" not in _join(_r)
      and "son verte" not in _join(_r)
      and "soy Alba" not in _join(_r))
_r = _chat("Quiero tratarme los pómulos")
check("chat pomulos sin precio pedido sin precio",
      "En los pómulos se busca" in _join(_r)
      and "290" not in _join(_r)
      and "mandíbula" not in _join(_r))
_r = _chat("¿Cuánto cuesta definir la mandíbula? Quiero un "
           "resultado bien definido")
check("chat precio definido sin cantidad inventada",
      "más definido, la cantidad se define en la valoración"
      in _join(_r)
      and "2 a 3 viales" not in _join(_r)
      and "290 €" in _join(_r))
_r = _chat("¿Cuánto cuesta el mentón?")
check("chat menton pedido precio una zona",
      "En el mentón se busca" in _join(_r)
      and "1 o 2 viales" in _join(_r))
_r = _chat("Me puse ácido hialurónico en los pómulos hace un "
           "año y quiero repetir. ¿Cuánto cuesta?")
check("chat previo normal precio sin derivar",
      "290 €" in _join(_r)
      and "valorarlo el doctor" not in _join(_r))
_r = _chat("Me puse un producto hace años en los pómulos, no "
           "sé qué era y tengo bolas. ¿Cuánto cuesta arreglarlo?")
check("chat producto desconocido bolas deriva sin precio",
      "valorarlo el doctor en persona" in _join(_r)
      and "290" not in _join(_r))
_r = _chat("Hi, how much are cheekbones and jawline? "
           "Something subtle", {"lang": "en"})
check("chat EN cheekbones jawline patron en ingles",
      "projection and definition" in _join(_r)
      and "puffy-looking face" in _join(_r)
      and "2 to 3 vials at most" in _join(_r)
      and "290 euros" in _join(_r)
      and "chin" not in _join(_r).lower())
_r = _chat("Lo pienso y te aviso. ¿Cuánto cuesta pómulos y "
           "mandíbula?",
           {"topic": "Pómulos, mentón y mandíbula",
            "stage": "informed"})
check("posterga con precio sin empuje",
      "290 €" in _join(_r)
      and "mañanas" not in _join(_r)
      and "hueco" not in _join(_r))
_r = _chat("¿Cuánto cuesta pómulos y mandíbula? ¿Cuánto dura? "
           "¿Dónde están?")
check("varias preguntas precio duracion direccion",
      "290 €" in _join(_r)
      and "año y medio" in _join(_r)
      and "Saragossa 58" in _join(_r)
      and "mentón" not in _join(_r))
_r = _chat("¿Cuánto cuesta labios y pómulos?")
check("multi precio labios y pomulos sin menton",
      "revisión a los 15 o 20 días" in _join(_r)
      and "En los pómulos se busca" in _join(_r)
      and "mentón" not in _join(_r))
_r = _chat("¿Cuánto dura lo de pómulos y mandíbula?")
check("duracion pomulos mandibula sin precio",
      "año y medio" in _join(_r) and "290" not in _join(_r))
check("prompt patron pomulos mandibula cargado",
      "rostro hinchado" in bot._claude_system_prompt({}, "")
      and "son verte" not in bot._claude_system_prompt({}, ""))


# Restaurado 28 dic 2026: 0b14b9a (menos preguntas) se subio
# desde una base anterior a 17738cc y perdio el arreglo de
# cristian medina. Status de plantilla no es takeover; botones
# de recordatorio bajo takeover/pausa se registran, nunca se
# pierden; external-sent-ids lista se carga.
def _status_delivery(category, wamid="wamid.tpl1",
                     recipient="34667657979"):
    st = {"id": wamid, "status": "read", "recipient_id": recipient}
    if category:
        st["pricing"] = {"billable": True, "pricing_model": "PMP",
                         "category": category, "type": "regular"}
    return {"entry": [{"changes": [{"field": "messages", "value": {
        "contacts": [{"wa_id": recipient}],
        "statuses": [st]}}]}]}
for _cat in ("marketing", "utility", "authentication"):
    check("status plantilla " + _cat + " no es takeover",
          list(bot._extract_human_takeovers(
              _status_delivery(_cat))) == [])
check("status service sigue siendo takeover manual",
      list(bot._extract_human_takeovers(
          _status_delivery("service", "wamid.manual1")))
      == ["34667657979"])
check("external-sent-ids lista cargada",
      len(bot._bot_sent_ids) >= 118)
_n = len(bot._pending_approvals)
check("Confirmo bajo takeover registra silencio",
      bot._register_reminder_reply_silently(
          "34667657980", "Confirmo!") == "CONFIRMO"
      and len(bot._pending_approvals) == _n + 1
      and bot._pending_approvals[-1]["event_type"]
      == "confirmo_cita"
      and bot._pending_approvals[-1]["notify"] is False)
check("Mover bajo takeover avisa sin actuar",
      bot._register_reminder_reply_silently(
          "34667657981", "Movercita.") == "MOVER CITA"
      and bot._pending_approvals[-1]["notify"] is True)
check("No podra bajo takeover avisa sin actuar",
      bot._register_reminder_reply_silently(
          "34667657982", "No podre asistir")
      == "NO PODRA ASISTIR / CANCELAR"
      and bot._pending_approvals[-1]["notify"] is True)

# Judit +34603510031, 28 Dec 2026 11:56 Madrid: "Hello!!" got
# "Hola Judit, ¿qué tal? ... Así te busco un hueco libre." Root
# causes: "hello" was not a greeting (fell to the model, which
# pushed mornings/afternoons), and the named greeting question
# consumed the validator's one-question budget, stripping the real
# question and leaving the dangling slot promise.
_st = bot._fresh_state()
_st.update(is_patient=True, patient_name="Judit Valls",
           patient_checked=True)
_txt, _st2 = bot._wrap(
    ["¿Prefieres por las mañanas o por las tardes? "
     "Así te busco un hueco libre."], _st)
_out = " ".join(bot._validate_replies(_txt, "Hello!!", _st2))
check("Judit saludo con nombre no quita pregunta franja",
      "mañanas o por las tardes" in _out
      and "busco un hueco libre" in _out)
_out = " ".join(bot._validate_replies(
    ["Hola Judit, ¿qué tal? Buenos días. Un gusto, soy Alba, "
     "la asistente del doctor. ¿En qué te puedo ayudar hoy?"],
    "Hola", bot._fresh_state()))
check("Judit saludo con nombre conserva en que ayudar",
      "En qué te puedo ayudar" in _out)
_out = " ".join(bot._validate_replies(
    ["Hello Judit, how are you? Good morning. Nice to meet you, "
     "I'm Alba, the doctor's assistant. Do you prefer mornings "
     "or afternoons? That way I can look for a free slot for you."],
    "Hello", {}))
check("Judit saludo EN con nombre conserva pregunta",
      "mornings or afternoons" in _out
      and "free slot for you" in _out)
check("Judit promesa hueco sola bloqueada",
      bot._validate_replies(["Así te busco un hueco libre."],
                            "hola", {}) == [])
check("Judit promesa hueco EN sola bloqueada",
      bot._validate_replies(
          ["That way I can look for a free slot for you."],
          "hello", {}) == [])
for _g, _en in (("Hello!!", True), ("Hi", True), ("Hey", True),
                ("Good morning", True), ("Hola!!", False),
                ("Buenas tardes", False)):
    _r, _s, _e = bot.generate_replies_claude(_g, bot._fresh_state())
    _j = " ".join(_r)
    check("Judit saludo puro claude " + _g,
          "hueco" not in _j and "tratamiento preguntas" not in _j
          and ("How can I help you" in _j) == _en
          and ("En qué te puedo ayudar" in _j) == (not _en))
    _r2 = bot.generate_replies(_g, bot._fresh_state())[0]
    _j2 = " ".join(_r2)
    check("Judit saludo puro script " + _g,
          "hueco" not in _j2
          and ("How can I help you" in _j2) == _en)
_r, _s, _e = bot.generate_replies_claude(
    "Hola, quiero una cita", bot._fresh_state())
check("Judit saludo con cita si entra a reserva",
      "mañanas o por las tardes" in " ".join(_r))
_out = bot._validate_replies(
    ["¿Qué zona te gustaría tratar? ¿Cuándo tenías planeado "
     "realizarte el tratamiento?"], "quiero informacion", {})
check("Judit dos preguntas sustantivas sigue una",
      " ".join(_out).count("?") == 1)



# Carol +34667802430, 28 dic 2026 13:03-13:06 Madrid (captura
# Agustin): formulario labios, salientes MANUALES de Agustin (Alba
# en human_takeover en cola), paciente: labios hechos 3 veces en
# tres sitios, ano y medio entre tratamientos, la forma no acaba
# de gustarle, pide valoracion. Agustin 13:08: "No modifiques,
# sumalo a una posible respuesta como ejemplo" / "En caso similar".
# Solo ejemplo aditivo en prompt/estilo, sin cambiar logica/reglas.
_prompt_carol = bot._claude_system_prompt({}, "")
check("ejemplo Carol labios previos en prompt",
      "captura Carol +34667802430" in _prompt_carol
      and "vemos tu caso y luego tomas la decisión" in _prompt_carol
      and "NO plantilla ni regla nueva" in _prompt_carol
      and "nunca textual ni copiada" in _prompt_carol)
check("ejemplo Carol delimitado sin tocar derivaciones",
      "No aplica como ejemplo si hay bolas" in _prompt_carol
      and "retirar/disolver el producto" in _prompt_carol
      and "sin modificar reglas ni flujos existentes" in _prompt_carol)
# Flujos existentes intactos: bolas deriva clinica sin precio,
# precio labios pedido 290 con revision, postergar sin empuje.
_r, _s = bot.generate_replies(
    "Me los he hecho 3 veces en otros sitios, tengo bolas en los "
    "labios y la forma no me gusta, quiero una valoracion",
    {"greeted": True, "topic": "labios", "history": ["x"]},
    sender=None)
check("Carol familia bolas sigue derivando sin precio",
      _s.get("stage") == "escalated" and "290" not in " ".join(_r)
      and "mañanas o por las tardes" not in " ".join(_r))
_r, _s = bot.generate_replies(
    "Quiero informacion de labios, me los hice una vez hace un "
    "ano y medio y no me gusto el resultado. Cuanto cuesta?",
    {"greeted": True, "history": ["x"]}, sender=None)
check("Carol familia precio pedido 290 con revision",
      "290" in " ".join(_r) and "15 o 20" in " ".join(_r)
      and "30 euros de reserva" not in " ".join(_r))
_r, _s = bot.generate_replies(
    "Me hice los labios en otro sitio y no me gusta la forma, "
    "lo pienso y te aviso",
    {"greeted": True, "topic": "labios", "history": ["x"]},
    sender=None)
check("Carol familia postergar sin empuje",
      "mañanas o por las tardes" not in " ".join(_r)
      and "hueco" not in " ".join(_r))

# --- Vanessa soledad, 28 Dec 2026: Movercita -> "para enero" ->
# "Tardes" offered 29 December and Alba re-introduced herself.
# Root causes: "para enero" was not a recognised period, the move
# flow never stored/used a period, and answering the part
# restarted the search from the cita's own day. Simulated Docfav:
# Tue 10:30-20:00, Wed-Fri 15:30-20:00 Madrid, other days closed.
from datetime import datetime as _dt_v, timedelta as _td_v, timezone as _tz_v
_orig_now_v = bot._madrid_now
bot._madrid_now = lambda: _dt_v(2026, 12, 28, 18, 10,
                                tzinfo=bot.MADRID_TZ)
_appt_v = {"id": "appt-vanessa", "service_id": "svc-revision",
           "client_id": "cli-vanessa", "service": "revisión",
           "date": "2026-12-29", "time": "11:30", "duration": 20,
           "status": "confirmed"}
bot._docfav_next_appointment = lambda cid: dict(_appt_v)
def _mock_slots_v(day):
    if day.weekday() in (0, 5, 6):
        return []
    start_h = 10.5 if day.weekday() == 1 else 15.5
    base = _dt_v(day.year, day.month, day.day, tzinfo=_tz_v.utc)
    out = []
    t = start_h
    while t < 20.0:
        utc = base + _td_v(hours=t - 1)
        out.append({"from_utc": utc.isoformat(), "available": True})
        t += 0.25
    return out
bot._docfav_day_slots = _mock_slots_v
bot._docfav_find_appointment = lambda cid, start: None
bot._docfav_is_start_free = lambda day, t, dur: True
_calls_v = {"create": 0, "cancel": []}
bot._docfav_create_appointment = (
    lambda cid, svc, a, b: _calls_v.__setitem__(
        "create", _calls_v["create"] + 1) or "appt-new-v")
bot._docfav_verify_appointment = _verified_result
bot._docfav_cancel_appointment = (
    lambda aid: _calls_v["cancel"].append(aid) or True)
bot._docfav_appointment_status = lambda aid, day: "cancelled"
_st_v = {"patient_checked": True, "is_patient": True,
         "patient_name": "Vanessa", "client_id": "cli-vanessa",
         "history": ["x"]}
check("periodo para enero reconocido",
      str(bot._period_constraint(
          bot._norm("puede ser para enero por favor"))["start"])
      == "2027-01-01")
check("periodo para el mes de enero",
      bot._period_constraint(
          bot._norm("para el mes de enero"))["label"]
      == "en enero")
check("periodo in January",
      bot._period_constraint(
          bot._norm("in January please"))["label"]
      == "in January")
check("periodo next month",
      str(bot._period_constraint(
          bot._norm("next month"))["start"]) == "2027-01-01")
r, st = bot.generate_replies("Movercita.", dict(_st_v),
                             sender="34613853002")
check("Vanessa Movercita sin re-presentacion",
      "soy Alba" not in " ".join(r)
      and "mañanas o por las tardes" in " ".join(r)
      and st.get("stage") == "change_part")
r, st = bot.generate_replies(
    "Holaaa puede ser para enero por favor", st,
    sender="34613853002")
check("Vanessa para enero reconocido y franja una vez",
      "enero" in " ".join(r)
      and "mañanas o por las tardes" in " ".join(r)
      and "diciembre" not in " ".join(r)
      and st.get("change_period", {}).get("label") == "en enero")
r, st = bot.generate_replies("Tardes", st, sender="34613853002")
check("Vanessa tardes ofrece enero tarde real",
      st.get("stage") == "change_slots"
      and st.get("booking_slots")
      and all(s["date"].startswith("2027-01")
              and s["time"] >= "14:00"
              for s in st["booking_slots"])
      and "diciembre" not in " ".join(r)
      and "Tu cita es" not in " ".join(r))
_slot_v = st["booking_slots"][0]
r, st = bot.generate_replies(
    "%s de enero a las %s" % (_slot_v["date"][8:10].lstrip("0"),
                              _slot_v["time"]),
    st, sender="34613853002")
check("Vanessa elige hueco enero y mueve verificado",
      _calls_v["create"] == 1
      and _calls_v["cancel"] == ["appt-vanessa"]
      and any("quedó cambiada" in x and "enero" in x
              for x in r))
# Enero + tardes en un solo mensaje: opciones directas.
r, st = bot.generate_replies(
    "Quiero mover mi cita para enero por las tardes",
    dict(_st_v, greeted=True), sender="34613853003")
check("mover enero tardes un mensaje directo",
      st.get("stage") == "change_slots"
      and all(s["date"].startswith("2027-01")
              and s["time"] >= "14:00"
              for s in st.get("booking_slots") or [])
      and "mañanas o por las tardes" not in " ".join(r))
# Tardes primero, periodo despues: el periodo manda.
r, st = bot.generate_replies("Movercita.",
                             dict(_st_v, greeted=True),
                             sender="34613853004")
r, st = bot.generate_replies("Tardes", st, sender="34613853004")
r, st = bot.generate_replies("Perdona pero sería para enero", st,
                             sender="34613853004")
check("mover tardes luego enero reofrece enero",
      all(s["date"].startswith("2027-01")
          and s["time"] >= "14:00"
          for s in st.get("booking_slots") or [])
      and "diciembre" not in " ".join(r))
# Mes que viene + mananas.
r, st = bot.generate_replies(
    "Quiero mover mi cita al mes que viene por las mañanas",
    dict(_st_v, greeted=True), sender="34613853005")
check("mover mes que viene mananas",
      st.get("booking_slots")
      and all(s["date"].startswith("2027-01")
              and s["time"] < "14:00"
              for s in st["booking_slots"]))
# Dependiendo del dia dentro del periodo: sin repreguntar franja.
r, st = bot.generate_replies(
    "Quiero mover mi cita para enero, dependiendo del día",
    dict(_st_v, greeted=True), sender="34613853006")
check("mover enero dependiendo del dia",
      st.get("booking_slots")
      and all(s["date"].startswith("2027-01")
              for s in st["booking_slots"])
      and "mañanas o por las tardes" not in " ".join(r))
# Sin hueco en el periodo: decirlo y esperar instrucciones,
# nunca ofrecer febrero por iniciativa propia.
bot._docfav_day_slots = (
    lambda day: [] if day.month == 1 else _mock_slots_v(day))
r, st = bot.generate_replies(
    "Quiero mover mi cita para enero por las tardes",
    dict(_st_v, greeted=True), sender="34613853007")
check("mover enero sin hueco informa y espera",
      "no hay huecos libres" in " ".join(r)
      and "en enero" in " ".join(r)
      and "febrero" not in " ".join(r)
      and "Tu cita sigue como estaba" in " ".join(r)
      and not st.get("booking_slots"))
bot._docfav_day_slots = _mock_slots_v
# English move to a period.
r, st = bot.generate_replies(
    "I need to move my appointment to January, afternoons please",
    dict(_st_v, greeted=True), sender="34613853008")
check("move January afternoons english",
      st.get("booking_slots")
      and all(s["date"].startswith("2027-01")
              and s["time"] >= "14:00"
              for s in st["booking_slots"])
      and "availability" in " ".join(r))
# Postergar el cambio: cierre breve, sin huecos ni loop de franja.
r, st = bot.generate_replies("Movercita.",
                             dict(_st_v, greeted=True),
                             sender="34613853009")
r, st = bot.generate_replies("Lo pienso y te aviso", st,
                             sender="34613853009")
check("mover postergar cierre breve",
      st.get("stage") == "done"
      and "hueco" not in " ".join(r)
      and "mañanas o por las tardes" not in " ".join(r))
# Variantes del mismo error (Agustin, 28 dic 2026): febrero,
# marzo, semana siguiente y fecha concreta conservan la
# restriccion temporal; la franja se suma, nunca la sustituye.
for _txt, _pref, _part in (
        ("Quiero mover mi cita para febrero por las tardes",
         "2027-02", "tarde"),
        ("Quiero mover mi cita para marzo por las mañanas",
         "2027-03", "manana"),
        ("Quiero mover mi cita a la semana siguiente por las tardes",
         "2027-01", "tarde")):
    r, st = bot.generate_replies(
        _txt, dict(_st_v, greeted=True), sender="34613853010")
    check("mover variante periodo " + _pref + " " + _part,
          st.get("booking_slots")
          and all(s["date"].startswith(_pref)
                  and (s["time"] >= "14:00" if _part == "tarde"
                       else s["time"] < "14:00")
                  for s in st["booking_slots"])
          and "diciembre" not in " ".join(r))
r, st = bot.generate_replies(
    "Quiero mover mi cita al 12 de enero por las tardes",
    dict(_st_v, greeted=True), sender="34613853011")
check("mover fecha concreta 12 enero tardes",
      st.get("booking_slots")
      and all(s["date"] == "2027-01-12"
              and s["time"] >= "14:00"
              for s in st["booking_slots"]))
# Cambiar de franja no borra el mes: enero -> tardes -> mananas
# sigue ofreciendo enero, nunca diciembre.
r, st = bot.generate_replies("Movercita.",
                             dict(_st_v, greeted=True),
                             sender="34613853012")
check("mover sin decir te la muevo antes de verificar",
      "te la muevo" not in " ".join(r))
r, st = bot.generate_replies(
    "Holaaa puede ser para enero por favor", st,
    sender="34613853012")
r, st = bot.generate_replies("Tardes", st, sender="34613853012")
r, st = bot.generate_replies("Mejor por las mañanas", st,
                             sender="34613853012")
check("mover enero cambio franja conserva enero",
      st.get("booking_slots")
      and all(s["date"].startswith("2027-01")
              and s["time"] < "14:00"
              for s in st["booking_slots"])
      and "diciembre" not in " ".join(r))

check("prompt mover a un periodo Vanessa",
      "MOVER UNA CITA A UN PERIODO" in bot._claude_system_prompt(
          {}, "hola"))

# --- Restricciones temporales GENERALES (Agustin, 28 dic 2026):
# cualquier determinante se conserva todo el flujo, las
# respuestas acumulan, un cambio explícito actualiza solo esa
# dimensión y sin hueco dentro de TODO lo pedido se informa y
# se espera, nunca se amplía. Mock: mar 10:30-20, mié-vie
# 15:30-20 Madrid; hoy lunes 28 dic 2026 18:10.
def _gen_t(m, st=None):
    st = st or {"greeted": True, "history": ["x"]}
    return bot.generate_replies(m, st, sender="34613853020")
def _slots_ok(st, pred):
    return bool(st.get("booking_slots")) and all(
        pred(x) for x in st["booking_slots"])
# Parser: rangos, cotas de mes, relativos, próximo día, EN.
_pc = bot._period_constraint(bot._norm("del 5 al 12 de enero"))
check("temporal rango del 5 al 12 enero",
      str(_pc["start"]) == "2027-01-05"
      and str(_pc["end"]) == "2027-01-12")
_pc = bot._period_constraint(bot._norm("entre el 5 y el 12 de enero"))
check("temporal rango entre el 5 y el 12",
      str(_pc["start"]) == "2027-01-05"
      and str(_pc["end"]) == "2027-01-12")
_pc = bot._period_constraint(bot._norm("from January 5 to January 12"))
check("temporal range EN",
      str(_pc["start"]) == "2027-01-05"
      and str(_pc["end"]) == "2027-01-12")
_pc = bot._period_constraint(bot._norm("antes de febrero"))
check("temporal antes de febrero",
      str(_pc["end"]) == "2027-01-31")
_pc = bot._period_constraint(bot._norm("a partir de enero"))
check("temporal a partir de enero",
      str(_pc["start"]) == "2027-01-01" and _pc["end"] is None)
_pc = bot._period_constraint(bot._norm("después de enero"))
check("temporal despues de enero desde febrero",
      str(_pc["start"]) == "2027-02-01")
_pc = bot._period_constraint(bot._norm("before February"))
check("temporal before February", str(_pc["end"]) == "2027-01-31")
check("temporal proximo martes",
      str(bot._resolve_day("el próximo martes",
                           bot._norm("el próximo martes")))
      == "2026-12-29")
check("temporal next Tuesday",
      str(bot._resolve_day("next Tuesday",
                           bot._norm("next Tuesday")))
      == "2026-12-29")
check("temporal manana y pasado manana",
      str(bot._resolve_day("mañana", bot._norm("mañana")))
      == "2026-12-29"
      and str(bot._resolve_day("pasado mañana",
                               bot._norm("pasado mañana")))
      == "2026-12-30")
check("prompt restricciones temporales generales",
      "RESTRICCIONES TEMPORALES GENERALES"
      in bot._claude_system_prompt({}, "hola"))
# Reserva: próximo martes + tarde (mensajes cortos acumulando).
r, st = _gen_t("Quiero una cita el próximo martes")
r, st = _gen_t("Por la tarde", st)
check("reserva proximo martes mas tarde solo ese martes tarde",
      _slots_ok(st, lambda x: x["date"] == "2026-12-29"
                and x["time"] >= "14:00"))
# Reserva: mes + día de semana + franja.
r, st = _gen_t("Quiero una cita en enero")
r, st = _gen_t("Martes", st)
check("reserva enero mas martes dentro de enero",
      _slots_ok(st, lambda x: x["date"].startswith("2027-01")
                and _date.fromisoformat(x["date"]).weekday() == 1))
r, st = _gen_t("Tardes", st)
check("reserva enero martes tardes acumula todo",
      _slots_ok(st, lambda x: x["date"].startswith("2027-01")
                and _date.fromisoformat(x["date"]).weekday() == 1
                and x["time"] >= "14:00"))
# Reserva: rango, antes de, a partir de, relativos.
r, st = _gen_t("Quiero una cita del 5 al 12 de enero por las mañanas")
check("reserva rango 5 a 12 enero mananas",
      _slots_ok(st, lambda x: "2027-01-05" <= x["date"]
                <= "2027-01-12" and x["time"] < "14:00"))
r, st = _gen_t("Quiero una cita antes de febrero por las tardes")
check("reserva antes de febrero tardes sin febrero",
      _slots_ok(st, lambda x: x["date"] < "2027-02-01"
                and x["time"] >= "14:00"))
r, st = _gen_t("Quiero una cita a partir del 12 de enero "
               "por las mañanas")
check("reserva a partir del 12 enero mananas",
      _slots_ok(st, lambda x: x["date"] >= "2027-01-12"
                and x["time"] < "14:00"))
r, st = _gen_t("Quiero una cita mañana por la tarde")
check("reserva manana tarde",
      _slots_ok(st, lambda x: x["date"] == "2026-12-29"
                and x["time"] >= "14:00"))
r, st = _gen_t("Quiero una cita pasado mañana por la tarde")
check("reserva pasado manana tarde",
      _slots_ok(st, lambda x: x["date"] == "2026-12-30"
                and x["time"] >= "14:00"))
# Reserva: hora exacta y ventana; corrección de hora conserva mes.
r, st = _gen_t("Quiero una cita en enero a las 17:00")
check("reserva enero hora exacta 17",
      _slots_ok(st, lambda x: x["date"].startswith("2027-01")
                and x["time"] == "17:00"))
r, st = _gen_t("Mejor a las 16:00", st)
check("reserva correccion hora conserva enero",
      _slots_ok(st, lambda x: x["date"].startswith("2027-01")
                and x["time"] == "16:00"))
r, st = _gen_t("Quiero una cita en enero entre las 16 y las 18")
check("reserva enero ventana 16 a 18",
      _slots_ok(st, lambda x: x["date"].startswith("2027-01")
                and "16:00" <= x["time"] <= "18:00"))
# Reserva: corrección de mes conserva franja; corrección de
# franja conserva mes.
r, st = _gen_t("Quiero una cita en enero por las tardes")
r, st = _gen_t("Mejor febrero", st)
check("reserva correccion mes conserva tardes",
      _slots_ok(st, lambda x: x["date"].startswith("2027-02")
                and x["time"] >= "14:00"))
r, st = _gen_t("Mejor por las mañanas", st)
check("reserva correccion franja conserva febrero",
      _slots_ok(st, lambda x: x["date"].startswith("2027-02")
                and x["time"] < "14:00"))
# Reserva: sin hueco dentro de todo lo pedido -> informa y
# espera; la instrucción siguiente actualiza solo la franja.
r, st = _gen_t("¿Qué disponibilidad hay el miércoles "
               "por la mañana?")
check("reserva miercoles manana sin hueco espera",
      "no hay huecos libres" in " ".join(r)
      and "17:30" not in " ".join(r)
      and not st.get("booking_slots"))
r, st = _gen_t("Mejor por la tarde", st)
check("reserva tras espera cambio franja mismo miercoles",
      _slots_ok(st, lambda x: x["date"] == "2026-12-30"
                and x["time"] >= "14:00"))
# Reserva: semana siguiente + día + franja; mes que viene.
r, st = _gen_t("Quiero una cita la semana siguiente")
r, st = _gen_t("Jueves", st)
r, st = _gen_t("Tardes", st)
check("reserva semana siguiente jueves tardes",
      _slots_ok(st, lambda x: x["date"] == "2027-01-07"
                and x["time"] >= "14:00"))
r, st = _gen_t("Quiero una cita el mes que viene por las mañanas")
check("reserva mes que viene mananas",
      _slots_ok(st, lambda x: x["date"].startswith("2027-01")
                and x["time"] < "14:00"))
# Reserva EN: next Tuesday afternoon; range mornings.
r, st = _gen_t("I would like to book next Tuesday afternoon")
check("booking next Tuesday afternoon EN",
      _slots_ok(st, lambda x: x["date"] == "2026-12-29"
                and x["time"] >= "14:00"))
r, st = _gen_t("I would like to book from January 5 to "
               "January 12 in the mornings")
check("booking range mornings EN",
      _slots_ok(st, lambda x: "2027-01-05" <= x["date"]
                <= "2027-01-12" and x["time"] < "14:00"))
# Modificación: próximo martes tarde; cortos mes+día+franja.
r, st = bot.generate_replies(
    "Quiero mover mi cita al próximo martes por la tarde",
    dict(_st_v, greeted=True), sender="34613853021")
check("mover proximo martes tarde solo ese martes",
      _slots_ok(st, lambda x: x["date"] == "2026-12-29"
                and x["time"] >= "14:00"))
r, st = bot.generate_replies("Movercita.",
                             dict(_st_v, greeted=True),
                             sender="34613853022")
r, st = bot.generate_replies("Enero", st, sender="34613853022")
check("mover enero corto reconocido",
      "en enero" in " ".join(r)
      and "mañanas o por las tardes" in " ".join(r))
r, st = bot.generate_replies("Martes", st, sender="34613853022")
r, st = bot.generate_replies("Tardes", st, sender="34613853022")
check("mover enero martes tardes acumula todo",
      _slots_ok(st, lambda x: x["date"].startswith("2027-01")
                and _date.fromisoformat(x["date"]).weekday() == 1
                and x["time"] >= "14:00")
      and "diciembre" not in " ".join(r))
# Modificación: rango, antes de, a partir de, relativos.
for _txt, _pred, _name in (
        ("Quiero mover mi cita del 5 al 12 de enero "
         "por las mañanas",
         lambda x: "2027-01-05" <= x["date"] <= "2027-01-12"
         and x["time"] < "14:00", "rango"),
        ("Quiero mover mi cita antes de febrero por las tardes",
         lambda x: x["date"] < "2027-02-01"
         and x["time"] >= "14:00", "antes de febrero"),
        ("Quiero mover mi cita a partir del 12 de enero "
         "por las mañanas",
         lambda x: x["date"] >= "2027-01-12"
         and x["time"] < "14:00", "a partir del 12"),
        ("Quiero mover mi cita para mañana por la tarde",
         lambda x: x["date"] == "2026-12-29"
         and x["time"] >= "14:00", "manana"),
        ("Quiero mover mi cita para pasado mañana por la tarde",
         lambda x: x["date"] == "2026-12-30"
         and x["time"] >= "14:00", "pasado manana"),
        ("Quiero mover mi cita el mes que viene por las mañanas",
         lambda x: x["date"].startswith("2027-01")
         and x["time"] < "14:00", "mes que viene"),
        ("Quiero mover mi cita entre las 16 y las 18 en enero",
         lambda x: x["date"].startswith("2027-01")
         and "16:00" <= x["time"] <= "18:00", "ventana")):
    r, st = bot.generate_replies(
        _txt, dict(_st_v, greeted=True), sender="34613853023")
    check("mover temporal " + _name, _slots_ok(st, _pred))
# Modificación: hora exacta y corrección conservando mes.
r, st = bot.generate_replies(
    "Quiero mover mi cita en enero a las 17:00",
    dict(_st_v, greeted=True), sender="34613853024")
check("mover enero hora exacta 17",
      _slots_ok(st, lambda x: x["date"].startswith("2027-01")
                and x["time"] == "17:00"))
r, st = bot.generate_replies("Mejor a las 16:00", st,
                             sender="34613853024")
check("mover correccion hora conserva enero",
      _slots_ok(st, lambda x: x["date"].startswith("2027-01")
                and x["time"] == "16:00"))
# Modificación: corrección de mes conserva franja.
r, st = bot.generate_replies(
    "Quiero mover mi cita en enero por las tardes",
    dict(_st_v, greeted=True), sender="34613853025")
r, st = bot.generate_replies("Mejor febrero", st,
                             sender="34613853025")
check("mover correccion mes conserva tardes",
      _slots_ok(st, lambda x: x["date"].startswith("2027-02")
                and x["time"] >= "14:00"))
# Modificación semana siguiente + día + franja; EN.
r, st = bot.generate_replies(
    "Quiero mover mi cita a la semana siguiente",
    dict(_st_v, greeted=True), sender="34613853026")
r, st = bot.generate_replies("Jueves", st, sender="34613853026")
r, st = bot.generate_replies("Tardes", st, sender="34613853026")
check("mover semana siguiente jueves tardes",
      _slots_ok(st, lambda x: x["date"] == "2027-01-07"
                and x["time"] >= "14:00"))
r, st = bot.generate_replies(
    "I need to move my appointment to next Tuesday afternoon",
    dict(_st_v, greeted=True), sender="34613853027")
check("move next Tuesday afternoon EN",
      _slots_ok(st, lambda x: x["date"] == "2026-12-29"
                and x["time"] >= "14:00"))
# Modificación sin hueco: espera; instrucción explícita luego.
bot._docfav_day_slots = (
    lambda day: [] if day.month == 1 else _mock_slots_v(day))
r, st = bot.generate_replies(
    "Quiero mover mi cita para enero por las tardes",
    dict(_st_v, greeted=True), sender="34613853028")
check("mover sin hueco espera sin ampliar",
      "no hay huecos libres" in " ".join(r)
      and "febrero" not in " ".join(r)
      and not st.get("booking_slots")
      and st.get("stage") == "change_slots")
r, st = bot.generate_replies("Mejor febrero", st,
                             sender="34613853028")
check("mover tras espera correccion mes explicita",
      _slots_ok(st, lambda x: x["date"].startswith("2027-02")
                and x["time"] >= "14:00"))
bot._docfav_day_slots = _mock_slots_v
# Auditoría 28 dic: reinicio/recuperación (estado serializado a
# JSON como conversations.json y recargado), dos pacientes sin
# contaminación, corto ambiguo que no borra restricciones y
# Docfav caído en modificación conservando la cita original.
import json as _json
r, st = bot.generate_replies("Movercita.",
                             dict(_st_v, greeted=True),
                             sender="34613853029")
r, st = bot.generate_replies("Enero", st, sender="34613853029")
st = _json.loads(_json.dumps(st))
r, st = bot.generate_replies("Tardes", st, sender="34613853029")
check("temporal reinicio estado enero tardes",
      _slots_ok(st, lambda x: x["date"].startswith("2027-01")
                and x["time"] >= "14:00"))
r_a, st_a = _gen_t("Quiero una cita en enero por las tardes")
r_b, st_b = bot.generate_replies(
    "Quiero una cita en febrero por las mañanas",
    {"greeted": True, "history": ["x"]}, sender="34613853030")
r_a, st_a = _gen_t("Martes", st_a)
check("temporal dos pacientes sin contaminacion",
      _slots_ok(st_a, lambda x: x["date"].startswith("2027-01")
                and x["time"] >= "14:00")
      and _slots_ok(st_b, lambda x: x["date"].startswith("2027-02")
                    and x["time"] < "14:00"))
r, st = _gen_t("Quiero una cita en enero por las tardes")
r, st = _gen_t("Vale", st)
check("temporal corto ambiguo vale conserva enero tardes",
      _slots_ok(st, lambda x: x["date"].startswith("2027-01")
                and x["time"] >= "14:00"))
bot._docfav_day_slots = lambda day: None
r, st = bot.generate_replies(
    "Quiero mover mi cita para enero por las tardes",
    dict(_st_v, greeted=True), sender="34613853031")
check("mover docfav caido sin huecos cita original intacta",
      not st.get("booking_slots")
      and "diciembre" not in " ".join(r)
      and st.get("change_appointment", {}).get("date")
      == "2026-12-29")
bot._docfav_day_slots = _mock_slots_v

bot._madrid_now = _orig_now_v

# Caroline Monserrat Genoveba, 28 Dec 2026 20:22 Madrid: Meta
# delivered her Labios form lead twice with the SAME wamid, first
# as "unsupported" and 0.6 s later as text. The non-text pass
# marked the id as seen, so the text pass discarded the form as
# a duplicate and Alba never replied. Family: a non-text sighting
# never suppresses the text version; a text sighting suppresses
# a later non-text copy; true duplicates still dedupe.
import os as _os_dup
_saved_paused_dup = _os_dup.environ.get("BOT_PAUSED")
_os_dup.environ["BOT_PAUSED"] = "0"
_saved_pending_dup = list(bot._pending_approvals)
_saved_pending_file_dup = bot.PENDING_FILE
bot._pending_approvals[:] = []
bot.PENDING_FILE = "/tmp/test-pending-unsupported-dedupe.jsonl"
def _unsupported_delivery(num, msg_id):
    return {"entry": [{"changes": [{"field": "messages", "value": {
        "contacts": [{"wa_id": num, "profile": {"name": "Test"}}],
        "messages": [{"from": num, "id": msg_id,
                      "type": "unsupported",
                      "unsupported": {"type": "unknown"}}]}}]}]}
_form_txt = ("¡Hola! He completado el formulario y me gustaría "
             "recibir más información sobre vuestro negocio.\n\n"
             "Full name: Test Form\n"
             "¿Que zona te gustaría tratar mas específicamente?: "
             "Labios")
bot._process_delivery({"delivery": _unsupported_delivery(
    "34655555570", "wamid.form-dup-1")})
bot._process_delivery({"delivery": _delivery(
    "34655555570", _form_txt, "wamid.form-dup-1")})
check("unsupported previo no suprime texto formulario mismo id",
      (bot._pending_batches.get("34655555570") or {}).get("texts")
      == [_form_txt])
bot._process_delivery({"delivery": _delivery(
    "34655555570", _form_txt, "wamid.form-dup-1")})
check("texto duplicado mismo id no se reprocesa",
      (bot._pending_batches.get("34655555570") or {}).get("texts")
      == [_form_txt])
_n_dup = len(bot._pending_approvals)
bot._process_delivery({"delivery": _delivery(
    "34655555571", "Hola, quiero información de labios",
    "wamid.form-dup-2")})
_entry_dup = {"delivery": _unsupported_delivery(
    "34655555571", "wamid.form-dup-2")}
bot._process_delivery(_entry_dup)
check("unsupported tras texto mismo id no deriva no-texto",
      len(bot._pending_approvals) == _n_dup
      and not _entry_dup.get("replies"))
_mixed = _delivery("34655555572", _form_txt, "wamid.form-dup-3")
_mixed["entry"][0]["changes"][0]["value"]["messages"].insert(
    0, {"from": "34655555572", "id": "wamid.form-dup-3",
        "type": "unsupported", "unsupported": {"type": "unknown"}})
bot._process_delivery({"delivery": _mixed})
check("unsupported y texto mismo id en una entrega: responde texto",
      (bot._pending_batches.get("34655555572") or {}).get("texts")
      == [_form_txt]
      and len(bot._pending_approvals) == _n_dup)
_n_dup = len(bot._pending_approvals)
bot._process_delivery({"delivery": _unsupported_delivery(
    "34655555573", "wamid.form-dup-4")})
bot._process_delivery({"delivery": _unsupported_delivery(
    "34655555573", "wamid.form-dup-4")})
check("unsupported solo duplicado deriva una sola vez",
      len(bot._pending_approvals) == _n_dup + 1)
for _num_dup in ("34655555570", "34655555571", "34655555572"):
    _b_dup = bot._pending_batches.pop(_num_dup, None)
    if _b_dup and _b_dup.get("timer"):
        _b_dup["timer"].cancel()
bot._save_pending_batches()
bot._pending_approvals[:] = _saved_pending_dup
bot.PENDING_FILE = _saved_pending_file_dup
if _saved_paused_dup is None:
    _os_dup.environ.pop("BOT_PAUSED", None)
else:
    _os_dup.environ["BOT_PAUSED"] = _saved_paused_dup

# Cristina Sottovia +34616481376, 29 dic 2026: formulario rostro
# completo, alguna vez, en 1 o 2 semanas -> Alba orienta
# mananas/tardes -> "Me da igual" -> Alba prometio "te busco
# opciones tanto de manana como de tarde dentro de las
# proximas 1 o 2 semanas" sin dar ninguna opcion real. Causa:
# la pregunta de orientacion dejaba la conversacion fuera de
# la maquina de reserva y el "me da igual" pelado no era
# sin-preferencia reconocido. Familia: toda respuesta a la
# orientacion (franja, sin preferencia/dependiendo, periodo,
# dia, lo antes posible) ofrece huecos reales Docfav en el
# mismo mensaje, dentro del plazo del formulario; pregunta de
# informacion o postergacion no se fuerzan a cita; promesa de
# buscar opciones sin opciones nunca sale del validador.
def _mock_slots_cristina(day):
    _base = datetime(day.year, day.month, day.day, 9, 30,
                     tzinfo=timezone.utc)
    return [{"from_utc": (_base + timedelta(
        minutes=15 * i)).isoformat(), "available": True}
        for i in range(41)]
_saved_slots_cristina = bot._docfav_day_slots
bot._docfav_day_slots = _mock_slots_cristina
_FORM_CRISTINA = (
    "¡Hola! Completé el formulario y me gustaría obtener más "
    "información sobre el negocio.\n\n"
    "Phone number: +34616481376\nFull name: Cristina Sottovia\n"
    "Estamos en Barcelona ¿Vives cerca o puedes acercarte sin "
    "problemas a nuestro centro?: Sí, estoy cerca\n"
    "¿Te has realizado algún tratamiento de medicina estética "
    "anteriormente?: Si, alguna vez\n"
    "¿Cuándo te gustaría hacerte el tratamiento?: En 1 o 2 "
    "semanas\n"
    "¿Que zona te gustaría tratar mas específicamente?: "
    "Rostro completo")
def _cristina_state():
    _r, _st = bot.generate_replies(
        _FORM_CRISTINA, {}, sender="34616481376")
    _r = bot._validate_replies(
        _r, _FORM_CRISTINA, _st, sender="34616481376")
    return _r, _st
_r, _st = _cristina_state()
check("Cristina formulario orienta mananas tardes",
      "mañanas o por las tardes" in _join(_r))
_r, _st = bot.generate_replies("Me da igual", _st,
                               sender="34616481376")
_r = bot._validate_replies(_r, "Me da igual", _st,
                           sender="34616481376")
check("Cristina me da igual ofrece huecos reales sin promesa",
      "te busco opciones" not in _join(_r)
      and "tengo hueco" in _join(_r)
      and "10:30" in _join(_r)
      and "próximas dos semanas" in _join(_r)
      and _st.get("stage") == "slots"
      and bool(_st.get("booking_slots")))
_r, _st = bot.generate_replies(
    "No es para el presupuesto la cita ?", _st,
    sender="34616481376")
_r = bot._validate_replies(
    _r, "No es para el presupuesto la cita ?", _st,
    sender="34616481376")
check("Cristina presupuesto cita responde y retoma huecos",
      "valoración" in _join(_r) and "gratuita" in _join(_r)
      and "presupuesto" in _join(_r)
      and "cuál te viene mejor" in _join(_r))
for _ans in ("Por las tardes", "Por las mañanas",
             "Dependiendo del día", "Me es indiferente",
             "Cualquiera de las dos", "Either is fine",
             "En enero", "Lo antes posible"):
    _r0, _st0 = _cristina_state()
    _r, _st = bot.generate_replies(_ans, _st0,
                                   sender="34616481376")
    _r = bot._validate_replies(_r, _ans, _st,
                               sender="34616481376")
    check("orientacion respuesta ofrece huecos: " + _ans,
          "te busco opciones" not in _join(_r)
          and "tengo hueco" in _join(_r)
          and bool(_st.get("booking_slots")))
_r0, _st0 = _cristina_state()
check("orientacion pregunta info no fuerza cita",
      bot._orientation_answer_reply(
          bot._norm("¿Duele el tratamiento?"), _st0,
          "¿Duele el tratamiento?", "34616481376", []) is None)
check("orientacion postergar no fuerza cita",
      bot._orientation_answer_reply(
          bot._norm("Me da igual, lo pienso y te aviso"), _st0,
          "Me da igual, lo pienso y te aviso",
          "34616481376", []) is None)
_st1 = dict(_st0)
_out = bot._validate_replies(
    ["Sin problema, entonces te busco opciones tanto de "
     "mañana como de tarde dentro de las próximas 1 o 2 "
     "semanas, que es cuando te gustaría hacértelo."],
    "Me da igual", _st1, sender="34616481376")
check("validador promesa opciones se cumple con huecos reales",
      "te busco opciones" not in _join(_out)
      and "tengo hueco" in _join(_out)
      and bool(_st1.get("booking_slots")))
bot._docfav_day_slots = _saved_slots_cristina


# Leila Bas, 29 Dec 2026: precio conocido + servicio desconocido en
# el mismo mensaje. Alba derivo todo al doctor y nunca respondio el
# precio de Labios (290 EUR) que pidio explicitamente. Derivar la
# parte sin respuesta nunca pierde la parte respondible.
_LEILA = ("Labios acido hialurónico precio de colocación de un "
          "vial. Y si hacen hifu facial rejuvecimiento precio?")
_orig_claude_call_leila = bot._claude_call
try:
    # Modelo devuelve UNKNOWN solo: rescate determinista del precio
    bot._claude_call = lambda system, user: (
        "UNKNOWN: ¿Hacéis HIFU facial de rejuvenecimiento y qué "
        "precio tiene?")
    r, st, engine = bot.generate_replies_claude(
        _LEILA, {"greeted": True, "history": ["x"]},
        sender="34696306761")
    r = bot._validate_replies(r, _LEILA, st, sender="34696306761")
    check("Leila UNKNOWN solo responde precio labios y deriva HIFU",
          engine == "claude-unknown"
          and "290" in _join(r)
          and "confirmártelo con el doctor" in _join(r)
          and _join(r).index("290")
          < _join(r).index("confirmártelo con el doctor"))
    # Modelo responde lo conocido + segmento UNKNOWN: se conserva
    bot._claude_call = lambda system, user: (
        "El tratamiento de labios tiene un valor de 290€."
        "\n---MSG---\nUNKNOWN: ¿Hacéis HIFU facial?")
    r, st, engine = bot.generate_replies_claude(
        _LEILA, {"greeted": True, "history": ["x"]},
        sender="34696306761")
    check("Leila parcial conserva respuesta y derivacion sin duplicar",
          engine == "claude-unknown"
          and _join(r).count("290") == 1
          and "confirmártelo con el doctor" in _join(r))
    # UNKNOWN primero, respuesta despues: orden conservado
    _msgs, _unk = bot._claude_parse(
        "UNKNOWN: ¿Hacéis HIFU facial?\n---MSG---\n"
        "El tratamiento de labios tiene un valor de 290€.")
    check("UNKNOWN primero conserva orden y respuesta",
          _unk == "¿Hacéis HIFU facial?"
          and _msgs[0] == bot.HOLDING_REPLY
          and "290" in _msgs[1])
    # Desconocido sin precio conocido: solo derivacion, sin inventar
    bot._claude_call = lambda system, user: (
        "UNKNOWN: ¿hacen injerto capilar?")
    r, st, engine = bot.generate_replies_claude(
        "¿Hacen injerto capilar?",
        {"greeted": True, "history": ["x"]}, sender="34696306761")
    check("desconocido solo deriva sin precio inventado",
          engine == "claude-unknown" and len(r) == 1
          and "confirmártelo con el doctor" in r[0]
          and "290" not in r[0])
    # Variante: otro precio conocido + desconocido
    bot._claude_call = lambda system, user: (
        "UNKNOWN: ¿hacen radiofrecuencia corporal?")
    _bx_msg = ("¿Cuánto cuesta el bruxismo? ¿Y hacen "
               "radiofrecuencia corporal?")
    r, st, engine = bot.generate_replies_claude(
        _bx_msg, {"greeted": True, "history": ["x"]},
        sender="34696306761")
    check("bruxismo precio conocido no se pierde al derivar",
          "320" in _join(r)
          and "confirmártelo con el doctor" in _join(r))
    # Botox sin zona + desconocido: zona primero, sin lista de precios
    bot._claude_call = lambda system, user: (
        "UNKNOWN: ¿hacen hilos tensores?")
    _botox_msg = "¿Cuánto cuesta el Botox? ¿Y hacen hilos tensores?"
    r, st, engine = bot.generate_replies_claude(
        _botox_msg, {"greeted": True, "history": ["x"]},
        sender="34696306761")
    check("botox zona primero al derivar desconocido",
          "zona" in _join(r).lower()
          and "confirmártelo con el doctor" in _join(r))
finally:
    bot._claude_call = _orig_claude_call_leila
check("prompt UNKNOWN parcial no pierde lo respondible",
      "derivar lo " in bot._claude_system_prompt({}, _LEILA)
      and "nunca pierde lo respondible"
      in bot._claude_system_prompt({}, _LEILA))


# Mireia Pando, 29 Dec 2026 10:59 Madrid: "geniaaal!" pelado, con
# cita ya agendada, recibio re-presentacion + derivacion al doctor
# para "revisar y confirmar" algo que nunca pregunto. Cierre
# pelado = acuse breve determinista en ambos motores, sin
# presentarse, sin derivar, sin escalar/cerrar el bot, tenga o
# no cita. Variantes alargadas/signos/emoji y ES/EN; negativos:
# con pregunta o pedido no es cierre, y en etapa de reserva
# "vale/perfecto" sigue respondiendo la pregunta pendiente.
_MIREIA_ST = {"patient_name": "Mireia", "is_patient": True,
              "next_date": "2027-01-05", "next_time": "14:00",
              "history": ["x"]}
for _m in ["geniaaal!", "genial!", "¡Genial!", "perfecto!",
           "perfectooo", "vale", "ok!", "gracias!!",
           "muchas graciasss", "buenísimo", "qué bueno!",
           "me encanta", "de acuerdo", "listo, gracias",
           "great!", "perfect!", "thanks!!", "sounds good"]:
    _r, _st = bot.generate_replies(_m, dict(_MIREIA_ST),
                                   sender=None)
    check("cierre pelado script " + _m,
          len(_r) == 1 and "Alba" not in _r[0]
          and "doctor" not in _r[0].lower()
          and _st.get("stage") == "done"
          and not _st.get("takeover_until"))
_orig_claude_cierre = bot._claude_call
try:
    bot._claude_call = lambda system, user: (
        "Hola Mireia. Un gusto, soy Alba, la asistente del doctor.")
    for _m in ["geniaaal!", "perfecto!", "vale", "gracias!!"]:
        _r, _st, _eng = bot.generate_replies_claude(
            _m, dict(_MIREIA_ST), sender=None)
        check("cierre pelado claude con cita " + _m,
              len(_r) == 1 and "Alba" not in _r[0]
              and "doctor" not in _r[0].lower()
              and _st.get("stage") == "done"
              and not _st.get("takeover_until"))
    # Paciente con cita que SI pregunta: Brenda intacta, deriva.
    _q = "¿Tengo que llevar algo el día de la cita?"
    _r, _st, _eng = bot.generate_replies_claude(
        _q, dict(_MIREIA_ST, greeted=True), sender=None)
    check("con cita y pregunta sigue derivando",
          "le paso la conversación al doctor" in _join(_r))
finally:
    bot._claude_call = _orig_claude_cierre
check("cierre con pregunta no es acuse",
      bot._pure_closing_ack_reply(
          bot._norm("genial, ¿cuánto cuesta?"), {},
          "genial, ¿cuánto cuesta?") is None)
check("cierre con pedido no es acuse",
      bot._pure_closing_ack_reply(
          bot._norm("genial, quiero una cita"), {},
          "genial, quiero una cita") is None)
for _stage in ["part", "slots", "name", "asked"]:
    check("vale en etapa " + _stage + " no secuestrado",
          bot._pure_closing_ack_reply(
              "vale", {"stage": _stage}, "vale") is None)
check("prompt cierre pelado sin derivar",
      "cierre pelado sin pregunta" in bot._claude_system_prompt(
          {}, "geniaaal!"))

# Valeria +34627114070, 29 Dec 2026 14:20 Madrid: ofrecidos
# martes 5 enero 11:00 / jueves 7 19:00 / viernes 8 16:30,
# respondio "Martes 5 de Enero a las 11:00am es perfecto" y Alba
# re-ofrecio ese mismo hueco preguntando "¿Cuál te viene mejor?"
# (la palabra del mes convirtio la eleccion en busqueda nueva).
# Agustin: "Que no puede volver a suceder" + auditoria de
# errores similares en todo el bot. Eleccion ya dada cierra y
# avanza en todas sus variantes, nunca re-ofrece ni repregunta.
def _mock_slots_valeria(day):
    base = datetime(day.year, day.month, day.day, 9, 30,
                    tzinfo=timezone.utc)
    return [{"from_utc": (base + timedelta(minutes=15 * i)).isoformat(),
             "available": True} for i in range(38)]
bot._docfav_day_slots = _mock_slots_valeria
bot._docfav_is_start_free = lambda d, t, dur=30: True
_VAL_SLOTS = [{"date": "2027-01-05", "time": "11:00"},
              {"date": "2027-01-07", "time": "19:00"},
              {"date": "2027-01-08", "time": "16:30"}]
_VAL_ST = {"stage": "slots", "topic": "reserva", "greeted": True,
           "booking_slots": _VAL_SLOTS, "booking_date": "2027-01-05",
           "history": ["x"]}
import copy as _copy
for _m, _d, _t in [
        ("Martes 5 de Enero a las 11:00am es perfecto",
         "2027-01-05", "11:00"),
        ("5 de enero a las 11:00", "2027-01-05", "11:00"),
        ("jueves 7 de enero a las 19:00", "2027-01-07", "19:00"),
        ("el martes", "2027-01-05", "11:00"),
        ("el jueves", "2027-01-07", "19:00"),
        ("la última", "2027-01-08", "16:30"),
        ("el último", "2027-01-08", "16:30"),
        ("la primera", "2027-01-05", "11:00"),
        ("11am", "2027-01-05", "11:00"),
        ("7pm", "2027-01-07", "19:00"),
        ("el de las 11", "2027-01-05", "11:00"),
        ("el 5", "2027-01-05", "11:00"),
        ("5 de enero", "2027-01-05", "11:00"),
        ("11:00", "2027-01-05", "11:00"),
        ("El martes 5 a las 11", "2027-01-05", "11:00")]:
    _r, _st = bot.generate_replies(_m, _copy.deepcopy(_VAL_ST),
                                   sender=None)
    check("valeria eleccion cierra " + _m,
          _st.get("stage") == "name"
          and _st.get("booking_date") == _d
          and _st.get("booking_time") == _t
          and "¿Cuál te viene mejor?" not in _join(_r))
# Precio + eleccion: responde precio Y avanza, no re-ofrece.
_r, _st = bot.generate_replies(
    "el martes 5 de enero a las 11 cuánto cuesta?",
    _copy.deepcopy(_VAL_ST), sender=None)
check("valeria precio+eleccion",
      _st.get("stage") == "name" and "30 euros" in _join(_r)
      and "¿Cuál te viene mejor?" not in _join(_r))
# Un solo hueco ofrecido: aceptacion pelada cierra.
for _m in ["ese", "perfecto", "sí", "vale", "me viene bien"]:
    _r, _st = bot.generate_replies(
        _m, dict(_VAL_ST, booking_slots=[_VAL_SLOTS[0]]),
        sender=None)
    check("aceptacion hueco unico " + _m,
          _st.get("stage") == "name"
          and _st.get("booking_time") == "11:00")
# Periodo nuevo no es eleccion: se busca, no se cierra el ofrecido.
_r, _st = bot.generate_replies("mejor en febrero",
                               _copy.deepcopy(_VAL_ST), sender=None)
check("periodo nuevo no cierra ofrecido",
      _st.get("stage") == "slots"
      and _st.get("booking_date", "").startswith("2027-02"))
# Dia+hora directo en etapa franja/dia: avanza, no re-ofrece uno.
for _stage in ["part", "day"]:
    _r, _st = bot.generate_replies(
        "el martes 5 de enero a las 11:00",
        {"stage": _stage, "topic": "reserva", "greeted": True,
         "part_asked": True, "history": ["x"]}, sender=None)
    check("dia+hora directo " + _stage,
          _st.get("stage") == "name"
          and _st.get("booking_time") == "11:00")
# Franja en sus palabras: temprano / despues del trabajo / evenings.
for _m, _part in [("temprano", "mañana"),
                  ("a primera hora", "mañana"),
                  ("después del trabajo", "tarde"),
                  ("al salir del trabajo", "tarde"),
                  ("evenings", "tarde")]:
    check("franja " + _m, bot._part_of_day(bot._norm(_m)) == _part)
    _r, _st = bot.generate_replies(
        _m, {"stage": "part", "topic": "reserva", "greeted": True,
             "part_asked": True, "history": ["x"]}, sender=None)
    check("franja ofrece en franja " + _m,
          _st.get("stage") == "slots" and bool(_st.get("booking_slots"))
          and all((s["time"] < "14:00") == (_part == "mañana")
                  for s in _st["booking_slots"]))
# Nombre partido en dos mensajes + telefono pegado.
_st = {"stage": "name", "topic": "reserva", "greeted": True,
       "booking_date": "2027-01-05", "booking_time": "11:00",
       "history": ["x"]}
_r, _st = bot.generate_replies("Valeria", _st, sender=None)
_r, _st = bot.generate_replies("Dávila", _st, sender=None)
check("nombre partido se combina",
      _st.get("booking_fullname") == "Valeria Dávila")
# Zona "todo" y resultado "que se noten" no repreguntan.
check("botox todo es 3 zonas",
      bot._zone_count(bot._norm("todo")) == 3)
_r, _st = bot.generate_replies(
    "todo", {"stage": "asked", "topic": "botox", "greeted": True,
             "history": ["x"]}, sender=None)
check("botox todo informa", "¿En qué zona" not in _join(_r))
_r, _st = bot.generate_replies(
    "que se noten un poco",
    {"stage": "asked", "topic": "labios", "greeted": True,
     "history": ["x"]}, sender=None)
check("labios que se noten informa",
      "¿Qué resultado buscas" not in _join(_r))
# Periodos relativos y parte del mes.
for _m in ["en dos semanas", "en una semana", "en 10 días",
           "dentro de un mes", "a finales de enero",
           "a principios de enero", "mediados de enero"]:
    check("periodo " + _m,
          bot._period_constraint(bot._norm(_m)) is not None)
# Precio variante "vale cuánto".
_r, _st = bot.generate_replies("vale cuánto el botox en frente?",
                               {"history": ["x"]}, sender=None)
check("precio vale cuanto", "270" in _join(_r))
# Mover/cancelar en sus palabras + negacion no actua.
_CITA_ST = {"patient_name": "Ana", "is_patient": True,
            "client_id": "cli-1", "patient_checked": True,
            "next_appointment": {"id": "appt-1",
                                 "date": "2026-12-30",
                                 "time": "17:00", "duration": 30,
                                 "client_id": "cli-1",
                                 "service_id": "svc-1",
                                 "service": "valoración"},
            "greeted": True, "next_date": "2026-12-30",
            "next_time": "17:00", "history": ["x"],
            "change_appointment": {
                "id": "appt-1", "date": "2026-12-30",
                "time": "17:00", "duration": 30,
                "client_id": "cli-1", "service_id": "svc-1",
                "service": "valoración"}}
for _m in ["se puede pasar para otro día?", "me la mueves a enero?"]:
    _r, _st = bot.generate_replies(_m, _copy.deepcopy(_CITA_ST),
                                   sender=None)
    check("mover frase " + _m,
          _st.get("stage") in ("change_part", "change_slots"))
check("confirmo con vale gracias silencio",
      bot.generate_replies("vale, confirmo gracias", {},
                           sender=None)[0] == [])
check("te confirmo manana no es confirmo",
      bot._reminder_reply_action(
          bot._norm("te confirmo mañana")) is None)
# change_part sin preferencia ofrece mixto, no repregunta franja.
_r, _st = bot.generate_replies(
    "me da igual",
    dict(_CITA_ST, stage="change_part"), sender=None)
check("mover me da igual ofrece huecos",
      _st.get("stage") == "change_slots"
      and bool(_st.get("booking_slots")))



# Delmi Verdú, 30 Dec 2026: formulario frente y entrecejo,
# primera vez, en 1 mes. Alba reconoció la zona y la repreguntó
# ("¿En qué zona te gustaría trabajar el Botox?") porque la zona
# del formulario nunca pasaba a state["zones"]. Familia: zona
# Botox ya dada en formulario (ES/EN, una o varias) se reconoce,
# se explica sin precio y se orienta; sin zona sí se pregunta.
def _form_botox(zone, when="En 1 mes"):
    return ("¡Hola! He completado el formulario y me gustaría "
            "recibir más información sobre vuestro negocio.\n\n"
            "Estamos en Barcelona ¿Vives cerca o puedes acercarte "
            "sin problemas a nuestro centro?: Sí, estoy cerca\n"
            "¿Te has realizado algún tratamiento de medicina "
            "estética anteriormente?: No, jamás\n"
            "¿Cuándo te gustaría hacerte el tratamiento?: "
            + when + "\n"
            "¿Que zona te gustaría tratar mas específicamente?: "
            + zone + "\n"
            "Phone number: +34678441334\n"
            "Full name: Delmi Verdú")
_r, _st = bot.generate_replies(
    _form_botox("Frente y entrecejo"), {}, sender=None)
check("Delmi formulario no repregunta zona",
      "¿En qué zona te gustaría trabajar el Botox?" not in _join(_r)
      and "frente y entrecejo" in _join(_r)
      and "toxina botulínica" in _join(_r)
      and "270" not in _join(_r)
      and "mañanas o por las tardes" in _join(_r)
      and _st.get("zones") == ["frente", "entrecejo"])
for _z, _exp in [("Patas de gallo", ["patas de gallo"]),
                 ("Frente", ["frente"]),
                 ("Entrecejo", ["entrecejo"]),
                 ("Frente, entrecejo y patas de gallo",
                  ["frente", "entrecejo", "patas de gallo"])]:
    _r, _st = bot.generate_replies(_form_botox(_z), {}, sender=None)
    check("formulario botox zona conocida " + _z,
          "¿En qué zona" not in _join(_r)
          and _st.get("zones") == _exp)
_r, _st = bot.generate_replies(_form_botox("Botox"), {}, sender=None)
check("formulario botox sin zona si pregunta",
      "¿En qué zona te gustaría trabajar el Botox?" in _join(_r))
_FORM_BOTOX_EN = (
    "Hi! I have completed the form and I would like more "
    "information.\nFull name: Jo\n"
    "Previous treatment?: No, never\n"
    "When would you like to do the treatment?: In 1 month\n"
    "Which area would you like to treat?: "
    "Forehead and frown lines")
_r, _st = bot.generate_replies(_FORM_BOTOX_EN, {}, sender=None)
check("formulario botox EN zona conocida",
      "Which area would you like to treat with Botox?"
      not in _join(_r)
      and "What would you most like to improve?" not in _join(_r)
      and "Botulinum toxin" in _join(_r)
      and _st.get("zones") == ["frente", "entrecejo"])
# La zona del formulario sobrevive en el seguimiento: precio
# sin repreguntar zona.
_r, _st = bot.generate_replies(
    _form_botox("Frente y entrecejo"), {}, sender=None)
_r2, _st2 = bot.generate_replies(
    "¿Cuánto cuesta?", _st, sender=None)
check("Delmi precio seguimiento sin repregunta",
      "270" in _join(_r2) and "¿En qué zona" not in _join(_r2))


# Bea Ivanow, 30 Dec 2026: formulario zona "Contorno de ojos",
# primera vez, lo antes posible + "No labios / Lo que me
# aconseje Dr!" + "Dia y hora para que Bea y hablamos YA" en el
# mismo lote. Alba pregunto el resultado de labios: el "me
# gustaria" del formulario armo la asercion y el tema negado
# "labios" se volvio el tema; el pedido de dia y hora se ignoro.
# Familia: tema negado nunca crea interes (y borra el previo),
# "dia y hora" es reserva con huecos reales en el mismo mensaje.
_FORM_BEA = (
    "¡Hola! He completado el formulario y me gustaría recibir "
    "más información sobre vuestro negocio.\n\n"
    "Phone number: +34620564246\nFull name: Bea Ivanow\n"
    "Estamos en Barcelona ¿Vives cerca o puedes acercarte sin "
    "problemas a nuestro centro?: Sí, estoy cerca\n"
    "¿Te has realizado algún tratamiento de medicina estética "
    "anteriormente?: No, jamás\n"
    "¿Cuándo te gustaría hacerte el tratamiento?: "
    "Lo antes posible\n"
    "¿Que zona te gustaría tratar mas específicamente?: "
    "Contorno de ojos")
_r, _st = bot.generate_replies(
    _FORM_BEA + "\nNo labios\nLo que me aconseje Dr!\n"
    "Dia y hora para que Bea y hablamos \nYA", {}, sender=None)
check("Bea no labios dia y hora ofrece huecos",
      "labios: hidratación" not in _join(_r)
      and "tengo hueco" in _join(_r)
      and bool(_st.get("booking_slots"))
      and (_st.get("known_facts") or {}).get("zone_text")
      == "Contorno de ojos"
      and "labios" not in (
          (_st.get("known_facts") or {}).get("topics") or []))
_r, _st = bot.generate_replies(_FORM_BEA, {}, sender=None)
check("Bea formulario solo eco zona sin labios",
      "contorno de ojos" in _join(_r)
      and "labios" not in _join(_r))
for _m, _exp in [("No labios, quiero ojeras", ["Ojeras"]),
                 ("no quiero botox, quiero labios", ["labios"]),
                 ("quiero labios, no me lo hice nunca", ["labios"]),
                 ("not lips, under eyes please", ["Ojeras"]),
                 ("labios no", [])]:
    check("tema negado no crea interes: " + _m,
          bot._detect_topics(bot._norm(_m)) == _exp)
check("dia y hora es disponibilidad",
      bot._availability_question(
          bot._norm("¿Qué día y hora tenéis?"))
      and bot._availability_question(
          bot._norm("What day and time do you have?")))
_out = bot._validate_replies(
    ["¿Qué resultado te gustaría conseguir en los labios: "
     "hidratación, altura o volumen?"],
    "No labios, contorno de ojos", {})
check("validador sin resultado labios negado",
      "hidratación" not in _join(_out))


# Azucena +34680754547, 31 Dec 2026 10:01 Madrid: ofrecidos
# martes 5 ene 12:30 / jueves 7 19:00 / viernes 8 16:30 para
# labios y bruxismo, respondio "A primera hora no tienes ningun
# hueco ningun dia? O medio dia? Viernes si fuese antes
# perfecto" y Alba reservo y confirmo el martes 12:30 (la
# palabra "primera" de "a primera hora" se leyo como el ordinal
# "la primera"; "viernes... perfecto" habria cerrado el viernes
# tambien). Familia: pedir otro horario (mas temprano/tarde,
# primera hora, medio dia, condicional, cota "antes de las")
# nunca es elegir un hueco ofrecido; un ordinal solo cierra si
# refiere a una opcion ("la primera"), nunca "primera vez",
# "la ultima vez", "segunda sesion" ni "first thing"; la
# busqueda alternativa responde con huecos reales en el mismo
# mensaje, sin re-ofrecer los mismos ni devolver la pregunta.
bot._docfav_day_slots = _mock_slots_valeria
bot._docfav_is_start_free = lambda d, t, dur=30: True
_AZU_SLOTS = [{"date": "2027-01-05", "time": "12:30"},
              {"date": "2027-01-07", "time": "19:00"},
              {"date": "2027-01-08", "time": "16:30"}]
_AZU_ST = {"stage": "slots", "topic": "reserva", "greeted": True,
           "booking_slots": _AZU_SLOTS,
           "booking_date": "2027-01-05", "history": ["x"]}
_r, _st = bot.generate_replies(
    "A primera hora no tienes ningún hueco ningún día? O medio "
    "día? Viernes si fuese antes perfecto",
    _copy.deepcopy(_AZU_ST), sender=None)
check("Azucena primera hora no reserva, busca manana",
      _st.get("stage") == "slots"
      and not _st.get("booking_time")
      and bool(_st.get("booking_slots"))
      and all(s["time"] < "14:00" for s in _st["booking_slots"])
      and "tengo hueco" in _join(_r)
      and "Tu cita es" not in _join(_r)
      and "te lo apunto" not in _join(_r))
for _m in ["a primera hora", "es mi primera vez",
           "la última vez me lo hice hace un año",
           "segunda sesión sería",
           "first thing in the morning, any slot?",
           "¿la primera qué día es?",
           "antes de las 16:30 no tienes nada?",
           "si fuese antes, perfecto",
           "medio día no tienes nada?",
           "¿tienes algo más temprano?"]:
    _r, _st = bot.generate_replies(
        _m, _copy.deepcopy(_AZU_ST), sender=None)
    check("Azucena variante no reserva: " + _m,
          _st.get("stage") == "slots"
          and not _st.get("booking_time")
          and "te lo apunto" not in _join(_r))
_r, _st = bot.generate_replies(
    "el viernes si fuese antes perfecto",
    _copy.deepcopy(_AZU_ST), sender=None)
check("Azucena viernes antes busca ese viernes",
      _st.get("stage") == "slots"
      and not _st.get("booking_time")
      and bool(_st.get("booking_slots"))
      and all(s["date"] == "2027-01-08" and s["time"] < "16:30"
              for s in _st["booking_slots"]))
_r, _st = bot.generate_replies(
    "anything later?", _copy.deepcopy(_AZU_ST), sender=None)
check("Azucena later busca tarde",
      _st.get("stage") == "slots"
      and not _st.get("booking_time")
      and bool(_st.get("booking_slots"))
      and all(s["time"] >= "14:00" for s in _st["booking_slots"]))
for _m, _d, _t in [("la primera", "2027-01-05", "12:30"),
                   ("primera", "2027-01-05", "12:30"),
                   ("la última", "2027-01-08", "16:30"),
                   ("the first one", "2027-01-05", "12:30"),
                   ("la primera no, la segunda sí",
                    "2027-01-07", "19:00"),
                   ("quiero la primera", "2027-01-05", "12:30")]:
    _r, _st = bot.generate_replies(
        _m, _copy.deepcopy(_AZU_ST), sender=None)
    check("Azucena ordinal real cierra: " + _m,
          _st.get("stage") == "name"
          and _st.get("booking_date") == _d
          and _st.get("booking_time") == _t)
check("Azucena eleccion unidad no es eleccion",
      bot._offered_slot_choice(
          bot._norm("a primera hora no tienes ningun hueco?"),
          "a primera hora", _AZU_SLOTS) is None
      and bot._offered_slot_choice(
          bot._norm("la primera"), "la primera",
          _AZU_SLOTS) == ("slot", _AZU_SLOTS[0]))
check("Azucena medio dia es manana",
      bot._part_of_day(bot._norm("medio día")) == "mañana"
      and bot._availability_question(
          bot._norm("no tienes ningún hueco?")))



# --- Puerta semántica oración completa (Agustin, 31 Dec 2026) ---
# "No tiene que detectar solamente una palabra, tiene que leer la
# oración completa, interpretarla y luego entenderla" + memoria
# de toda la conversación, jamás repreguntar lo ya respondido.
# Paráfrasis NO literales: ninguna frase de estas está en una
# lista de keywords; manda el sentido de la oración entera.
_SEM_ST = {"stage": "slots", "topic": "reserva", "greeted": True,
           "booking_slots": [
               {"date": "2027-01-05", "time": "12:30"},
               {"date": "2027-01-07", "time": "19:00"},
               {"date": "2027-01-08", "time": "16:30"}],
           "booking_date": "2027-01-05",
           "history": [
               {"role": "patient",
                "text": "Hola, quiero labios, busco volumen"},
               {"role": "bot",
                "text": "Tengo hueco el martes 5 a las 12:30, el "
                        "jueves 7 a las 19:00 y el viernes 8 a "
                        "las 16:30. ¿Cuál te viene mejor?"}]}
# Contrapropuesta/duda/pregunta en sus palabras: nunca agenda.
for _m in [
        "Uy, a esas horas estoy trabajando, ¿cuando abra la "
        "clínica no queda nada?",
        "El martes me viene fatal por el trabajo, ¿algo al "
        "salir?",
        "¿La primera qué día era?",
        "No sé si la primera me encaja, lo tengo que mirar",
        "Es mi primera vez, ¿la segunda cuánto dura?",
        "Friday would be lovely if it were in the morning",
        "None of those fit my shifts, anything at lunchtime?",
        "La última vez me lo hice en otro sitio, ¿tenéis algo "
        "antes del viernes?"]:
    _r, _st = bot.generate_replies(_m, _copy.deepcopy(_SEM_ST),
                                   sender=None)
    check("semantica no agenda: " + _m[:42],
          _st.get("stage") == "slots"
          and not _st.get("booking_time")
          and "te lo apunto" not in _join(_r))
# Elección inequívoca en sus palabras: cierra ese hueco.
for _m, _t in [
        ("La primera no, la segunda sí", "19:00"),
        ("Me quedo con el del jueves", "19:00"),
        ("El martes a las 12:30 me encaja perfecto", "12:30"),
        ("The last one works for me", "16:30")]:
    _r, _st = bot.generate_replies(_m, _copy.deepcopy(_SEM_ST),
                                   sender=None)
    check("semantica eleccion cierra: " + _m[:42],
          _st.get("stage") == "name"
          and _st.get("booking_time") == _t)
# Etapa nombre: una oración que cambia el hueco no es un nombre.
_r, _st = bot.generate_replies(
    "Mejor cuando abra, esos horarios me quedan fatal",
    dict(_SEM_ST, stage="name", booking_time="12:30"),
    sender=None)
check("semantica nombre contrapropuesta no agenda",
      _st.get("stage") == "slots"
      and not _st.get("booking_fullname"))
# Mover/cancelar: condicional o pregunta de consecuencias no
# ejecuta nada; la orden clara sí entra al flujo.
check("semantica si cancelo pregunta no cancela",
      bot._semantic_gate(
          {}, "Si cancelo, ¿pierdo la seña?",
          kind="change_order", offered=[])["intent"] == "question")
check("semantica no quiero cancelar no cancela",
      bot._semantic_gate(
          {}, "No quiero cancelar, solo saber si puedo moverla",
          kind="change_order", offered=[])["intent"] != "cancel_order")
check("semantica orden cancelar clara",
      bot._semantic_gate(
          {}, "Quiero cancelar la cita",
          kind="change_order", offered=[])["intent"] == "cancel_order")
# Modelo: lee conversación entera y su JSON manda junto a la
# oración; desacuerdo o fallo = fail-closed, nunca agenda.
_orig_sem_call = bot._claude_call
_orig_sem_enabled = bot._claude_enabled
bot._claude_enabled = lambda: True
bot._SEMANTIC_CACHE.clear()
bot._claude_call = lambda system, user: (
    '{"intent": "counterproposal", "slot_index": null, '
    '"part": "mañana", "secondary_question": null, '
    '"confidence": 0.95}')
_r, _st = bot.generate_replies(
    "la primera", _copy.deepcopy(_SEM_ST), sender=None)
check("semantica modelo contrapropuesta bloquea cierre",
      _st.get("stage") == "slots" and not _st.get("booking_time"))
bot._SEMANTIC_CACHE.clear()
bot._claude_call = lambda system, user: (
    '{"intent": "choice", "slot_index": 1, "part": null, '
    '"secondary_question": null, "confidence": 0.95}')
_r, _st = bot.generate_replies(
    "el que me dijiste del jueves me encaja",
    _copy.deepcopy(_SEM_ST), sender=None)
check("semantica modelo parafrasis eleccion cierra",
      _st.get("stage") == "name"
      and _st.get("booking_time") == "19:00")
bot._SEMANTIC_CACHE.clear()
def _sem_boom(system, user):
    raise RuntimeError("model down")
bot._claude_call = _sem_boom
_r, _st = bot.generate_replies(
    "A primera hora no tienes ningún hueco ningún día? "
    "O medio día? Viernes si fuese antes perfecto",
    _copy.deepcopy(_SEM_ST), sender=None)
check("semantica modelo caido contrapropuesta no agenda",
      _st.get("stage") == "slots" and not _st.get("booking_time"))
bot._SEMANTIC_CACHE.clear()
bot._claude_call = lambda system, user: "esto no es json"
_r, _st = bot.generate_replies(
    "la primera", _copy.deepcopy(_SEM_ST), sender=None)
check("semantica modelo invalido referent claro cierra",
      _st.get("stage") == "name"
      and _st.get("booking_time") == "12:30")
bot._claude_call = _orig_sem_call
bot._claude_enabled = _orig_sem_enabled
bot._SEMANTIC_CACHE.clear()
# Memoria conversacional: lo ya respondido no se repregunta.
check("memoria historial completo 200 turnos",
      bot._HISTORY_MAX >= 200)
_mem_st = {"greeted": True, "stage": "asked", "topic": "botox",
           "history": [
               {"role": "patient",
                "text": "Quiero botox en frente y entrecejo, "
                        "por las tardes, me llamo Ana García"},
               {"role": "bot",
                "text": "¿En qué zona te gustaría trabajar el "
                        "Botox?"}]}
bot._remember_known_facts(_mem_st, "")
check("memoria zonas/franja/nombre de la conversacion",
      _mem_st.get("zones") == ["frente", "entrecejo"]
      and (_mem_st.get("known_facts") or {}).get("part") == "tarde"
      and _mem_st.get("booking_fullname") == "Ana García")
_out = bot._validate_replies(
    ["¿En qué zona te gustaría trabajar el Botox?",
     "¿Prefieres por las mañanas o por las tardes?",
     "¿Me dices tu nombre completo, nombre y apellidos?"],
    "vale", _mem_st)
check("memoria validador no repregunta lo respondido",
      "zona" not in _join(_out) and "tardes" not in _join(_out)
      and "nombre" not in _join(_out))
# --- Laura, 1 Jan 2027 17:07 Madrid: formulario Labios con
# disponibilidad "Viernes por la tarde", primera vez, preocupacion
# boca de pato. Quiso valorarlo junto con el doctor y Alba
# repregunto si el viernes por la tarde seguia viniendole bien en
# vez de ofrecer huecos reales de viernes tarde; "Si" + "Que
# precio tiene??" recibio solo el precio 290 (afirmacion/reserva
# pendiente perdida) y "Vale" cerro el hilo con un acuse pelado.
# Familia: dia de semana+franja ya dados (formulario o
# conversacion) + querer valoracion/cita, afirmacion, o
# afirmacion+precio/info en cualquier orden avanza a huecos
# reales Docfav de ese dia+franja en el mismo mensaje, sin
# repreguntar; vale/ok con reserva pendiente retoma con huecos.
# Guardas: postergar/comparar sin empuje, info/precio puros sin
# huecos, con cita no recibe otra, sin hueco dentro de lo pedido
# informa y espera sin ampliar, Docfav caido no inventa.
# Horarios realistas: agenda desde 10:30, viernes tarde
# 15:30-20:00; el viernes 1 ene festivo sin huecos en Docfav.
_saved_now_laura = bot._madrid_now
_saved_slots_laura = bot._docfav_day_slots
_saved_claude_laura = bot._claude_call
bot._madrid_now = lambda: datetime(2027, 1, 1, 17, 7,
                                   tzinfo=bot.MADRID_TZ)
def _mock_slots_laura(day):
    if day.isoformat() in ("2027-01-08", "2027-01-15"):
        # Viernes: manana libre en Docfav (la franja tarde debe
        # filtrarla) y tarde 15:30-20:00.
        return _slots_at(day, ["10:30", "10:45", "11:00",
                               "11:15", "15:30", "15:45",
                               "16:00", "16:15", "16:30",
                               "16:45", "17:00", "17:15"])
    if day.isoformat() == "2027-01-05":
        return _slots_at(day, ["10:30", "10:45", "11:00",
                               "11:15", "11:30", "11:45"])
    return []
bot._docfav_day_slots = _mock_slots_laura
_FORM_LAURA = (
    "¡Hola! Completé el formulario y me gustaría obtener más "
    "información sobre el negocio.\n\n"
    "Phone number: +34600000000\nFull name: Laura Ejemplo\n"
    "Estamos en Barcelona ¿Vives cerca o puedes acercarte sin "
    "problemas a nuestro centro?: Sí, estoy cerca\n"
    "¿Te has realizado algún tratamiento de medicina estética "
    "anteriormente?: No, es mi primera vez\n"
    "¿Cuándo te gustaría hacerte el tratamiento?: Viernes por "
    "la tarde\n"
    "¿Que zona te gustaría tratar mas específicamente?: Labios")
def _laura_turn(state, message):
    _r, _st = bot.generate_replies(message, state,
                                   sender="34603382675")
    _r = bot._validate_replies(_r, message, _st,
                               sender="34603382675")
    bot._history_append(_st, "patient", message)
    for _x in _r:
        bot._history_append(_st, "bot", _x)
    return _r, _st
def _laura_form_state():
    return _laura_turn({}, _FORM_LAURA)
def _viernes_tarde_slots(state):
    return bool(state.get("booking_slots")) and all(
        bot.date.fromisoformat(s["date"]).weekday() == 4
        and s["time"] >= "15:30"
        for s in state["booking_slots"])
_r, _st = _laura_form_state()
check("Laura formulario pregunta resultado sin repreguntar franja",
      "resultado" in _join(_r)
      and "mañanas o por las tardes" not in _join(_r)
      and not _st.get("booking_slots"))
_r, _st = _laura_turn(
    _st, "Que diferencia hay entre altura o volumen?")
check("Laura info pura sin huecos todavia",
      "tengo hueco" not in _join(_r)
      and not _st.get("booking_slots"))
_r, _st = _laura_turn(
    _st, "Creo que hacia la altura, pero me gustaría valorarlo "
         "junto con el doctor para que me de su opinión "
         "profesional\nE hidratarlos eso si, en cualquiera de "
         "los dos casos, porque los noto muy secos siempre y "
         "sin color")
check("Laura valorarlo con doctor ofrece viernes tarde real",
      "tengo hueco" in _join(_r)
      and "viernes 8 de enero" in _join(_r)
      and "sigue siendo" not in _join(_r)
      and "mañanas o por las tardes" not in _join(_r)
      and _st.get("stage") == "slots"
      and _viernes_tarde_slots(_st))
_slots_laura = list(_st["booking_slots"])
_r, _st = _laura_turn(_st, "Si\nQue precio tiene??")
check("Laura si+precio da precio y retoma huecos",
      "290" in _join(_r) and "huecos que te pasé" in _join(_r)
      and "cuál te viene mejor" in _join(_r)
      and _st.get("booking_slots") == _slots_laura)
_r, _st = _laura_turn(_st, "Vale")
check("Laura vale con huecos no cierra el hilo",
      "Me alegro" not in _join(_r)
      and "cuál te viene mejor" in _join(_r).lower()
      and _st.get("stage") == "slots")
# Afirmacion+precio y precio+afirmacion, cualquier orden.
for _m in ("Si\nQue precio tiene??", "Que precio tiene??\nSi",
           "Vale, ¿cuánto cuesta?", "¿Cuánto cuesta? Vale"):
    _r0, _st0 = _laura_form_state()
    _r, _st = _laura_turn(_st0, _m)
    check("Laura afirmacion+precio huecos: " + _m.replace("\n", " / "),
          "290" in _join(_r) and "tengo hueco" in _join(_r)
          and "viernes 8 de enero" in _join(_r)
          and _viernes_tarde_slots(_st))
# Afirmacion+info (duracion) tambien avanza con la info.
_r0, _st0 = _laura_form_state()
_r, _st = _laura_turn(_st0, "Vale, ¿cuánto dura?")
check("Laura vale+duracion da info y huecos viernes tarde",
      "año y medio" in _join(_r)
      and "tengo hueco" in _join(_r)
      and _viernes_tarde_slots(_st))
# Estado produccion tras el error: repregunta + Si + precio solo;
# el vale siguiente retoma con huecos, nunca acuse pelado.
_st_prod = {
    "greeted": True, "topic": "labios", "stage": "priced",
    "known_facts": {"timeframe": "Viernes por la tarde",
                    "topics": ["labios"], "zone": "labios"},
    "history": [
        {"role": "patient", "text": _FORM_LAURA},
        {"role": "bot", "text": "En el formulario me indicaste "
         "el viernes por la tarde. ¿Sigue siendo el momento "
         "que mejor te viene?"},
        {"role": "patient", "text": "Si"},
        {"role": "bot", "text": "El tratamiento de labios "
         "tiene un valor de 290 euros e incluye una cita de "
         "revisión a los 15 o 20 días."}]}
_r, _st = _laura_turn(dict(_st_prod), "Vale")
check("Laura vale tras precio solo retoma huecos reales",
      "Me alegro" not in _join(_r)
      and "tengo hueco" in _join(_r)
      and "viernes 8 de enero" in _join(_r)
      and _viernes_tarde_slots(_st))
_r, _st = _laura_turn(
    dict(_st_prod, history=_st_prod["history"][:2]), "Si")
check("Laura si a repregunta dia franja ofrece huecos",
      "tengo hueco" in _join(_r)
      and _viernes_tarde_slots(_st))
# Dia+franja en conversacion (sin formulario).
_st_conv = {
    "greeted": True, "topic": "labios", "stage": "informed",
    "history": [
        {"role": "patient",
         "text": "Puedo los viernes por la tarde"},
        {"role": "bot", "text": "Trabajamos con ácido "
         "hialurónico, buscando un resultado natural."}]}
_r, _st = _laura_turn(
    dict(_st_conv), "Me gustaría valorarlo con el doctor")
check("Laura dia franja conversacion valoracion huecos",
      "tengo hueco" in _join(_r)
      and _viernes_tarde_slots(_st))
# Formulario con resultado ya dado: orientacion sin repreguntar
# franja, y el vale ofrece huecos de ese dia+franja.
_FORM_LAURA_RES = _FORM_LAURA + \
    "\n¿Qué resultado buscas?: Altura e hidratación"
_r, _st = _laura_turn({}, _FORM_LAURA_RES)
check("Laura formulario resultado orienta sin repreguntar franja",
      "busque un hueco el viernes por la tarde" in _join(_r)
      and "mañanas o por las tardes" not in _join(_r)
      and not _st.get("booking_slots"))
_r, _st = _laura_turn(_st, "Vale")
check("Laura vale a orientacion dia franja ofrece huecos",
      "tengo hueco" in _join(_r)
      and _viernes_tarde_slots(_st))
# EN: Friday afternoon form + yes/how much + ok.
_FORM_LAURA_EN = (
    "Hello! I completed the form and I would like more "
    "information.\n\n"
    "Phone number: +34600000001\nFull name: Laura Example\n"
    "Do you live near Barcelona?: Yes, I am near\n"
    "Have you had any previous treatment?: No, first time\n"
    "When would you like to have the treatment?: Friday "
    "afternoon\n"
    "Which area would you like to treat?: Lips")
_r, _st = _laura_turn({}, _FORM_LAURA_EN)
_r, _st = _laura_turn(_st, "Yes, how much is it?")
check("Laura EN yes+price gives price and Friday slots",
      "290" in _join(_r)
      and "I have availability on Friday 8 January"
      in _join(_r)
      and _viernes_tarde_slots(_st))
_r, _st = _laura_turn(_st, "Ok")
check("Laura EN ok with slots does not close thread",
      "Let me know if you need anything" not in _join(_r)
      and "suits you best" in _join(_r).lower())
_r0, _st0 = _laura_turn({}, _FORM_LAURA_EN)
_r, _st = _laura_turn(
    _st0, "I would like to assess it with the doctor")
check("Laura EN assess with doctor offers Friday afternoon",
      "I have availability on Friday 8 January" in _join(_r)
      and _viernes_tarde_slots(_st))
# Guardas.
_r0, _st0 = _laura_form_state()
_r, _st = _laura_turn(_st0, "¿Qué precio tiene?")
check("Laura precio puro sin afirmacion no dispara huecos",
      "290" in _join(_r) and "tengo hueco" not in _join(_r)
      and not _st.get("booking_slots"))
for _m in ("Vale, lo pienso y te aviso",
           "Sí, estoy comparando precios",
           "Vale, me lo pienso"):
    _r0, _st0 = _laura_form_state()
    _r, _st = _laura_turn(_st0, _m)
    check("Laura postergar/comparar sin empuje: " + _m,
          "tengo hueco" not in _join(_r)
          and not _st.get("booking_slots"))
_r, _st = _laura_turn(
    dict(_st_prod, next_date="2027-01-05"), "Vale")
check("Laura con cita vale no recibe otra",
      "tengo hueco" not in _join(_r)
      and not _st.get("booking_slots"))
_r0, _st0 = _laura_form_state()
_r, _st = _laura_turn(_st0, "Si fuese antes, perfecto")
check("Laura condicional si fuese no es afirmacion",
      "tengo hueco" not in _join(_r)
      and not _st.get("booking_slots"))
# Sin hueco viernes tarde: informa y espera, sin ampliar a
# martes manana ni a viernes manana; vale no amplia.
bot._docfav_day_slots = lambda day: _slots_at(
    day, ["10:30", "10:45", "11:00", "11:15"]) \
    if day.isoformat() in ("2027-01-05", "2027-01-08") else []
_r0, _st0 = _laura_form_state()
_r, _st = _laura_turn(
    _st0, "Me gustaría valorarlo junto con el doctor")
check("Laura sin hueco viernes tarde informa sin ampliar",
      "no hay huecos libres" in _join(_r)
      and "viernes" in _join(_r)
      and "martes" not in _join(_r)
      and not _st.get("booking_slots"))
_r, _st = _laura_turn(_st, "Vale")
check("Laura vale sin hueco espera sin ampliar",
      "otra fecha" in _join(_r)
      and "tengo hueco" not in _join(_r)
      and not _st.get("booking_slots"))
# Docfav caido: no inventa horarios.
bot._docfav_day_slots = lambda day: None
_r0, _st0 = _laura_form_state()
_r, _st = _laura_turn(
    _st0, "Me gustaría valorarlo junto con el doctor")
check("Laura Docfav caido no inventa huecos",
      "no puedo verificar la agenda" in _join(_r)
      and "15:30" not in _join(_r)
      and not _st.get("booking_slots"))
bot._docfav_day_slots = _mock_slots_laura
# Validador: respuesta del modelo solo precio, o repregunta de
# dia+franja, se cumple con huecos reales en el mismo batch.
_st_v = dict(_st_prod)
_out = bot._validate_replies(
    ["El tratamiento de labios tiene un valor de 290 euros "
     "e incluye una cita de revisión a los 15 o 20 días."],
    "Si\nQue precio tiene??", _st_v, sender="34603382675")
check("Laura validador precio solo anade huecos viernes tarde",
      "290" in _join(_out) and "tengo hueco" in _join(_out)
      and "viernes 8 de enero" in _join(_out))
_st_v = dict(_st_prod)
_out = bot._validate_replies(
    ["Perfecto, eso lo valora el doctor contigo en persona.",
     "En el formulario me indicaste el viernes por la tarde. "
     "¿Sigue siendo el momento que mejor te viene?"],
    "Me gustaría valorarlo junto con el doctor", _st_v,
    sender="34603382675")
check("Laura validador repregunta dia franja ofrece huecos",
      "sigue siendo" not in _join(_out)
      and "tengo hueco" in _join(_out)
      and "viernes 8 de enero" in _join(_out))
# Motor Claude: el handler determinista precede al modelo.
bot._claude_call = lambda system, user: (
    "El tratamiento de labios tiene un valor de 290 euros.")
_r0, _st0 = _laura_form_state()
_r, _st, _eng = bot.generate_replies_claude(
    "Si\nQue precio tiene??", _st0, sender="34603382675")
_r = bot._validate_replies(_r, "Si\nQue precio tiene??", _st,
                           sender="34603382675")
check("Laura claude si+precio precio y huecos deterministas",
      _eng == "script-booking" and "290" in _join(_r)
      and "tengo hueco" in _join(_r)
      and _viernes_tarde_slots(_st))
_r0, _st0 = _laura_form_state()
_r, _st = _laura_turn(
    _st0, "Sí, el viernes 8 por la tarde. ¿Qué precio tiene?")
check("Laura fecha concreta viernes 8 precio y huecos ese dia",
      "290" in _join(_r) and "hueco el viernes 8 de enero"
      in _join(_r)
      and bool(_st.get("booking_slots"))
      and all(s["date"] == "2027-01-08"
              for s in _st["booking_slots"]))
check("prompt Laura dia franja reserva pendiente",
      "DÍA+FRANJA YA DADOS, RESERVA PENDIENTE"
      in bot._claude_system_prompt({}, "vale"))
bot._claude_call = _saved_claude_laura
bot._madrid_now = _saved_now_laura
bot._docfav_day_slots = _saved_slots_laura


# --- Flor, 1 Jan 2027: bare daypart answer read as greeting ---
# Alba sent all the information and asked mornings/afternoons;
# she answered bare "tardes" and Alba reset with "¿En qué te
# puedo ayudar?" because "tardes" alone matched the greeting
# detector, preempting the whole conversation. Family: a bare
# daypart word in an open treatment/orientation context is the
# answer to the daypart question in BOTH engines and offers
# real Docfav slots in that part; a fresh conversation keeps
# the greeting reading; "buenas tardes" stays a greeting.
_saved_now_flor = bot._madrid_now
_saved_slots_flor = bot._docfav_day_slots
_saved_claude_flor = bot._claude_call
bot._madrid_now = lambda: datetime(2027, 1, 1, 17, 7,
                                   tzinfo=bot.MADRID_TZ)
def _mock_slots_flor(day):
    if day.isoformat() in ("2027-01-05", "2027-01-07",
                           "2027-01-08"):
        return _slots_at(day, ["10:30", "10:45", "11:00",
                               "11:15", "16:00", "16:15",
                               "16:30", "16:45", "17:00",
                               "17:15", "17:30", "17:45"])
    return []
bot._docfav_day_slots = _mock_slots_flor
bot._claude_call = lambda system, user: "¿En qué te puedo ayudar?"
def _flor_state():
    return {"greeted": True, "topic": "labios",
            "stage": "informed",
            "booking_orientation_asked": True,
            "history": [
                {"role": "patient",
                 "text": "Hola, quiero información de labios"},
                {"role": "bot",
                 "text": "Te cuento todo el tratamiento. "
                         "¿Prefieres por las mañanas o por "
                         "las tardes para la cita?"}]}
for _m in ("tardes", "por las tardes", "tarde"):
    _r, _st = bot.generate_replies(_m, _flor_state(),
                                   sender="34677858145")
    _r = bot._validate_replies(_r, _m, _st,
                               sender="34677858145")
    check("Flor tardes pelado ofrece huecos tarde: " + _m,
          "puedo ayudar" not in _join(_r)
          and "tengo hueco" in _join(_r)
          and bool(_st.get("booking_slots"))
          and all(s["time"] >= "15:30"
                  for s in _st["booking_slots"]))
_r, _st, _eng = bot.generate_replies_claude(
    "tardes", _flor_state(), sender="34677858145")
check("Flor claude tardes no saluda, ofrece huecos",
      "puedo ayudar" not in _join(_r)
      and "tengo hueco" in _join(_r)
      and bool(_st.get("booking_slots")))
# Orientation flag lost but question in history: still answers.
_st_noflag = _flor_state()
_st_noflag["booking_orientation_asked"] = False
_r, _st = bot.generate_replies("tardes", _st_noflag,
                               sender="34677858145")
check("Flor tardes sin bandera, orientacion en historial",
      "puedo ayudar" not in _join(_r)
      and bool(_st.get("booking_slots")))
# English bare part, same family.
_st_en = _flor_state()
_st_en["lang"] = "en"
_r, _st = bot.generate_replies("afternoons", _st_en,
                               sender="34677858145")
check("Flor EN afternoons offers afternoon slots",
      "help you" not in _join(_r)
      and bool(_st.get("booking_slots"))
      and all(s["time"] >= "15:30"
              for s in _st["booking_slots"]))
# Guards: fresh bare greeting and full greeting stay greeting.
check("Flor guarda tardes fresco es saludo",
      not bot._bare_daypart_answer(bot._norm("tardes"), {}))
check("Flor guarda buenas tardes es saludo",
      not bot._bare_daypart_answer(
          bot._norm("buenas tardes"), _flor_state()))
bot._claude_call = _saved_claude_flor
bot._madrid_now = _saved_now_flor
bot._docfav_day_slots = _saved_slots_flor


sys.exit(1 if fails else 0)
