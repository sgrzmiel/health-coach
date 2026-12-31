# Architektura v2 i kontrakt API

## Układ i własność plików
```
app/main.py            mounts v2 routers, auth middleware, serves web/dist
app/v2/__init__.py     shared (already written: do not edit)
app/v2/schema.py       v2 tables (already written)
app/v2/core.py         router: today, weight, goals, sync, settings   (+ energy.py)
app/v2/coach.py        router: chat, food log, memory                 (+ llm.py, food.py)
app/v2/training.py     router: readiness, activities, plan, workouts  (+ readiness.py)
web/                   React + TS + Vite PWA
tests/                 pytest, one file per area (test_core.py, test_coach.py, test_training.py)
```
Each router module exposes `router = APIRouter()`; `app/main.py` mounts it under `/api/v2`.
Reuse existing modules (`app/db.py`, `withings.py`, `fitatu.py`, `garmin/`). Do not rewrite them.

## Rules
- UI language: Polish. Code and comments: English.
- Every number shown is computed by code. The LLM interprets; it never does the arithmetic.
- Unknown = `null`, never a guess. Every data source exposes freshness.
- Dates are local `YYYY-MM-DD`; "today" = server local date.
- Auth: every `/api/*` route needs the session cookie except `/api/health`, `/api/auth/*`, `/api/withings/callback`
  (enforced by middleware). The app is safe to expose without a proxy login; see "Accounts and profiles".
- Errors: `{"detail": "<Polish message>"}`.
- Tests use a temp DB (set `db.DB_PATH` before first `db.conn()`), never `health.db`, and no network.

## Goals (app_config keys)
`goal_weight_kg`, `goal_date` (may be ""), `deficit_kcal` (default 400), `protein_target_g` (default 120),
`height_cm` (175), `birth_year` (1990), `mode` = `normal|sick|travel|break`.

## Intake rule
Per date: app meals total vs Fitatu total: take the larger one, report `source: "app"|"fitatu"|null` (never sum both).
A day with intake < 800 kcal is "incomplete": excluded from averages and TDEE calibration.

## API (`/api/v2`)

### core
`GET /today?date=`
```ts
{date: string, mode: Mode,
 weight: {latest_kg, latest_date, trend_kg, change_7d_kg, change_30d_kg} ,   // trend = EWMA
 goal: {weight_kg, date|null, remaining_kg, eta_date|null, pace_kg_per_week|null},
 energy: {eaten_kcal|null, source, protein_g|null, carbs_g|null, fat_g|null,
          predicted_burn_kcal|null, burn_low|null, burn_high|null, burn_so_far_kcal|null, burn_override_kcal|null,
          budget_kcal|null,          // predicted_burn - deficit (mode normal), = predicted_burn otherwise
          remaining_kcal|null, protein_target_g, protein_remaining_g|null},
 readiness: Readiness,               // from readiness.py: assess(date) -> dict
 daily: {steps|null, sleep_hours|null, sleep_score|null, hrv|null, resting_hr|null, stress|null, body_battery|null},
 insight: {title: string, body: string, tone: "good"|"neutral"|"warn"},  // rule-based, no LLM
 freshness: {source: "garmin"|"withings"|"fitatu", last_date|null, days_old|null, connected: boolean}[]}
```
`PUT /today/burn {date, kcal|null}` manual prediction override.
`GET /weight?days=180` → `{points:[{date, kg|null, trend_kg, fat_pct|null, muscle_kg|null}], stats:{min_kg,max_kg,change_kg,rate_kg_per_week|null, bmi|null, tdee_kcal|null, avg_intake_kcal|null}}`
`GET /energy?days=30` → `{days:[{date, eaten|null, burn|null, deficit|null, protein_g|null, complete: boolean}], avg_deficit|null, avg_protein_g|null}`
`GET /health?days=90` → `{metrics:[{key:"sleep_hours"|"sleep_score"|"hrv"|"resting_hr"|"stress"|"steps"|"vo2max", label, unit,
   latest|null, latest_date|null, avg_7d|null, baseline_28d|null, status:"good"|"neutral"|"warn", note: string, points:[{date, value|null}]}]}`
