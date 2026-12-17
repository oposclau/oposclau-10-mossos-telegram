# OPOSCLAU 10 · Mossos · Telegram

Bot **@Oposclau_mossos_bot** i automatització del grup públic de Telegram **@oposclau_mossos** (tests gratuïts diaris per a l'oposició de Mossos d'Esquadra).

Documentació de l'àrea: Notion › Àrees de treball › *10 · Mossos · Telegram*.

## Com funciona

| Quan | Què fa | Qui |
| --- | --- | --- |
| Cada dia, 7:30 (Europe/Madrid) | Passa les preguntes d'ahir de «Pregunta del dia» al seu àmbit i publica les d'avui: A, B i C cada dia; D dilluns, dimecres i divendres | Bot |
| Dilluns, 7:30 | Deixa cada àmbit amb les 7 preguntes més recents (3 a l'Àmbit D) | Compte d'administració d'Oposclau |
| Dijous | Obre un *issue* si queden menys de 2 setmanes de preguntes al banc | Bot |

Límits: Pregunta del dia 3–4; Àmbits A, B i C 7–14; Àmbit D 3–6.

Cada pregunta és un qüestionari (quiz) A–D i, a sota, la resposta amb l'explicació i la font en *spoiler*.

## Peces

- `bot/main.py`: el bot (accions `configurar`, `arrencada`, `diari`, `neteja`, `comprovar`).
- `preguntes/banc.json`: preguntes aprovades (provisional fins que l'àrea 14 tingui el banc definitiu).
- `estat/estat.json`: topics i missatges publicats. L'escriu el bot; no s'edita a mà.
- `textos/descripcio.txt`: descripció del grup (Informació del grup, màx. 255 caràcters). S'aplica amb l'acció `descripcio`, només amb el vistiplau d'un soci.
- `textos/`: informació oficial (fixada al seu topic) i normes i benvinguda (fixades al Xat lliure).
- `.github/workflows/telegram.yml`: execució a GitHub Actions. La llança cron-job.org a les 7:30; hi ha una execució de reserva a les 7:40/8:40.

## Secrets (Settings › Secrets and variables › Actions)

- `GOOGLE_SA_JSON`: clau JSON del compte de servei que llegeix el banc mestre.

| Nom | Per a què |
| --- | --- |
| `TELEGRAM_BOT_TOKEN` | Token del bot (BotFather) |
| `TG_ADMIN_API_ID`, `TG_ADMIN_API_HASH`, `TG_ADMIN_SESSION` | Compte d'administració per a la neteja dels dilluns |

Mai s'escriuen tokens, sessions ni contrasenyes al codi, a xats o a documents.

## Banc de preguntes

El banc mestre és el full de Google de l'àrea 14 *2026-12-16_Mossos_Banc-de-preguntes_v1*, pestanya «Preguntes» (Drive › Oposclau_mossos › Banc de preguntes). El bot només publica les files amb Estat = aprovada i Apta Telegram = Sí que encara no ha publicat.

Cada dia a les 6:4x (Madrid), abans de la publicació, una tasca programada de Claude:
1. descarrega el full i executa `python -m bot.sincronitza full.xlsx`, que reescriu `preguntes/banc.json` amb el contingut del full i calcula a `estat/anotacions.json` les cel·les «Telegram · data» i «Telegram · núm.» per omplir;
2. omple aquestes cel·les al full i fa commit i push dels canvis.

Opcional: si es configura el secret `GOOGLE_SA_JSON` (clau d'un compte de servei amb accés d'editor al full), el bot llegeix i anota el full directament i la tasca deixa de ser imprescindible.

## Format de `preguntes/banc.json` (còpia de reserva)

```json
{"id": "MOS-A-TG-001", "ambit": "A", "enunciat": "…", "opcions": ["…", "…", "…", "…"],
 "correcta": "B", "explicacio": "…", "font": "Guia d'estudi (juny 2026), tema A.1, p. 19",
 "dificultat": "mitjana", "origen": "Pròpia", "estat": "aprovada"}
```

Límits de Telegram: enunciat ≤ 280 caràcters (300 amb la capçalera), cada opció ≤ 97.
