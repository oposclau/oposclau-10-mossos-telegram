"""Sincronització del banc mestre (Google Sheets) amb el repositori, sense claus de Google.

La fa cada matí una tasca programada de Claude, que llegeix el full amb el seu connector:
  1. Descarrega el full com a .xlsx (o desa el rang Preguntes!A2:AM en un JSON) i executa:
       python -m bot.sincronitza fitxer.xlsx
  2. L'script reescriu preguntes/banc.json amb el contingut del full i escriu a
     estat/anotacions.json les cel·les «Telegram · data» i «Telegram · núm.» que cal omplir.
"""
import json
import sys
from pathlib import Path

from . import full

ARREL = Path(__file__).resolve().parent.parent


def _text(v):
    if v is None:
        return ""
    if hasattr(v, "strftime"):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def llegir_fitxer(fitxer):
    if str(fitxer).endswith(".xlsx"):
        import openpyxl
        full_xl = openpyxl.load_workbook(fitxer, read_only=True, data_only=True)[full.PESTANYA]
        return [[_text(v) for v in fila]
                for fila in full_xl.iter_rows(min_row=full.FILA_CAPCALERA, values_only=True)]
    valors = json.loads(Path(fitxer).read_text(encoding="utf-8"))
    return valors.get("values", []) if isinstance(valors, dict) else valors


def main(fitxer):
    valors = llegir_fitxer(fitxer)
    capcalera, files = full.files_de(valors)
    banc = full.convertir(files)
    if len(banc) < 10:
        sys.exit(f"El full només té {len(banc)} preguntes: no es toca banc.json.")
    (ARREL / "preguntes" / "banc.json").write_text(
        json.dumps(banc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    estat = json.loads((ARREL / "estat" / "estat.json").read_text(encoding="utf-8"))
    primera = {}
    for r in estat["publicades"]:
        primera.setdefault(r["id"], r)
    col_data = full._lletra(capcalera.index("Telegram · data"))
    col_num = full._lletra(capcalera.index("Telegram · núm."))
    anotacions = []
    for n, f in files:
        r = primera.get(f.get("ID"))
        if r and not f.get("Telegram · data"):
            anotacions.append({"rang": f"{full.PESTANYA}!{col_data}{n}:{col_num}{n}",
                               "valors": [[r["data"], f"{r['ambit']}.{r['num']}"]]})
    (ARREL / "estat" / "anotacions.json").write_text(
        json.dumps(anotacions, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    aprovades = sum(1 for p in banc if p["estat"] == "aprovada")
    print(f"banc.json: {len(banc)} preguntes ({aprovades} aprovades i aptes). "
          f"Cel·les per anotar al full: {len(anotacions)}.")


if __name__ == "__main__":
    main(sys.argv[1])
