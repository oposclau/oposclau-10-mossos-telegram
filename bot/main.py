"""Bot del grup de Telegram @oposclau_mossos (OPOSCLAU 10 · Mossos · Telegram).

Accions (python -m bot <accio>):
  configurar  Crea els topics, fixa la informació oficial i, al Xat lliure, les normes.
  reorganitzar  Elimina el topic de normes i fixa les normes al Xat lliure.
  arrencada   Carrega l'estat inicial com si el grup portés 3 setmanes funcionant.
  diari       Cada dia a les 7:30 (Europe/Madrid): passa les preguntes d'ahir al seu àmbit,
              els dilluns neteja els àmbits i publica les preguntes d'avui.
  neteja      Deixa cada àmbit amb les preguntes més recents (compte d'administració).
  comprovar   Valida el banc de preguntes i mostra l'estat.
  descripcio  Posa a la descripció del grup el text de textos/descripcio.txt (màx. 255 caràcters).
  titol       Posa al grup el títol de textos/titol.txt (màx. 128 caràcters; cal el permís de canviar
              la informació del grup).
  canal_configurar  Comprova que el bot és administrador del canal i crea al grup l'enllaç d'invitació «Canal».
  canal_descripcio  Posa a la descripció del canal el text de textos/canal_descripcio.txt (cal el permís
                    de canviar la informació del canal).
  canal_titol       Posa al canal el títol de textos/canal_titol.txt (màx. 128 caràcters; mateix permís).
  canal_presentacio Publica i fixa al canal el missatge de presentació (textos/canal_presentacio.html).

Canal públic (opcional): si la variable TELEGRAM_CANAL té el @usuari del canal, l'acció diari hi publica
cada dia una pregunta reciclada del grup (sense explicació) amb un botó a la resposta del grup, i els dilluns
un resum. Cicles de 5: quan n'hi ha 5, el 6è dia s'esborren totes i es torna a començar amb 1.

Secrets (GitHub Actions): TELEGRAM_BOT_TOKEN; per a la neteja dels dilluns,
TG_ADMIN_API_ID, TG_ADMIN_API_HASH i TG_ADMIN_SESSION (compte d'administració d'Oposclau).
Mai s'escriuen al codi, al repositori ni als registres.
"""
import datetime as dt
import html
import json
import os
import re
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

from . import full

ARREL = Path(__file__).resolve().parent.parent
BANC = ARREL / "preguntes" / "banc.json"
ESTAT = ARREL / "estat" / "estat.json"
TEXTOS = ARREL / "textos"
TZ = ZoneInfo("Europe/Madrid")
XAT = os.environ.get("TELEGRAM_CHAT", "@oposclau_mossos")
CANAL = os.environ.get("TELEGRAM_CANAL", "").strip()  # @usuari del canal públic; buit = sense canal

AMBITS = ["A", "B", "C", "D"]
# Icona de cada àmbit: es fa servir al títol de les preguntes i a la icona del topic.
ICONES = {"A": "📚", "B": "🏛", "C": "🚓", "D": "📰"}
# Si Telegram no ofereix una icona de topic, es prova la següent d'aquesta llista.
ALTERNATIVES = {"🚓": ["👮‍♂️", "🚓", "🚗"]}
MINIM = {"A": 7, "B": 7, "C": 7, "D": 3}  # el dilluns cada àmbit es queda amb aquestes
DIES_D = {0, 2, 4}  # dilluns, dimecres i divendres
HORA_MINIMA = dt.time(7, 25)

TOPICS = [
    # clau, nom, emoji de la icona, tancat (només admins hi escriuen)
    ("dia", "Pregunta del dia", "📝", True),
    ("A", "Àmbit A · Coneixements de l'entorn", "📚", True),
    ("B", "Àmbit B · Institucional", "🏛", True),
    ("C", "Àmbit C · Seguretat i policia", "🚓", True),
    ("D", "Àmbit D · Actualitat", "📰", True),
    ("info", "Informació oficial", "📌", True),
    ("xat", "Xat lliure", "💬", False),
]
# Missatge fixat a cada topic: les normes i la benvinguda van fixades al Xat lliure.
FIXATS = {"info": "info", "xat": "normes"}
COLORS = [0x6FB9F0, 0xFFD67E, 0xCB86DB, 0x8EEE98, 0xFF93B2, 0xFB6F5F]


# ---------------------------------------------------------------- Telegram Bot API
class Telegram:
    def __init__(self, token):
        self.url = f"https://api.telegram.org/bot{token}/"
        self.darrer = 0.0

    def __call__(self, metode, **params):
        # Telegram limita a ~20 missatges per minut en un grup: espaiem les crides.
        espera = 3.2 - (time.time() - self.darrer)
        if espera > 0 and metode.startswith(("send", "copy")):
            time.sleep(espera)
        for intent in range(6):
            try:
                r = requests.post(self.url + metode, json=params, timeout=60)
            except requests.ConnectionError as err:
                # Connexió tallada abans de rebre resposta: es torna a provar.
                print(f"Avís: {metode}: connexió tallada ({err.__class__.__name__}), reintent {intent + 1}")
                time.sleep(5 * (intent + 1))
                continue
            dades = r.json()
            if dades.get("ok"):
                if metode.startswith(("send", "copy")):
                    self.darrer = time.time()
                return dades["result"]
            if r.status_code == 429:
                time.sleep(dades.get("parameters", {}).get("retry_after", 5) + 1)
                continue
            raise RuntimeError(f"{metode}: {dades.get('description')}")
        raise RuntimeError(f"{metode}: massa reintents")


def bot():
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        sys.exit("Falta el secret TELEGRAM_BOT_TOKEN")
    return Telegram(token)


