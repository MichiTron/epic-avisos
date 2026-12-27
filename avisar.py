"""Avisa al celular (ntfy) de cada juego gratis nuevo de Epic Games.

python avisar.py        envía los avisos pendientes; necesita la variable NTFY_TOPIC
python avisar.py test   comprueba la lógica sin red
"""
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone

API = "https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions?locale=es-ES&country=US&allowCountries=US"
TIENDA = "https://store.epicgames.com/es-ES/"
COLOMBIA = timezone(timedelta(hours=-5))
# ntfy guarda los mensajes 12 horas: con una ventana menor, su propio historial evita avisos repetidos.
VENTANA = timedelta(hours=10)


def pedir(url, datos=None):
    for intento in range(4):
        try:
            with urllib.request.urlopen(url, data=datos, timeout=15) as r:
                return r.read().decode()
        except OSError:
            if intento == 3:
                raise
            time.sleep(10)


def nuevos(datos, ahora):
    """Avisos de las ofertas gratis que empezaron dentro de la ventana."""
    avisos = []
    for e in datos["data"]["Catalog"]["searchStore"]["elements"]:
        paginas = (e.get("offerMappings") or []) + ((e.get("catalogNs") or {}).get("mappings") or [])
        slug = paginas[0]["pageSlug"] if paginas else (e.get("productSlug") or "").removesuffix("/home").strip("[]")
        for grupo in (e.get("promotions") or {}).get("promotionalOffers") or []:
            for o in grupo["promotionalOffers"]:
                inicio = datetime.fromisoformat(o["startDate"])
                if o["discountSetting"]["discountPercentage"] == 0 and inicio <= ahora < inicio + VENTANA:
                    fin = datetime.fromisoformat(o["endDate"]).astimezone(COLOMBIA)
                    avisos.append({"title": "Juego gratis en Epic",
                                   "message": f"{e['title']}: reclámalo antes del {fin:%d/%m a las %H:%M}",
                                   "click": TIENDA + (f"p/{slug}" if slug else "free-games")})
    return avisos


def main():
    canal = os.environ["NTFY_TOPIC"]
    historial = pedir(f"https://ntfy.sh/{canal}/json?poll=1&since=12h").splitlines()
    enviados = {json.loads(linea).get("message") for linea in historial}
    pendientes = [a for a in nuevos(json.loads(pedir(API)), datetime.now(timezone.utc)) if a["message"] not in enviados]
    for aviso in pendientes:
        pedir("https://ntfy.sh/", json.dumps({"topic": canal, "tags": ["video_game"], **aviso}).encode())
        print("Enviado:", aviso["message"])
    if not pendientes:
        print("Nada nuevo que avisar")


def test():
    def oferta(pct, inicio, **extra):
        return {"title": "Juego", "promotions": {"promotionalOffers": [{"promotionalOffers": [
            {"startDate": inicio, "endDate": "2026-12-27T16:00:00.000Z",
             "discountSetting": {"discountPercentage": pct}}]}]}} | extra

    def avisa(e):
        return nuevos({"data": {"Catalog": {"searchStore": {"elements": [e]}}}},
                      datetime(2026, 12, 26, 20, tzinfo=timezone.utc))

    hoy = "2026-12-26T16:00:00.000Z"
    assert avisa(oferta(0, hoy, productSlug="juego/home")) == [{
        "title": "Juego gratis en Epic", "message": "Juego: reclámalo antes del 27/12 a las 11:00",
        "click": "https://store.epicgames.com/es-ES/p/juego"}]
    assert avisa(oferta(0, hoy, productSlug="[]"))[0]["click"].endswith("/free-games")
    assert avisa(oferta(0, hoy, offerMappings=[{"pageSlug": "otro"}]))[0]["click"].endswith("/p/otro")
    assert not avisa(oferta(50, hoy)), "rebajado no es gratis"
    assert not avisa(oferta(0, "2026-12-26T09:00:00.000Z")), "fuera de la ventana ya se avisó"
    assert not avisa(oferta(0, "2026-12-26T21:00:00.000Z")), "aún no empieza"
    assert not avisa({"title": "x", "promotions": None})
    print("ok")


if __name__ == "__main__":
    test() if sys.argv[1:] == ["test"] else main()
