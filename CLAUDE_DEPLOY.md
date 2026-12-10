# Claude reply engine — deploy note (10 December 2026)

## What changed (local working copy only — nothing deployed, nothing pushed)

- `bot.py`: new Claude reply path, stdlib only (`urllib`), no new
  dependencies. `requirements.txt` is unchanged.
  - `generate_replies_claude(...)` calls the Anthropic Messages API
    (`POST /v1/messages`, model from `ANTHROPIC_MODEL`, default
    `claude-sonnet-5-5`, timeout 20 s, `max_tokens` 600). The system
    prompt embeds: Rumba's identity, the full open conversation,
    the Docfav patient context (name, last treatment + date, likely
    motive), the knowledge-base price table, and all of Agustin's
    reply rules. Claude returns one short message per topic,
    separated by a line `---MSG---`; the bot splits them into
    separate WhatsApp messages.
  - If Claude does not know, it must return `UNKNOWN: <question>`.
    That goes to the existing pending-approval queue (research +
    Agustin approves, saved permanently) — never a guess, never an
    invented price/hour/service, never "te confirmo con la clínica".
  - Escalations (alarm / complaint / medical / human / photo),
    closings and Agustin-approved learned answers are still answered
    by the script engine before Claude is called.
  - Routing (`_generate_replies_routed`, wired into the flush path):
    key set → try Claude first; any error/timeout/non-200 → script
    engine fallback, logged to `incoming-messages.jsonl` and marked
    `engine: "script-fallback"` in the delivery record. No key set
    → script engine exactly as today (`engine: "script"`).
  - The script engine (`generate_replies`, `SERVICES`) is untouched.
    Pause (`BOT_PAUSED`), human takeover, 24 h reset, webhook
    verification, `/health`, `/messages`, `/pending-approvals`,
    `/approve`, `/resume`, batching (3 s) and the WhatsApp send code
    are all unchanged.
- `render.yaml`: added `ANTHROPIC_API_KEY` (`sync: false`) and
  `ANTHROPIC_MODEL` (`claude-sonnet-5-5`). No real key anywhere in
  any file.

## What Agustin must add in Render himself (Environment tab)

1. `ANTHROPIC_API_KEY` — his Anthropic API key (prepaid credit from
   platform.claude.com; a Claude Pro subscription does NOT include
   API access). Rumba never sees the value.
2. `DOCFAV_API_KEY` — still missing. Without it the Docfav patient
   check before the first reply is skipped (the bot treats everyone
   as a new patient). Create a key in Docfav (Gestión interna →
   Configuración → API KEYS) and paste it in Render; Docfav only
   shows the full key once at creation.

## Deploy (Render does NOT auto-deploy on GitHub pushes)

This service was created from a Public Git Repository URL, not a
connected GitHub app, so pushing to GitHub does nothing by itself:

1. Commit and push the changed `bot.py` and `render.yaml` to
   `https://github.com/agusuriburu/dr-uriburu-whatsapp-webhook`
   (branch `main`).
2. In Render: service `dr-uriburu-whatsapp-webhook` → Manual Deploy
   → Deploy latest commit. Wait until the deploy is Live.
3. Check `GET /health` returns ok.

## How to test after deploy

- The bot is currently paused (`BOT_PAUSED=1`): while paused it
  stores messages without replying. Do NOT unpause until Agustin
  says so.
- With the bot paused, check the deploy only via `/health` and by
  confirming the new env vars are present in Render (values hidden).
- When Agustin unpauses for a test: send a message as a patient
  asking about two treatments at once (e.g. bruxismo + labios) and
  confirm two separate short replies arrive; ask something the bot
  cannot know and confirm it goes to `GET /pending-approvals`
  instead of being answered with a guess; check the delivery record
  in `GET /messages` shows `"engine": "claude"`.
- If Claude fails (bad/expired key, no credit), the bot falls back
  to the script engine automatically (`"engine":
  "script-fallback"`) — patients still get an answer.

## Local verification (done 10 Dec 2026, no real endpoints contacted)

- `python3 -m py_compile bot.py` — OK.
- Dry-run with no key: script engine, greeting and Botox zones
  question unchanged.
- Dry-run against a local stub Anthropic server
  (`ANTHROPIC_BASE_URL=http://127.0.0.1:<port>`, fake key
  `test-key-local-only`): 16 checks, 0 failed — multi-topic reply
  split into 2 messages, greeting added exactly once, UNKNOWN
  sentinel queued for approval with the holding reply, HTTP 500
  fell back to the script engine, alarm message stayed
  script-handled. Test script: `/tmp/test_claude.py` (ephemeral,
  not part of the deploy).

## Fix 10 December 2026, ~16:40 CET (local only, not yet deployed)

Test 16:26 CET: Claude never answered once - every reply was engine
"script-fallback". Root cause still unknown; the exact Anthropic
error is written to the bot log (incoming-messages.jsonl) as
claude_fallback. New `GET /claude-status?key=QUEUE_KEY` endpoint
returns key_set, model, paused and the last fallback errors (never
the key value) so the cause can be read after deploy.

Script-engine safety net (Agustin's voice rules, 10 Dec 2026):
answer exactly what the patient asks, keep the thread/context,
never send information not asked for, never repeat the same
question twice in a conversation. Zones question has NO examples
any more: "¿en qué parte del rostro te gustaría trabajar o qué
cosas te gustaría mejorar?". Correction escape hatch ("nada que
ver", "no estoy preguntando", "está mal" -> apology + "¿Qué es lo
que me querías preguntar?", state reset). "Pedir cita"/"reservar"
goes straight to booking (mornings/afternoons first). Booking
accepts a day directly ("el 16 a última hora" -> "el 16 para el
retoque de frente"). Vague "información" after the zones question
no longer jumps to the valoración offer. Greeting tolerant
("Holaaa"). Claude system prompt: same specificity rules, zones
question without examples.