# ---------------------------------------------------------------- estat i banc
def llegir_estat():
    if ESTAT.exists():
        return json.loads(ESTAT.read_text(encoding="utf-8"))
    return {"xat_id": None, "topics": {}, "publicades": [], "usades": [], "comptador": {}, "darrer_diari": None}


def desar_estat(e):
    ESTAT.parent.mkdir(exist_ok=True)
    ESTAT.write_text(json.dumps(e, ensure_ascii=False, indent=1), encoding="utf-8")


def llegir_banc():
    """Banc mestre de Google Sheets (àrea 14); si no està connectat, preguntes/banc.json."""
    ses = full.sessio()
    if ses is None:
        return json.loads(BANC.read_text(encoding="utf-8"))
    try:
        banc = full.llegir(ses)
        print(f"Banc mestre: {len(banc)} preguntes llegides del full de càlcul.")
        errors = [e for e in validar(banc) if not e.startswith(tuple(p["id"] + ":" for p in banc if p.get("estat") != "aprovada"))]
        if errors:
            dolentes = {e.split(":")[0] for e in errors}
            banc = [p for p in banc if p["id"] not in dolentes]
            avisar("Preguntes aprovades del banc mestre que el bot no pot publicar:\n- " + "\n- ".join(errors))
        return banc
    except Exception as err:  # el full no respon: es publica igualment amb la còpia del repositori
        avisar(f"No s'ha pogut llegir el banc mestre de Google Sheets ({err}). "
               "S'ha fet servir preguntes/banc.json.")
        return json.loads(BANC.read_text(encoding="utf-8"))


def anotar_full(registres):
    ses = full.sessio()
    if ses is None or not registres:
        return
    try:
        print(f"Full de càlcul: {full.anotar(ses, registres)} preguntes anotades com a publicades.")
    except Exception as err:
        avisar(f"No s'ha pogut anotar al banc mestre l'ús a Telegram ({err}).")


def validar(banc):
    errors = []
    for p in banc:
        cap = f"📝 Àmbit {p['ambit']} · {p['ambit']}.999\n"
        if len(cap + p["enunciat"]) > 300:
            errors.append(f"{p['id']}: enunciat massa llarg (màx. 300 amb la capçalera)")
        if len(p["opcions"]) != 4:
            errors.append(f"{p['id']}: calen 4 opcions")
        for o in p["opcions"]:
            if len("A) " + o) > 100:
                errors.append(f"{p['id']}: opció massa llarga (màx. 97): {o[:40]}…")
        if p["correcta"] not in "ABCD":
            errors.append(f"{p['id']}: correcta ha de ser A, B, C o D")
        if p["ambit"] not in AMBITS:
            errors.append(f"{p['id']}: àmbit desconegut")
    return errors


def disponibles(banc, estat, ambit):
    usades = set(estat["usades"])
    return [p for p in banc if p["ambit"] == ambit and p.get("estat") == "aprovada" and p["id"] not in usades]


def avui():
    return dt.datetime.now(TZ).date()


# ---------------------------------------------------------------- publicació
def text_resposta(p):
    lletra = p["correcta"]
    opcio = p["opcions"]["ABCD".index(lletra)]
    cos = (
        f"✅ Correcta: {lletra}) {html.escape(opcio)}\n\n"
        f"💡 {html.escape(p['explicacio'])}\n\n"
        f"📖 Font: {html.escape(p['font'])}"
    )
    return f"🔒 <b>Resposta</b> (toca per veure-la)\n<tg-spoiler>{cos}</tg-spoiler>"


def publicar(tg, estat, p, topic, data):
    amb = p["ambit"]
    num = estat["comptador"].get(amb, 0) + 1
    estat["comptador"][amb] = num
    enquesta, resposta = enviar(tg, estat, p, topic, num)
    estat["usades"].append(p["id"])
    estat["publicades"].append(
        {"id": p["id"], "ambit": amb, "num": num, "topic": topic, "data": data.isoformat(),
         "enquesta": enquesta, "resposta": resposta}
    )


def enviar(tg, estat, p, topic, num):
    """Envia el qüestionari i, a sota, la resposta en spoiler. Retorna els dos message_id."""
    amb = p["ambit"]
    enquesta = tg(
        "sendPoll",
        chat_id=estat["xat_id"],
        message_thread_id=estat["topics"][topic],
        question=f"{ICONES[amb]} Àmbit {amb} · {amb}.{num}\n{p['enunciat']}",
        options=[{"text": f"{l}) {o}"} for l, o in zip("ABCD", p["opcions"])],
        type="quiz",
        correct_option_id="ABCD".index(p["correcta"]),
        is_anonymous=True,
    )
    resposta = tg(
        "sendMessage",
        chat_id=estat["xat_id"],
        message_thread_id=estat["topics"][topic],
        text=text_resposta(p),
        parse_mode="HTML",
        reply_parameters={"message_id": enquesta["message_id"]},
    )
    return enquesta["message_id"], resposta["message_id"]


def traslladar(tg, estat, reg):
    """Copia una pregunta de «Pregunta del dia» al seu àmbit i esborra l'original (té menys de 48 h)."""
    xat, desti = estat["xat_id"], estat["topics"][reg["ambit"]]
    nova = tg("copyMessage", chat_id=xat, from_chat_id=xat, message_id=reg["enquesta"], message_thread_id=desti)
    nova_resp = tg("copyMessage", chat_id=xat, from_chat_id=xat, message_id=reg["resposta"],
                   message_thread_id=desti, reply_parameters={"message_id": nova["message_id"]})
    for m in (reg["resposta"], reg["enquesta"]):
        try:
            tg("deleteMessage", chat_id=xat, message_id=m)
        except RuntimeError as err:
            print(f"Avís: no s'ha pogut esborrar {m}: {err}")
    reg.update(topic=reg["ambit"], enquesta=nova["message_id"], resposta=nova_resp["message_id"])


