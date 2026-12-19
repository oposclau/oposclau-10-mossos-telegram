# OPOSCLAU 10 · Mossos · Telegram

Bot **@Oposclau_mossos_bot** i automatització del grup públic de Telegram **@oposclau_mossos** (tests gratuïts diaris per a l'oposició de Mossos d'Esquadra).

Documentació de l'àrea: Notion › Àrees de treball › *10 · Mossos · Telegram*.

## Com funciona

| Quan | Què fa | Qui |
| --- | --- | --- |
| Cada dia, 7:30 (Europe/Madrid) | Passa les preguntes d'ahir de «Pregunta del dia» al seu àmbit i publica les d'avui: A, B i C cada dia; D dilluns, dimecres i divendres | Bot |
| Dilluns, 7:30 | Deixa cada àmbit amb les 7 preguntes més recents (3 a l'Àmbit D) | Compte d'administració d'Oposclau |
| Cada dia, 7:30 (si hi ha canal) | Publica al canal públic 1 pregunta reciclada del grup (una que ja hi ha sortit abans d'avui i que encara hi és; rotació A, B, C, sense repetir) sense explicació, amb els botons «Resposta explicada i font al grup» i «Entra al grup gratuït» | Bot |
| Cada 5 dies (si hi ha canal) | Cicles de 5 al canal: dia 1, 1 pregunta; dia 5, 5 preguntes; el dia 6 s'esborren totes i es comença amb 1 | Bot i, per als missatges de més de 48 h, compte d'administració |
| Dilluns, 7:30 (si hi ha canal) | Publica al canal el resum de la setmana passada amb el botó per entrar al grup | Bot |
| Dijous | Obre un *issue* si queden menys de 2 setmanes de preguntes al banc | Bot |

Límits: Pregunta del dia 3–4; Àmbits A, B i C 7–14; Àmbit D 3–6.

Cada pregunta és un qüestionari (quiz) A–D i, a sota, la resposta amb l'explicació i la font en *spoiler*.

## Peces

- `bot/main.py`: el bot (accions `configurar`, `arrencada`, `diari`, `neteja`, `comprovar`).
- Acció `corregir`: corregeix preguntes ja publicades amb el text actual del banc. `respostes` (ids) edita la resposta en spoiler sense perdre res; `enquestes` (ids) torna a publicar el qüestionari al mateix tema i amb el mateix número i esborra l'antic (Telegram no deixa editar qüestionaris: es perden els vots; el bot només pot esborrar missatges de menys de 48 h). Només amb el vistiplau d'un soci.
- `preguntes/banc.json`: preguntes aprovades (provisional fins que l'àrea 14 tingui el banc definitiu).
- `estat/estat.json`: topics i missatges publicats. L'escriu el bot; no s'edita a mà.
- `textos/descripcio.txt`: descripció del grup (Informació del grup, màx. 255 caràcters). S'aplica amb l'acció `descripcio`, només amb el vistiplau d'un soci.
- `textos/titol.txt`: títol del grup (màx. 128 caràcters). S'aplica amb l'acció `titol`, només amb el vistiplau d'un soci. El canvi deixa un missatge de servei al grup.
- `textos/canal_descripcio.txt` i `textos/canal_presentacio.html`: descripció i missatge fixat del canal públic.
- `textos/canal_titol.txt`: títol del canal públic (màx. 128 caràcters). S'aplica amb l'acció `canal_titol`, i la descripció amb `canal_descripcio`, només amb el vistiplau d'un soci.
- `textos/`: informació oficial (fixada al seu topic) i normes i benvinguda (fixades al Xat lliure).
- `.github/workflows/telegram.yml`: execució a GitHub Actions. La llança cron-job.org a les 7:30; hi ha una execució de reserva a les 7:40/8:40.

## Secrets (Settings › Secrets and variables › Actions)

- `GOOGLE_SA_JSON`: clau JSON del compte de servei que llegeix el banc mestre.

| Nom | Per a què |
| --- | --- |
| `TELEGRAM_BOT_TOKEN` | Token del bot (BotFather) |
| `TG_ADMIN_API_ID`, `TG_ADMIN_API_HASH`, `TG_ADMIN_SESSION` | Compte d'administració per a la neteja dels dilluns |

Mai s'escriuen tokens, sessions ni contrasenyes al codi, a xats o a documents.

## Canal públic

El canal és l'aparador públic: hi surt la pregunta i el grup dona la resposta explicada. El grup té temes, i Telegram no permet que un grup amb temes sigui el grup de comentaris d'un canal; per això el canal porta al grup amb botons.

1. Una persona crea el canal (el propietari no pot ser el bot) i hi afegeix @Oposclau_mossos_bot com a administrador amb permís per publicar i editar missatges.
2. El canal és @oposclau_test_mossos (valor per defecte al workflow; es pot canviar amb la variable de GitHub `TELEGRAM_CANAL`).
3. Acció `canal_configurar`: comprova els permisos i crea al grup l'enllaç d'invitació «Canal» (serveix per comptar quanta gent entra des del canal).
4. Acció `canal_presentacio`: publica i fixa el missatge de presentació. Si es torna a llançar, l'edita.

A partir d'aquí, l'acció `diari` hi publica sola. Les preguntes del canal són reciclades del grup i van en cicles de 5: quan n'hi ha 5, el 6è dia s'esborren i es torna a començar. Un bot només pot esborrar missatges de menys de 48 h, així que l'esborrat el fa el compte d'administració (els mateixos secrets que la neteja dels dilluns), que ha de ser administrador del canal amb permís per esborrar missatges. Si no pot, s'obre un *issue*, el cicle nou comença igualment i es torna a provar al cicle següent. Quan una pregunta passa de «Pregunta del dia» al seu àmbit, el bot actualitza el botó del canal perquè continuï portant a la resposta. Si alguna cosa del canal falla, s'obre un *issue* i la publicació del grup continua igual.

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