(shown in the Trend tab, section "Zdrowie"; windows are relative to the last date with data, not today)
`POST /weight {date, kg}` manual weigh-in.
`GET /goals`, `PUT /goals {partial of goal keys}`
`POST /sync` → `{results:[{source, ok, message}]}` syncs all connected sources (short window: 14 days, plus gap since last data, max 90).
`GET /settings` → `{llm:{provider: "auto"|"anthropic"|"deepseek"|"ollama", anthropic_model, deepseek_model, ollama_model, available:{anthropic:boolean, deepseek:boolean, ollama:boolean}}}`
`PUT /settings {provider?, anthropic_model?, deepseek_model?, ollama_model?}`

### coach
`GET /chat?limit=50` → `{messages: Message[]}` (oldest first)
`Message = {id, role:"user"|"assistant", text, created_at, meals: Meal[], model|null, has_image: boolean}`
`POST /chat {text, image?: {media_type, data_base64}, date?}` → `{message: Message, reply: Message}`
`Meal = {id, date, time|null, name, kcal, protein_g, carbs_g|null, fat_g|null, confidence:"low"|"medium"|"high", origin:"chat"|"manual"|"favorite"}`
`GET /meals?date=` → `{meals: Meal[], total:{kcal, protein_g, carbs_g, fat_g}}`
`POST /meals`, `PATCH /meals/{id}`, `DELETE /meals/{id}`
`GET /meals/favorites` → `{items: Omit<Meal,"id"|"date">[]}`
`GET /memory` → `{items:[{id, category, text, updated_at}]}`, `POST /memory {category,text}`, `PATCH /memory/{id}`, `DELETE /memory/{id}`
Categories: `profile|goal|health|preference|equipment|decision|event`.

### training
`GET /readiness?date=` → `Readiness = {score: 0-100|null, verdict:"go"|"easy"|"rest"|"unknown", title, reasons: string[], data_date|null}`
`GET /activities?days=30` → `{items:[{id, date, start_time, sport, name, duration_min, distance_km|null, calories|null, avg_hr|null, max_hr|null, elevation_m|null, load|null, zones:[{zone:1-5, seconds}]|null, hr_drift_pct|null}]}`
`GET /training/week` → `{week_start, days:[{date, activities:number, minutes, load, strength: boolean}], minutes_total, z2_minutes, strength_sessions, target:{strength, cardio}}`
`GET /exercises/garmin` → `{items:{key: GarminName}, names:{name: key}}`; `GET /exercises/{key}/guide` → `{key, name, garmin|null, muscles, cue, setup|null, steps, mistakes, images: url[]}`; `GarminName = {category, name, pl, en, approx?}`
`GET /workout/next` → `{title, note, exercises:[{key, name, sets, reps: string, weight_kg|null, last:{date, weight_kg, reps}|null, cue|null}]}`
`GET /workouts?limit=20` → `{items: Workout[]}`; `Workout = {id, date, duration_min|null, rpe|null, notes, sets:[{exercise, set_idx, reps|null, weight_kg|null}], volume_kg}`
`POST /workouts {date, duration_min?, rpe?, notes?, sets:[...]}`, `DELETE /workouts/{id}` (tables `gym_sessions`/`gym_sets`)

## Frontend
Tabs: **Dziś**, **Trend** (weight + energy), **Coach** (chat), **Trening**, **Ustawienia** (goals, mode, AI provider, memory, sync).
Apple HIG feel: system font stack, large titles, grouped cards, bottom tab bar with blur, sheets, light+dark via
`prefers-color-scheme`, safe-area insets, 44pt touch targets, restrained motion, SVG charts (no chart library), no shame colors.
Installable on iPhone over plain http (apple-mobile-web-app meta, manifest, icons); no dependency on a service worker.
Dev: `npm run dev` proxies `/api` to `127.0.0.1:8000`. Prod: `npm run build` → `web/dist`, served by FastAPI.

## Iteration 2: gym, weekly plan, goals (API `/api/v2`)

Ownership: `app/v2/gymlab.py` (equipment, exercises, program; + edits to training.py/readiness.py), `app/v2/plan.py` (weekly plan),
`app/v2/targets.py` (goals; + coach context in coach.py/llm.py). `web/` is one agent. Tables: see schema.py.