def preguntes_del_dia(banc, estat, data):
    ambits = ["A", "B", "C"] + (["D"] if data.weekday() in DIES_D else [])
    tria, falten = [], []
    for a in ambits:
        lliures = disponibles(banc, estat, a)
        if lliures:
            tria.append(lliures[0])
        else:
            falten.append(a)
    if falten:
        avisar(f"El {data.isoformat()} no s'han pogut publicar preguntes dels àmbits {', '.join(falten)}: "
               "no en queden d'aprovades al banc (àrea 14).")
    return tria


# ---------------------------------------------------------------- canal públic
# El grup té temes i no pot ser el grup de comentaris del canal: el canal porta al grup amb botons.
PEU_CANAL = "Saps per què? La resposta explicada i la font són al grup 👇"


def enllac_grup(thread, missatge=None):
    usuari = XAT.lstrip("@")
    return f"https://t.me/{usuari}/{thread}" + (f"/{missatge}" if missatge else "")


def botons_canal(estat, reg):
    """Botó a la resposta de la pregunta dins el grup i botó per entrar-hi amb l'enllaç «Canal»."""
    files = []
    if reg:  # si la pregunta ja s'ha esborrat del grup (neteja dels dilluns), només queda el botó d'entrar
        files.append([{"text": "✅ Resposta explicada i font al grup",
                       "url": enllac_grup(estat["topics"][reg["topic"]], reg["resposta"])}])
    files.append([{"text": "👥 Entra al grup gratuït", "url": estat["canal"]["invitacio"]}])
    return {"inline_keyboard": files}


def canal_a_punt(estat):
    if not CANAL:
        return False
    if not estat.get("canal", {}).get("invitacio"):
        avisar("El canal no està configurat: cal llançar l'acció canal_configurar (amb el vistiplau d'un soci).")
        return False
    return True


CICLE_CANAL = 5  # el canal acumula 5 preguntes; el 6è dia s'esborren totes i comença un cicle nou


def canal_triar(estat, data):
    """Tria una pregunta reciclada: una que ja ha sortit al grup (abans d'avui) i que encara hi és,
    perquè el botó porti a la resposta. Rotació A, B, C; s'evita repetir les que ja han sortit al canal."""
    ja_al_canal = set(estat["canal"].get("usades", []))
    ja_al_canal |= {c["id"] for c in estat["canal"].get("publicades", [])}
    al_grup = [r for r in estat["publicades"] if r["topic"] in AMBITS and r["data"] < data.isoformat()]
    recents = lambda regs: sorted(regs, key=lambda r: (r["data"], r["num"]), reverse=True)
    ambit = "ABC"[data.toordinal() % 3]
    for candidats in (
        [r for r in al_grup if r["ambit"] == ambit and r["id"] not in ja_al_canal],
        [r for r in al_grup if r["id"] not in ja_al_canal],
    ):
        if candidats:
            return recents(candidats)[0]
    return None


def canal_esborrar(tg, estat, ids):
    """Esborra missatges del canal. Prova amb el bot; el que el bot no pugui esborrar (Telegram limita
    els bots a missatges de menys de 48 h) ho esborra el compte d'administració. Retorna els pendents."""
    canal, pendents = estat["canal"], []
    for m in ids:
        try:
            tg("deleteMessage", chat_id=canal["id"], message_id=m)
        except RuntimeError as err:
            if "not found" in str(err):
                continue  # ja no hi és (esborrat a mà)
            pendents.append(m)
    if not pendents:
        return []
    api_id, api_hash, sessio = (os.environ.get(k) for k in ("TG_ADMIN_API_ID", "TG_ADMIN_API_HASH", "TG_ADMIN_SESSION"))
    if not (api_id and api_hash and sessio):
        return pendents
    try:
        from telethon.sync import TelegramClient
        from telethon.sessions import StringSession

        with TelegramClient(StringSession(sessio), int(api_id), api_hash) as client:
            client.delete_messages(CANAL if CANAL.startswith("@") else canal["id"], pendents)
        return []
    except Exception as err:
        print(f"Avís: el compte d'administració no ha pogut esborrar al canal: {err}")
        return pendents


def canal_nou_cicle(tg, estat):
    """El 6è dia: esborra les 5 preguntes del cicle anterior (i les que havien quedat pendents)."""
    canal = estat["canal"]
    cicle = canal["cicle"]
    ids = cicle["missatges"] + canal.get("pendents_esborrar", [])
    pendents = canal_esborrar(tg, estat, ids)
    esborrats = set(ids) - set(pendents)
    canal["publicades"] = [c for c in canal.get("publicades", []) if c["missatge"] not in esborrats]
    canal["pendents_esborrar"] = pendents
    if pendents:
        avisar("Canal: no s'han pogut esborrar aquestes preguntes del cicle anterior (missatges "
               f"{', '.join(map(str, pendents))}). Cal que el compte d'administració sigui administrador del canal "
               "amb permís per esborrar missatges, o esborrar-les a mà. Es tornarà a provar al cicle següent.")
    print(f"Canal: cicle nou; esborrades {len(esborrats)} preguntes del cicle anterior.")
    canal["cicle"] = {"inici": None, "missatges": []}


