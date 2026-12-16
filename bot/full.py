"""Lectura i escriptura del banc mestre (Google Sheets, àrea 14).

El bot llegeix la pestanya «Preguntes» del full 2026-12-16_Mossos_Banc-de-preguntes_v1
amb un compte de servei de Google (secret GOOGLE_SA_JSON) i, quan publica una pregunta,
n'omple les columnes «Telegram · data» i «Telegram · núm.».
"""
import json
import os

FULL_ID = os.environ.get("BANC_FULL_ID", "1Ll2R75XRsl6y69fDCzhrbmPdxKmImq5wKqwo0oswW6M")
PESTANYA = "Preguntes"
API = "https://sheets.googleapis.com/v4/spreadsheets/"
FILA_CAPCALERA = 2  # la fila 1 són els blocs; la 2, els noms dels camps


def sessio():
    """Sessió autenticada amb el compte de servei, o None si no hi ha secret."""
    dades = os.environ.get("GOOGLE_SA_JSON", "").strip()
    if not dades:
        return None
    from google.oauth2 import service_account
    from google.auth.transport.requests import AuthorizedSession
    creds = service_account.Credentials.from_service_account_info(
        json.loads(dades), scopes=["https://www.googleapis.com/auth/spreadsheets"])
    return AuthorizedSession(creds)


def _lletra(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _files(ses):
    r = ses.get(API + FULL_ID + "/values/" + f"{PESTANYA}!A{FILA_CAPCALERA}:AZ", timeout=60)
    r.raise_for_status()
    return files_de(r.json().get("values", []))


def files_de(valors):
    """valors: files del rang Preguntes!A2:AM (la primera és la capçalera)."""
    capcalera = [c.strip() for c in valors[0]]
    files = []
    for n, fila in enumerate(valors[1:], start=FILA_CAPCALERA + 1):
        fila = fila + [""] * (len(capcalera) - len(fila))
        files.append((n, dict(zip(capcalera, (str(v).strip() for v in fila)))))
    return capcalera, files


def llegir(ses):
    """Retorna les preguntes del full en el format intern del bot."""
    return convertir(_files(ses)[1])


def convertir(files):
    banc = []
    for _, f in files:
        if not f.get("ID"):
            continue
        apta = f.get("Apta Telegram", "Sí") == "Sí"
        banc.append({
            "id": f["ID"],
            "ambit": f.get("Àmbit", ""),
            "tema": f.get("Tema", ""),
            "enunciat": f.get("Enunciat", ""),
            "opcions": [f.get(f"Opció {l}", "") for l in "ABCD"],
            "correcta": f.get("Correcta", "").upper(),
            "explicacio": f.get("Explicació", ""),
            "font": f.get("Font (text)") or f.get("Document font", ""),
            "estat": f.get("Estat", "") if apta else "no apta",
        })
    return banc


def anotar(ses, registres):
    """Omple «Telegram · data» i «Telegram · núm.» de les preguntes publicades."""
    capcalera, files = _files(ses)
    col_data = _lletra(capcalera.index("Telegram · data"))
    col_num = _lletra(capcalera.index("Telegram · núm."))
    fila_de = {f["ID"]: n for n, f in files if f.get("ID")}
    dades = []
    for reg in registres:
        n = fila_de.get(reg["id"])
        if n:
            dades.append({"range": f"{PESTANYA}!{col_data}{n}", "values": [[reg["data"]]]})
            dades.append({"range": f"{PESTANYA}!{col_num}{n}", "values": [[f"{reg['ambit']}.{reg['num']}"]]})
    if dades:
        r = ses.post(API + FULL_ID + "/values:batchUpdate",
                     json={"valueInputOption": "USER_ENTERED", "data": dades}, timeout=60)
        r.raise_for_status()
    return len(dades) // 2