### gym (gymlab.py)
`GET /equipment` → `{items:[{id,name,kind,detail}]}`; `POST /equipment {name,kind?,detail?}`, `PATCH|DELETE /equipment/{id}` (table `equipment`)
`GET /program` → `{days: ProgramDay[]}`; `PUT /program {days}` (validated, atomic; stored in data/training_program.json, previous version kept as .bak)
`ProgramDay = {id, name, exercises:[{key,name,sets,reps:string,weight_kg|null,rest_s,cue|null}]}`
`GET /exercises` → `{items:[{key,name,pattern,muscles:string[],equipment:string[],cue|null,available:boolean,in_program:boolean,
   last:{date,weight_kg,reps}|null, best:{date,weight_kg,reps,e1rm_kg}|null}]}` (`available` = owned equipment suffices)
`POST /exercises {name,pattern,muscles,equipment?,cue?}` custom exercise
`GET /exercises/{key}/history` → `{points:[{date,top_weight_kg,reps,e1rm_kg,volume_kg}]}`
`GET /workout/next?day_id=` (existing shape, plus `day_id`, `days:[{id,name}]`, exercises get `rest_s`)

### weekly plan (plan.py)
`GET /plan?start=YYYY-MM-DD` → `{week_start, days: PlanDay[7], rationale: string[], summary:{strength,cardio,z2_min,done,planned}}`
`PlanDay = {date, kind:"strength"|"cardio"|"walk"|"rest", title, detail, duration_min|null, zone|null, day_id|null,
            status:"done"|"today"|"planned"|"missed", actual:string|null, overridden:boolean}`
`PUT /plan/day {date,kind,title,detail?,duration_min?,zone?,day_id?}`, `DELETE /plan/day?date=` (back to generated)
`GET /plan/settings`, `PUT /plan/settings {strength_per_week, cardio_per_week, strength_weekdays:int[] (0=Mon), long_weekday:int, cardio_types:string[]}`

### goals (targets.py)
`GET /targets` → `{items: Target[]}`; `POST /targets`, `PATCH|DELETE /targets/{id}`; `GET /targets/metrics` → `{items:[{key,label,unit,direction:"up"|"down",current|null}]}`
`Target = {id, kind:"weight"|"strength"|"cardio"|"habit"|"custom", title, metric, unit, start_value|null, target_value,
  current_value|null, progress:number(0..1)|null, start_date, deadline|null, status:"active"|"paused"|"done"|"archived",
  pace:"ahead"|"on"|"behind"|"unknown", required_per_week|null, note, primary:boolean, history:[{date,value}]}`
Metrics: `weight_kg, fat_pct, e1rm:<exercise key>, strength_per_week, z2_min_per_week, steps_avg, sleep_hours_avg, resting_hr, vo2max, longest_run_km, manual`
(`manual`: value set via PATCH `{current_value}`). The primary weight goal is `id: 0`, backed by app_config `goal_weight_kg`/`goal_date`
(one source of truth; editing either changes both); it cannot be deleted.

### workout variants for today
`GET /workout/next?day_id=&focus=full|no_legs|upper|legs|core|short|light` (default `full`; unknown -> 400).
Response adds `focus`, `focus_options:[{key,label}]`, `focus_note:string|null`. Saving uses `POST /workouts` unchanged.

### training rules
- A session counts from 75% of its planned time; priority: strength, cycling, other cardio, walks.
- The day after any strength session is a rest day: no strength and no cardio, the dog walk stays. `Readiness` adds
  `next_verdict` (recovery apart from yesterday's and today's sessions) so next-time targets are still shown.
- Micro-progression: a load step once the top of the rep range is reached, otherwise at least one rep (or 5 s) more;
  after 3 unchanged sessions one extra set (max 5). No progression on low readiness or after a 14-day break.

### workout reviews (`app/v2/reviews.py`)
`GET /reviews?days=14` → `{items:[{key, date, sport, title, minutes, text|null, created_at|null}]}` (walks excluded).
`POST /reviews {key}` asks the model again; the only way a stored text changes.
After a sync or a saved workout, today's and yesterday's workouts without a text are assessed in the background
(table `workout_reviews`; needs a configured model).