def canal_pregunta(tg, estat, banc, data):
    """Publica al canal 1 pregunta reciclada del grup, com a qüestionari sense explicació.
    Cicles de 5: dia 1, 1 pregunta; ... dia 5, 5 preguntes; dia 6, s'esborren i es torna a començar."""
    avui_s = data.isoformat()
    canal = estat["canal"]
    if canal.get("darrera") == avui_s:
        return
    if "cicle" not in canal:  # primer cop: les preguntes que ja hi ha al canal formen el cicle actual
        anteriors = canal.get("publicades", [])
        canal["cicle"] = {"inici": anteriors[0]["data"] if anteriors else None,
                          "missatges": [c["missatge"] for c in anteriors]}
    reg = canal_triar(estat, data)
    if not reg:
        avisar(f"Canal: el {avui_s} no hi ha cap pregunta del grup per reciclar.")
        return
    p = next((q for q in banc if q["id"] == reg["id"]), None)
    if not p:
        avisar(f"Canal: no s'ha trobat la pregunta {reg['id']} al banc.")
        return
    if len(canal["cicle"]["missatges"]) >= CICLE_CANAL:
        canal_nou_cicle(tg, estat)
        desar_estat(estat)
    m = tg(
        "sendPoll",
        chat_id=canal["id"],
        question=f"{ICONES[reg['ambit']]} Àmbit {reg['ambit']} · {reg['ambit']}.{reg['num']}\n{p['enunciat']}",
        options=[{"text": f"{l}) {o}"} for l, o in zip("ABCD", p["opcions"])],
        type="quiz",
        correct_option_id="ABCD".index(p["correcta"]),
        is_anonymous=True,
        explanation=PEU_CANAL,
        reply_markup=botons_canal(estat, reg),
    )
    canal.setdefault("publicades", []).append({"id": reg["id"], "data": avui_s, "missatge": m["message_id"],
                                               "enllac": f"{reg['topic']}/{reg['resposta']}"})
    canal.setdefault("usades", []).append(reg["id"])
    canal["cicle"]["missatges"].append(m["message_id"])
    canal["cicle"]["inici"] = canal["cicle"]["inici"] or avui_s
    canal["darrera"] = avui_s
    print(f"Canal: {reg['id']} (dia {len(canal['cicle']['missatges'])} de {CICLE_CANAL} del cicle).")


def canal_actualitzar_botons(tg, estat):
    """Quan una pregunta canvia de tema o s'esborra del grup, el botó del canal ha de seguir funcionant."""
    actuals = {r["id"]: r for r in estat["publicades"]}
    for c in estat["canal"].get("publicades", []):
        reg = actuals.get(c["id"])
        clau = f"{reg['topic']}/{reg['resposta']}" if reg else "-"
        if c.get("enllac") == clau:
            continue
        try:
            tg("editMessageReplyMarkup", chat_id=estat["canal"]["id"], message_id=c["missatge"],
               reply_markup=botons_canal(estat, reg))
            c["enllac"] = clau
        except RuntimeError as err:
            if "not modified" in str(err):
                c["enllac"] = clau
            else:
                print(f"Avís: canal, botó del missatge {c['missatge']}: {err}")


def canal_resum(tg, estat, data):
    """Els dilluns: resum de la setmana passada amb el botó per entrar al grup."""
    canal = estat["canal"]
    if canal.get("darrer_resum") == data.isoformat():
        return
    inici = (data - dt.timedelta(days=7)).isoformat()
    setmana = [r for r in estat["publicades"] if inici <= r["data"] < data.isoformat()]
    if not setmana:
        return
    per_ambit = {a: len([r for r in setmana if r["ambit"] == a]) for a in AMBITS}
    linies = "\n".join(f"{ICONES[a]} Àmbit {a}: {n} preguntes" for a, n in per_ambit.items() if n)
    text = (f"📅 <b>La setmana passada al grup</b>: {len(setmana)} preguntes tipus examen, "
            f"totes amb la resposta explicada i la font de la Guia d'estudi.\n\n{linies}\n\n"
            "Cada dia a les 7:30, preguntes noves. Gratuït i en català.")
    tg("sendMessage", chat_id=canal["id"], text=text, parse_mode="HTML",
       reply_markup={"inline_keyboard": [[{"text": "👥 Entra al grup gratuït", "url": canal["invitacio"]}]]})
    canal["darrer_resum"] = data.isoformat()


def canal_diari(tg, estat, banc, data):
    """Part del canal de l'acció diari. Si falla, avisa però no atura la publicació del grup."""
    if not canal_a_punt(estat):
        return
    try:
        canal_actualitzar_botons(tg, estat)
        if data.weekday() == 0:
            canal_resum(tg, estat, data)
        canal_pregunta(tg, estat, banc, data)
    except Exception as err:
        avisar(f"Canal: no s'ha pogut publicar ({err}).")
    desar_estat(estat)


# ---------------------------------------------------------------- avisos (issues de GitHub)
def avisar(missatge):
    print(f"AVÍS: {missatge}")
    repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GH_TOKEN")
    if not (repo and token):
        return
    requests.post(
        f"https://api.github.com/repos/{repo}/issues",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
        json={"title": f"Telegram: {missatge[:80]}", "body": missatge, "labels": ["avis-telegram"]},
        timeout=30,
    )


def comprovar_existencies(banc, estat):
    # Avisa si queden menys de 2 setmanes de preguntes en algun àmbit.
    minims = {"A": 14, "B": 14, "C": 14, "D": 6}
    falten = [f"{a}: {len(disponibles(banc, estat, a))}" for a in AMBITS if len(disponibles(banc, estat, a)) < minims[a]]
    if falten:
        avisar("Queden poques preguntes aprovades sense publicar (" + ", ".join(falten) +
               "). Cal afegir-ne al banc (àrea 14).")


