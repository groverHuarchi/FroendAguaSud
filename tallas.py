"""
Consulta de tallas por consola.

Instalar:  pip install requests beautifulEsoup4
Ejecutar:  python tallas_consola.py
Escribe un codigo (ej: 3411509G) y muestra las tallas disponibles. Escribe 'salir' para terminar.
"""
import re
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

# ------------------------------------------------------------ DATOS
BASE = "http://aq.coreva.com.bo/aquarella"
LOGIN_URL = f"{BASE}/Aquarella/Control/LoginForm.aspx"
STOCK_URL = f"{BASE}/Aquarella/Logistica/stockForm.aspx"
USUARIO = "agente_call_center"
CLAVE = "123"

SHOW_QTY = True  # True: "30 (9 pares)". False: solo "30".
# ---------------------------------------------------------------------

session = requests.Session()
session.headers["User-Agent"] = "Mozilla/5.0"


def hidden_fields(soup):
    return {i["name"]: i.get("value", "")
            for i in soup.select("input[type=hidden][name]")}


def login():
    """Detecta solo los campos del formulario de login (usuario, clave, boton)."""
    r = session.get(LOGIN_URL, timeout=20)
    soup = BeautifulSoup(r.text, "html.parser")
    form = soup.find("form")
    if form is None:
        raise RuntimeError("No encontre el formulario de login en " + LOGIN_URL)

    pwd = form.find("input", {"type": "password"})
    if pwd is None:
        raise RuntimeError("No encontre el campo de contrasena en el login.")

    user = None  # el ultimo campo de texto antes de la contrasena
    for inp in form.find_all("input"):
        if inp is pwd:
            break
        if (inp.get("type") or "text").lower() == "text" and inp.get("name"):
            user = inp
    if user is None:
        raise RuntimeError("No encontre el campo de usuario en el login.")

    data = hidden_fields(form)
    data[user["name"]] = USUARIO
    data[pwd["name"]] = CLAVE

    btn = (form.find("input", {"type": "submit"})
           or form.find("input", {"type": "image"})
           or form.find("button"))
    if btn is not None and btn.get("name"):
        if (btn.get("type") or "").lower() == "image":
            data[btn["name"] + ".x"] = "1"
            data[btn["name"] + ".y"] = "1"
        else:
            data[btn["name"]] = btn.get("value", "")

    action = urljoin(r.url, form.get("action") or "")
    session.post(action, data=data, timeout=20)


def parse_stock(html):
    """Devuelve {color: {talla: pares}} sumando todas las tiendas, o None si no hay tabla."""
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table", id="ContentPlaceHolder1_gvStock")
    if table is None:
        return None
    rows = table.find_all("tr")
    heads = [th.get_text(strip=True) for th in rows[0].find_all("th")]
    i0 = heads.index("Color") + 1
    i1 = heads.index("Cantidad")

    # Hay encabezados repetidos (dos columnas "33"): se leen por posicion.
    labels, seen = [], {}
    for h in heads[i0:i1]:
        seen[h] = seen.get(h, 0) + 1
        labels.append(h if seen[h] == 1 else f"{h} (2)")

    result = {}
    for tr in rows[1:]:
        tds = [td.get_text(strip=True) for td in tr.find_all("td")]
        if len(tds) <= i1 or tds[0].upper().startswith("TOTAL"):
            continue
        color = tds[3]
        for label, val in zip(labels, tds[i0:i1]):
            try:
                n = int(val)
            except ValueError:
                continue
            if n > 0:
                result.setdefault(color, {})
                result[color][label] = result[color].get(label, 0) + n
    return result


def consultar_stock(codigo):
    for _ in range(2):  # si la sesion no sirve, vuelve a iniciar sesion
        page = session.get(STOCK_URL, timeout=20)
        soup = BeautifulSoup(page.text, "html.parser")
        if soup.find(id="ContentPlaceHolder1_TxtItem") is None:
            login()
            continue
        data = hidden_fields(soup)
        data["ctl00$ContentPlaceHolder1$TxtItem"] = codigo
        data["ctl00$ContentPlaceHolder1$btConsult"] = "Consultar"
        resp = session.post(STOCK_URL, data=data, timeout=30)
        result = parse_stock(resp.text)
        if result is not None:
            return result
        if "ContentPlaceHolder1_TxtItem" in resp.text:
            return {}  # la pagina cargo pero no hay resultados
        login()
    raise RuntimeError("No se pudo consultar el sistema (revisa usuario y clave).")


def sort_key(t):
    m = re.match(r"\d+", t)
    return (0, int(m.group())) if m else (1, t)


def mostrar(codigo, stock):
    if not stock:
        print(f"\nNo hay tallas disponibles para {codigo.upper()} (o el codigo no existe).\n")
        return
    print(f"\nCodigo {codigo.upper()}")
    for color, tallas in stock.items():
        items = [f"{t} ({tallas[t]} pares)" if SHOW_QTY else t
                 for t in sorted(tallas, key=sort_key)]
        print(f"  {color}: tallas disponibles -> " + ", ".join(items))
    print()


def main():
    print("Consulta de tallas. Escribe 'salir' para terminar.")
    while True:
        codigo = input("Codigo del zapato: ").strip()
        if codigo.lower() in ("salir", "exit", "q"):
            break
        if not re.fullmatch(r"[0-9A-Za-z]{5,12}", codigo):  # sin comodines (%, _)
            print("Codigo no valido. Ejemplo: 3411509G\n")
            continue
        try:
            mostrar(codigo, consultar_stock(codigo))
        except Exception as e:
            print(f"Error: {e}\n")


if __name__ == "__main__":
    main()