### sleep (`app/v2/sleep.py`)
`GET /sleep?days=30` → `{last: Night|null, avg_7d: Agg|null, baseline_28d: Agg|null, debt_h_7d: number|null, need_h: number,
 regularity: {bed_std_min, wake_std_min, avg_bed, avg_wake}|null, insights:[{title, body, tone:"good"|"neutral"|"warn"}], nights: Night[]}`
`Night = {date, hours|null, score|null, deep_s|null, light_s|null, rem_s|null, awake_s|null, bed_time:"HH:MM"|null, wake_time:"HH:MM"|null,
 spo2|null, respiration|null, sleep_stress|null}`; `Agg = {hours, score|null, deep_pct|null, rem_pct|null}`. Windows are relative to the last night with data.

### performance (`app/v2/performance.py`): recovery, strain, sleep coach, health monitor, journal
Own scoring from Garmin data (inspired by recovery-band apps; no branding or copied formulas). Transparent: every score lists its parts.
`GET /performance?date=` → `{date, data_date|null,
 recovery:{score:0-100|null, band:"green"|"yellow"|"red"|null, parts:[{key,label,value,baseline,unit,score:0-100|null,weight}], summary},
 strain:{score:0-21|null, target_low|null, target_high|null, parts:[{label,value}], summary},
 sleep:{performance_pct|null, need_h, need_parts:[{label,hours}], slept_h|null, recommended_bedtime:"HH:MM"|null, wake_time:"HH:MM"|null},
 monitor:[{key,label,value|null,unit,low|null,high|null,state:"in"|"above"|"below"|"unknown"}]}`
`GET /performance/history?days=30` → `{days:[{date, recovery|null, strain|null, sleep_pct|null}]}`
`GET /journal?date=` → `{date, items:[{key,label,kind:"bool"|"scale", value:number|null}]}`; `PUT /journal {date, values:{key:number|null}}`
`GET /journal/insights` → `{items:[{key,label,effect_pct, n_with, n_without, text}], note}` (next-day recovery with vs without; needs >=5 days each; correlation, not cause)
`GET /report/weekly?end=` → `{start,end, recovery_avg, strain_avg, sleep_avg_h, sleep_pct_avg, weight_change_kg, avg_deficit_kcal, avg_protein_g, strength_sessions, z2_minutes, wins:string[], focus:string}` (nulls when unknown)

### health records (`app/v2/labs.py`): blood pressure and lab results. UI tab "Zdrowie" (Trend charts move under it)
`GET /bp?days=180` → `{readings:[{id,date,time|null,sys,dia,pulse|null,source:"manual"|"withings"|"import",note}], avg_7d:{sys,dia,pulse}|null,
 avg_30d|null, category:{key,label,tone}|null (ESC home thresholds, from the 7d average, needs >=3 readings), advice}`
`POST /bp {date,time?,sys,dia,pulse?,note?}`, `DELETE /bp/{id}`
`GET /labs` → `{groups:[{group, items:[{code,name,unit,latest:{date,value|null,value_text,flag:"low"|"high"|"normal"|null,ref_low|null,ref_high|null,ref_text|null},
 previous|null, points:[{date,value}]}]}], reports:[{date,title,lab,count}], out_of_range:number}`