# ---------------------------------------------------------------- neteja amb el compte d'administració
def neteja(estat):
    """Deixa cada àmbit amb les MINIM preguntes més recents. Els missatges tenen més de 48 h,
    i un bot no els pot esborrar: ho fa el compte d'administració d'Oposclau (Telethon)."""
    sobrants = []
    for a in AMBITS:
        regs = sorted([r for r in estat["publicades"] if r["topic"] == a], key=lambda r: (r["data"], r["num"]))
        sobrants += regs[: max(0, len(regs) - MINIM[a])]
    if not sobrants:
        print("Neteja: res a esborrar.")
        return
    api_id, api_hash, sessio = (os.environ.get(k) for k in ("TG_ADMIN_API_ID", "TG_ADMIN_API_HASH", "TG_ADMIN_SESSION"))
    if not (api_id and api_hash and sessio):
        avisar(f"Neteja del dilluns pendent: falten els secrets del compte d'administració ({len(sobrants)} preguntes per esborrar).")
        return
    from telethon.sync import TelegramClient
    from telethon.sessions import StringSession

    ids = [m for r in sobrants for m in (r["enquesta"], r["resposta"])]
    with TelegramClient(StringSession(sessio), int(api_id), api_hash) as client:
        client.delete_messages(XAT if XAT.startswith("@") else estat["xat_id"], ids)
    esborrats = {r["id"] for r in sobrants}
    estat["publicades"] = [r for r in estat["publicades"] if not (r["id"] in esborrats and r["topic"] != "dia")]
    print(f"Neteja: esborrades {len(sobrants)} preguntes.")


# ---------------------------------------------------------------- accions
def configurar():
    tg, estat = bot(), llegir_estat()
    xat = tg("getChat", chat_id=XAT)
    if not xat.get("is_forum"):
        sys.exit("El grup no té els temes (topics) activats.")
    estat["xat_id"] = xat["id"]
    try:
        icones = {s.get("emoji"): s["custom_emoji_id"] for s in tg("getForumTopicIconStickers")}
    except RuntimeError:
        icones = {}
    for i, (clau, nom, emoji, tancat) in enumerate(TOPICS):
        if clau in estat["topics"]:
            continue
        params = {"chat_id": xat["id"], "name": nom}
        emoji = next((e for e in ALTERNATIVES.get(emoji, [emoji]) if e in icones), emoji)
        if emoji in icones:
            params["icon_custom_emoji_id"] = icones[emoji]
        else:
            params["name"] = f"{emoji} {nom}"
            params["icon_color"] = COLORS[i % len(COLORS)]
        t = tg("createForumTopic", **params)
        estat["topics"][clau] = t["message_thread_id"]
        desar_estat(estat)
        if clau in FIXATS:
            fixar_text(tg, xat["id"], t["message_thread_id"], FIXATS[clau])
        if tancat:
            tg("closeForumTopic", chat_id=xat["id"], message_thread_id=t["message_thread_id"])
    try:
        tg("hideGeneralForumTopic", chat_id=xat["id"])
    except RuntimeError as err:
        print(f"Avís: {err}")
    desar_estat(estat)
    print("Configuració feta:", json.dumps(estat["topics"]))


def fixar_text(tg, xat_id, thread, nom):
    text = (TEXTOS / f"{nom}.html").read_text(encoding="utf-8")
    m = tg("sendMessage", chat_id=xat_id, message_thread_id=thread,
           text=text, parse_mode="HTML", link_preview_options={"is_disabled": True})
    tg("pinChatMessage", chat_id=xat_id, message_id=m["message_id"], disable_notification=True)


def icones():
    """Posa a cada topic la icona que toca i treu l'emoji del nom (p. ex. a l'Àmbit C)."""
    tg, estat = bot(), llegir_estat()
    disponibles = {s.get("emoji"): s["custom_emoji_id"] for s in tg("getForumTopicIconStickers")}
    print("Icones disponibles:", " ".join(e for e in disponibles if e))
    for clau, nom, emoji, _ in TOPICS:
        if clau not in estat["topics"]:
            continue
        triat = next((e for e in ALTERNATIVES.get(emoji, [emoji]) if e in disponibles), None)
        if not triat:
            print(f"{nom}: no hi ha cap icona disponible, es deixa igual.")
            continue
        try:
            tg("editForumTopic", chat_id=estat["xat_id"], message_thread_id=estat["topics"][clau],
               name=nom, icon_custom_emoji_id=disponibles[triat])
            print(f"{nom}: icona {triat}")
        except RuntimeError as err:
            if "TOPIC_NOT_MODIFIED" not in str(err):
                raise
            print(f"{nom}: ja era correcte")


def republicar():
    """Esborra les preguntes publicades (només si són de les últimes 48 h) i torna a fer l'arrencada."""
    tg, estat = bot(), llegir_estat()
    ids = [m for r in estat["publicades"] for m in (r["enquesta"], r["resposta"])]
    for i in range(0, len(ids), 100):
        tg("deleteMessages", chat_id=estat["xat_id"], message_ids=ids[i:i + 100])
    estat.update(publicades=[], usades=[], comptador={}, darrer_diari=None)
    desar_estat(estat)
    print(f"Esborrats {len(ids)} missatges.")
    arrencada()