`GET /labs/{code}` → full history. `POST /labs/import {reports:[{date,title,lab,results:[{name,value_text,unit?,ref_text?,group?}]}]}`
→ `{imported,skipped}` (idempotent by date+code; parses Polish decimals, "<5", ranges "3,5 - 5,1"; flags come from the lab's own reference range only)
`PATCH|DELETE /labs/result/{id}`. No diagnosis: wording is "poza zakresem laboratorium, omów z lekarzem".

### sending on to Garmin (`app/v2/push.py`)
`POST /bp`, `POST /weight`, `POST /workouts` add `garmin: {status: "sent"|"exists"|"skipped"|"off"|"error", message, skipped: string[]}` (never blocks the local save).
`POST /workouts/{id}/push` retry. `POST /workout/send {date?, day_id?, focus?}` planned session → Garmin strength workout, scheduled for that date.
`GET|PUT /push/settings {auto}` (app_config `garmin_auto_push`, default on). Table `garmin_push` remembers what this app created; nothing else is modified.
Exercise mapping: `app/v2/garmin_names.py`; unmapped exercises are left out and listed in `skipped`.

### doctor report (`app/v2/report.py`)
`GET /report/doctor` → self-contained print-ready A4 HTML (not JSON); language from the `lang` cookie. Facts only: no diagnosis, no app scores.

## Accounts and profiles

Identity is a verified email. Allowlist: `OWNER_EMAIL` (server `.env` only) plus `ALLOWED_EMAILS`.
`app/profiles.py` (identity, paths, keys), `app/auth.py` (sessions), `app/oauth.py`, `app/keys.py`.

| | owner | anyone else |
|---|---|---|
| database | `health.db` | `profiles/<id>/health.db` |
| raw data, program | `data/` | `profiles/<id>/data/` |
| profile, memory seed, lab PDFs | `prompts/profile.md`, `docs/private/` | `profiles/<id>/profile.md`, `memory_seed.json`, `docs/private/` |
| Garmin tokens | `~/.garminconnect` | `profiles/<id>/garmin/` |
| keys | `.env` | `profiles/<id>/profile.env` |

`<id>` = first 24 hex of sha256(email). The middleware sets a contextvar (default: owner). A bare
`threading.Thread` does not inherit it: pass paths in. Read integration keys only with `profiles.key()`,
never `os.environ`: other profiles must not fall back to the owner's keys. New per-user files go through
`profiles.owned()` / `db.root()`; module caches must be keyed by profile or path.

### Sign-in API
- `GET /api/auth/status` -> `{authenticated, mode: "open"|"password"|"oauth", password: bool, providers: ("google"|"apple")[], email|null}`
- `GET /api/auth/{provider}/start?next=web|app&challenge=` -> 302. `challenge` = base64url(sha256(verifier)) without padding, required for `app`.
- `GET|POST /api/auth/{provider}/callback`: web -> session cookie and 302 `/` (`/?auth_error=not_allowed|failed`);
  app -> `healthcoach://auth?code=` (single use, 2 min) or `?error=`.
- `POST /api/auth/exchange {code, verifier}` -> `{ok: true}` and the session cookie.
- `POST /api/auth/login {password}`, `POST /api/auth/logout`.

### Secrets at rest
`app/vault.py`: secret values in `.env` / `profile.env` (`SECRET_KEYS`) and the Withings/Fitatu tokens in every
profile database are stored as `enc:v1:...` (AES-256-GCM). Master key: `HC_SECRET_KEY` or `HC_SECRET_KEY_FILE`,
outside the app directory (server: `secret.key` next to `compose.yml`, mounted read-only). No key = plain text.
Plain values are still read and get encrypted at the next start (`vault.migrate()`); a wrong or missing key stops
the start and changes nothing. New secrets: add the name to `SECRET_KEYS`. Not encrypted: Garmin token files
(written and refreshed by `garminconnect`), health data, e-mails and client IDs.

Sessions: owner database, token stored hashed, 30 days, `Secure` over https. A provider is offered when
`OWNER_EMAIL` and all its keys are set. Password login works until the owner's first successful Google/Apple
sign-in (file `.oauth_confirmed`); `ALLOW_PASSWORD_LOGIN=1` turns it back on. "open" (nothing configured)
serves only direct local clients. Writes with `Sec-Fetch-Site: cross-site|same-site` are refused (except
Apple's callback); auth endpoints are rate limited; `/docs` and `/openapi.json` are off.

Server settings: `PUBLIC_URL` (base of redirect URIs; otherwise taken from the request),
`WITHINGS_REDIRECT_URI` (default `PUBLIC_URL/api/withings/callback`, else localhost:8001).
Redirect URIs to register: `<PUBLIC_URL>/api/auth/google/callback`, `<PUBLIC_URL>/api/auth/apple/callback`.

### Keys API
`GET /api/v2/keys` -> `{owner, items:[{key, group:"ai"|"garmin"|"fitatu"|"withings"|"login", secret, set, value|null, preview|null}]}`
(`value` only for non-secrets; `preview` = last 4 of API keys and client secrets, never of passwords or the Apple key).
`PUT /api/v2/keys {updates:{KEY: value}}` -> same shape; `""` clears; single line only except `APPLE_PRIVATE_KEY`;
`login` keys and `ALLOWED_EMAILS` are owner only. Applies without restart.
`/api/settings/env` answers 410; `GET /api/settings` returns no keys.