def corregir():
    """Corregeix preguntes ja publicades amb el text actual del banc.

    CORREGIR_RESPOSTES: ids separats per comes; s'edita la resposta (spoiler), sense perdre res.
    CORREGIR_ENQUESTES: ids separats per comes; Telegram no deixa editar un qüestionari, així que
    es publica de nou al mateix tema i amb el mateix número (es perden els vots) i s'esborra l'antic.
    Un bot només pot esborrar missatges de menys de 48 h: si no pot, ho avisa i cal esborrar-lo a mà.
    """
    ids = lambda k: [i.strip() for i in os.environ.get(k, "").split(",") if i.strip()]
    respostes, enquestes = ids("CORREGIR_RESPOSTES"), ids("CORREGIR_ENQUESTES")
    if not respostes and not enquestes:
        sys.exit("Cal indicar CORREGIR_RESPOSTES o CORREGIR_ENQUESTES.")
    tg, estat, banc = bot(), llegir_estat(), {p["id"]: p for p in llegir_banc()}
    regs = {r["id"]: r for r in estat["publicades"]}
    falten = [i for i in respostes + enquestes if i not in regs or i not in banc]
    if falten:
        sys.exit(f"No es troben publicades o al banc: {', '.join(falten)}")
    xat, pendents = estat["xat_id"], []
    for i in enquestes:
        reg, p = regs[i], banc[i]
        velles = (reg["enquesta"], reg["resposta"])
        enquesta, resposta = enviar(tg, estat, p, reg["topic"], reg["num"])
        reg.update(enquesta=enquesta, resposta=resposta)
        desar_estat(estat)
        for m in velles:
            try:
                tg("deleteMessage", chat_id=xat, message_id=m)
            except RuntimeError as err:
                pendents.append(m)
                print(f"Avís: no s'ha pogut esborrar {m}: {err}")
        print(f"{i}: qüestionari tornat a publicar ({reg['topic']}, {reg['ambit']}.{reg['num']}).")
    for i in respostes:
        if i in enquestes:
            continue
        try:
            tg("editMessageText", chat_id=xat, message_id=regs[i]["resposta"], text=text_resposta(banc[i]),
               parse_mode="HTML")
            print(f"{i}: resposta editada.")
        except RuntimeError as err:
            if "not modified" not in str(err):
                raise
            print(f"{i}: la resposta ja era correcta.")
    if enquestes and canal_a_punt(estat):
        canal_actualitzar_botons(tg, estat)
    desar_estat(estat)
    if pendents:
        avisar("Correcció de preguntes: el bot no ha pogut esborrar aquests missatges antics del grup "
               f"(cal fer-ho a mà amb el compte d'administració): {', '.join(map(str, pendents))}")


def informacio():
    """Publica o actualitza l'índex i les fitxes del tema «Informació oficial» (textos/info/).

    Cada fitxa és un missatge propi: si ja existeix, s'edita; si no, es publica. L'índex
    (missatge fixat) enllaça a cada fitxa. Els PDF de fitxers.json es pugen sota la seva fitxa.
    """
    tg, estat = bot(), llegir_estat()
    xat, tema = estat["xat_id"], estat["topics"]["info"]
    info = estat.setdefault("info", {})
    carpeta = TEXTOS / "info"
    fitxes = sorted(f for f in carpeta.glob("*.html") if not f.name.startswith("00_"))
    fitxers = json.loads((carpeta / "fitxers.json").read_text(encoding="utf-8"))
    opcions = {"parse_mode": "HTML", "link_preview_options": {"is_disabled": True}}

    def edita(mid, text):
        try:
            tg("editMessageText", chat_id=xat, message_id=mid, text=text, **opcions)
        except RuntimeError as err:
            if "not modified" not in str(err):
                raise

    if "index" not in info:
        # L'índex nou substitueix el missatge fixat antic del tema.
        try:
            tg("unpinAllForumTopicMessages", chat_id=xat, message_thread_id=tema)
        except RuntimeError as err:
            print(f"Avís en desfixar el tema: {err}")
        info["index"] = tg("sendMessage", chat_id=xat, message_thread_id=tema,
                           text="📌 Informació oficial", **opcions)["message_id"]
        desar_estat(estat)

    for f in fitxes:
        text = f.read_text(encoding="utf-8")
        if f.stem in info:
            edita(info[f.stem], text)
        else:
            info[f.stem] = tg("sendMessage", chat_id=xat, message_thread_id=tema, text=text,
                              **opcions)["message_id"]
            desar_estat(estat)
            for i, doc in enumerate(fitxers.get(f.stem, [])):
                r = requests.get(doc["url"], timeout=120)
                r.raise_for_status()
                time.sleep(3.2)
                res = requests.post(tg.url + "sendDocument", timeout=300, data={
                    "chat_id": xat, "message_thread_id": tema, "caption": doc["text"]},
                    files={"document": (doc["nom"], r.content, "application/pdf")}).json()
                if not res.get("ok"):
                    raise RuntimeError(f"sendDocument: {res.get('description')}")
                info[f"{f.stem}_pdf{i + 1}"] = res["result"]["message_id"]
                desar_estat(estat)

    usuari = XAT.lstrip("@")
    linies = []
    for n, f in enumerate(fitxes, 1):
        primera = f.read_text(encoding="utf-8").splitlines()[0]
        titol = html.unescape(re.sub(r"<[^>]+>", "", primera)).strip()
        linies.append(f'{n}. <a href="https://t.me/{usuari}/{tema}/{info[f.stem]}">{html.escape(titol)}</a>')
    index = (carpeta / "00_index.html").read_text(encoding="utf-8")
    index = index.replace("{INDEX}", "\n".join(linies)).replace("{DATA}", avui().strftime("%d/%m/%Y"))
    edita(info["index"], index)
    try:
        tg("pinChatMessage", chat_id=xat, message_id=info["index"], disable_notification=True)
    except RuntimeError as err:
        print(f"Avís en fixar l'índex: {err}")
    desar_estat(estat)
    print("Informació oficial actualitzada:", json.dumps(info))


def reorganitzar():
    """Elimina el topic antic "Normes i benvinguda" i fixa les normes al Xat lliure."""
    tg, estat = bot(), llegir_estat()
    if "normes" not in estat["topics"]:
        print("No hi ha topic de normes: res a fer.")
        return
    fixar_text(tg, estat["xat_id"], estat["topics"]["xat"], "normes")
    tg("deleteForumTopic", chat_id=estat["xat_id"], message_thread_id=estat["topics"].pop("normes"))
    desar_estat(estat)
    print("Normes fixades al Xat lliure i topic de normes eliminat.")


def arrencada():
    """Estat de dimecres com si el grup portés 3 setmanes funcionant:
    A, B i C amb 9 preguntes (setmana passada + dilluns i dimarts), D amb 4, i les 4 d'avui."""
    tg, estat, banc = bot(), llegir_estat(), llegir_banc()
    if estat["publicades"]:
        sys.exit("L'arrencada ja s'ha fet.")
    data_avui = avui()
    dilluns = data_avui - dt.timedelta(days=data_avui.weekday())
    inici = dilluns - dt.timedelta(days=7)
    dies = [inici + dt.timedelta(days=i) for i in range((data_avui - inici).days)]
    for a in AMBITS:
        dies_a = [d for d in dies if a != "D" or d.weekday() in DIES_D]
        for d in dies_a:
            publicar(tg, estat, disponibles(banc, estat, a)[0], a, d)
            desar_estat(estat)
    for p in preguntes_del_dia(banc, estat, data_avui):
        publicar(tg, estat, p, "dia", data_avui)
        desar_estat(estat)
    estat["darrer_diari"] = data_avui.isoformat()
    desar_estat(estat)
    print("Arrencada feta.")


def diari():
    ara = dt.datetime.now(TZ)
    estat = llegir_estat()
    if estat.get("darrer_diari") == ara.date().isoformat():
        print("Avui ja s'ha fet la publicació.")
        return
    if ara.time() < HORA_MINIMA and os.environ.get("FORCAR") != "1":
        print(f"Encara no són les 7:30 a Madrid ({ara:%H:%M}).")
        return
    if not estat.get("xat_id") or not estat.get("darrer_diari"):
        print("El grup encara no està configurat i arrencat: no es publica res.")
        return
    tg, banc = bot(), llegir_banc()
    for reg in [r for r in estat["publicades"] if r["topic"] == "dia" and r["data"] < ara.date().isoformat()]:
        traslladar(tg, estat, reg)
        desar_estat(estat)
    if ara.weekday() == 0:
        neteja(estat)
        desar_estat(estat)
    for p in preguntes_del_dia(banc, estat, ara.date()):
        publicar(tg, estat, p, "dia", ara.date())
        desar_estat(estat)
    estat["darrer_diari"] = ara.date().isoformat()
    desar_estat(estat)
    canal_diari(tg, estat, banc, ara.date())
    anotar_full([r for r in estat["publicades"] if r["topic"] == "dia" and r["data"] == ara.date().isoformat()])
    if ara.weekday() == 3:  # els dijous, avís d'existències
        comprovar_existencies(banc, estat)
    print("Publicació diària feta.")


def comprovar():
    banc, estat = llegir_banc(), llegir_estat()
    errors = validar(banc)
    for e in errors:
        print("ERROR", e)
    for a in AMBITS:
        al_grup = len([r for r in estat["publicades"] if r["topic"] == a])
        print(f"Àmbit {a}: {al_grup} al grup, {len(disponibles(banc, estat, a))} pendents al banc")
    print("Pregunta del dia:", len([r for r in estat["publicades"] if r["topic"] == "dia"]))
    if errors:
        sys.exit(1)


def verificar_info():
    """Comprova el missatge fixat del grup i si queden missatges just abans de l'índex (sense modificar-ne cap)."""
    tg, estat = bot(), llegir_estat()
    xat, index = estat["xat_id"], estat["info"]["index"]
    fixat = tg("getChat", chat_id=xat).get("pinned_message", {})
    print("Darrer missatge fixat:", fixat.get("message_id"), "tema", fixat.get("message_thread_id"),
          "·", (fixat.get("text") or "")[:40].replace("\n", " "))
    for mid in range(index - 8, index):
        try:
            tg("editMessageReplyMarkup", chat_id=xat, message_id=mid, reply_markup={"inline_keyboard": []})
            print(mid, "existeix (del bot)")
        except RuntimeError as err:
            m = str(err)
            estat_m = "no existeix" if "not found" in m else ("existeix (del bot)" if "not modified" in m else m)
            print(mid, estat_m)


def permisos():
    """Deixa escriure els membres només al Xat lliure: tanca la resta de temes i el General."""
    tg, estat = bot(), llegir_estat()
    xat = estat["xat_id"]

    def prova(nom, metode, **p):
        try:
            tg(metode, chat_id=xat, **p)
            print(f"{nom}: fet ({metode})")
        except RuntimeError as err:
            m = str(err)
            print(f"{nom}: {'ja estava així' if 'NOT_MODIFIED' in m.upper() else m}")

    for clau, nom, _, tancat in TOPICS:
        tid = estat["topics"][clau]
        prova(nom, "closeForumTopic" if tancat else "reopenForumTopic", message_thread_id=tid)
    prova("General", "closeGeneralForumTopic")
    # Els membres no poden crear, reobrir ni editar temes, ni fixar ni canviar la informació del grup.
    actuals = tg("getChat", chat_id=xat).get("permissions", {})
    nous = {k: v for k, v in actuals.items() if k.startswith("can_") and k != "can_edit_tag"}
    nous.update(can_manage_topics=False, can_pin_messages=False, can_change_info=False)
    if nous != {k: actuals.get(k) for k in nous}:
        tg("setChatPermissions", chat_id=xat, permissions=nous, use_independent_chat_permissions=True)
        print("Permisos dels membres corregits")
    xatinfo = tg("getChat", chat_id=xat)
    print("Permisos dels membres:", json.dumps(xatinfo.get("permissions", {})))
    jo = tg("getMe")
    m = tg("getChatMember", chat_id=xat, user_id=jo["id"])
    print("Bot:", m.get("status"), "· gestionar temes:", m.get("can_manage_topics"), "· fixar:", m.get("can_pin_messages"))


def descripcio(fitxer="descripcio.txt", xat_nom=None):
    """Posa la descripció del grup (Informació del grup) amb el text de textos/descripcio.txt."""
    tg = bot()
    text = (TEXTOS / fitxer).read_text(encoding="utf-8").strip()
    if not text or len(text) > 255:
        sys.exit(f"La descripció ha de tenir entre 1 i 255 caràcters (ara en té {len(text)}).")
    xat = tg("getChat", chat_id=xat_nom or XAT)
    if (xat.get("description") or "").strip() == text:
        print("La descripció ja és aquesta; no cal canviar-la.")
        return
    tg("setChatDescription", chat_id=xat["id"], description=text)
    print(f"Descripció actualitzada ({len(text)} caràcters):", text)


def titol(fitxer="titol.txt", xat_nom=None):
    """Posa el títol del grup (o del xat indicat) amb el text de textos/<fitxer> (màx. 128 caràcters)."""
    tg = bot()
    text = (TEXTOS / fitxer).read_text(encoding="utf-8").strip()
    if not text or len(text) > 128:
        sys.exit(f"El títol ha de tenir entre 1 i 128 caràcters (ara en té {len(text)}).")
    xat = tg("getChat", chat_id=xat_nom or XAT)
    if (xat.get("title") or "").strip() == text:
        print("El títol ja és aquest; no cal canviar-lo.")
        return
    print("Títol anterior:", xat.get("title"))
    tg("setChatTitle", chat_id=xat["id"], title=text)
    print(f"Títol actualitzat ({len(text)} caràcters):", text)


def canal_titol():
    """Posa el títol del canal amb el text de textos/canal_titol.txt."""
    if not CANAL:
        sys.exit("Falta la variable TELEGRAM_CANAL (@usuari del canal).")
    titol("canal_titol.txt", CANAL)


def canal_configurar():
    """Comprova el canal i el bot com a administrador, i crea al grup l'enllaç d'invitació «Canal»."""
    if not CANAL:
        sys.exit("Falta la variable TELEGRAM_CANAL (@usuari del canal).")
    tg, estat = bot(), llegir_estat()
    canal = tg("getChat", chat_id=CANAL)
    if canal.get("type") != "channel":
        sys.exit(f"{CANAL} no és un canal.")
    jo = tg("getMe")
    m = tg("getChatMember", chat_id=canal["id"], user_id=jo["id"])
    print("Canal:", canal.get("title"), "·", CANAL, "· bot:", m.get("status"),
          "· publicar:", m.get("can_post_messages"), "· editar:", m.get("can_edit_messages"),
          "· esborrar:", m.get("can_delete_messages"))
    if m.get("status") != "administrator" or not m.get("can_post_messages") or not m.get("can_edit_messages"):
        sys.exit("El bot ha de ser administrador del canal amb permís per publicar i editar missatges.")
    dades = estat.setdefault("canal", {})
    dades["id"] = canal["id"]
    if not dades.get("invitacio"):
        enllac = tg("createChatInviteLink", chat_id=estat["xat_id"] or XAT, name="Canal")
        dades["invitacio"] = enllac["invite_link"]
    desar_estat(estat)
    print("Enllaç d'invitació «Canal» del grup:", dades["invitacio"])
    print("Descripció actual del canal:", (canal.get("description") or "(cap)"))


def canal_presentacio():
    """Publica i fixa al canal el missatge de presentació (textos/canal_presentacio.html)."""
    tg, estat = bot(), llegir_estat()
    if not CANAL or not estat.get("canal", {}).get("invitacio"):
        sys.exit("Primer cal llançar l'acció canal_configurar.")
    canal = estat["canal"]
    text = (TEXTOS / "canal_presentacio.html").read_text(encoding="utf-8").strip()
    teclat = {"inline_keyboard": [[{"text": "👥 Entra al grup gratuït", "url": canal["invitacio"]}]]}
    if canal.get("presentacio"):
        tg("editMessageText", chat_id=canal["id"], message_id=canal["presentacio"], text=text, parse_mode="HTML",
           link_preview_options={"is_disabled": True}, reply_markup=teclat)
        print("Presentació del canal actualitzada.")
        return
    m = tg("sendMessage", chat_id=canal["id"], text=text, parse_mode="HTML",
           link_preview_options={"is_disabled": True}, reply_markup=teclat)
    tg("pinChatMessage", chat_id=canal["id"], message_id=m["message_id"], disable_notification=True)
    canal["presentacio"] = m["message_id"]
    desar_estat(estat)
    print("Presentació del canal publicada i fixada.")


if __name__ == "__main__":
    accions = {"configurar": configurar, "reorganitzar": reorganitzar, "informacio": informacio, "icones": icones, "republicar": republicar, "arrencada": arrencada, "diari": diari,
               "neteja": lambda: (lambda e: (neteja(e), desar_estat(e)))(llegir_estat()), "comprovar": comprovar, "verificar_info": verificar_info, "permisos": permisos,
               "descripcio": descripcio, "canal_configurar": canal_configurar, "canal_presentacio": canal_presentacio,
               "canal_descripcio": lambda: descripcio("canal_descripcio.txt", CANAL or sys.exit("Falta TELEGRAM_CANAL.")),
               "titol": titol, "canal_titol": canal_titol, "corregir": corregir}
    accio = sys.argv[1] if len(sys.argv) > 1 else "diari"
    if accio not in accions:
        sys.exit(f"Acció desconeguda: {accio}")
    accions[accio]()
