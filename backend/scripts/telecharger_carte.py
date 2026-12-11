"""Fond de carte de la wilaya de Béjaïa hébergé sur le serveur local (D3, anomalie AN-05) : plus aucun appel à
Internet depuis l'interface pour afficher les cartes.

Extrait, une fois et avec Internet, la zone de la wilaya d'une carte Protomaps (données OpenStreetMap, licence ODbL),
et l'écrit dans frontend/public/cartes/bejaia.pmtiles. L'interface lit ce fichier sur le serveur local.

    pip install pmtiles
    python scripts/telecharger_carte.py                 # dernière carte publiée par Protomaps
    python scripts/telecharger_carte.py 20261117        # carte d'un jour donné (AAAAMMJJ)

Les cartes de Protomaps sont faites pour être extraites ainsi (https://docs.protomaps.com/basemaps/downloads) ;
le serveur de tuiles d'OpenStreetMap, lui, interdit le téléchargement en masse.
"""

import http.client
import json
import math
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

# Wilaya de Béjaïa (avec une petite marge) : ouest, sud, est, nord.
BBOX = (4.15, 36.25, 5.55, 36.98)
ZOOM_MAX = 14  # au-delà, l'interface agrandit les tuiles du niveau 14
SOURCE = "https://build.protomaps.com/{jour}.pmtiles"
ENTETES = {"User-Agent": "cadm-carte/1.0"}
CIBLE = Path(__file__).resolve().parents[2] / "frontend" / "public" / "cartes" / "bejaia.pmtiles"


def _tuiles_de_la_zone():
    ouest, sud, est, nord = BBOX
    for z in range(ZOOM_MAX + 1):
        n = 2**z

        def x_de(lon: float) -> int:
            return min(n - 1, int((lon + 180) / 360 * n))

        def y_de(lat: float) -> int:
            r = math.radians(lat)
            return min(n - 1, int((1 - math.asinh(math.tan(r)) / math.pi) / 2 * n))

        for x in range(x_de(ouest), x_de(est) + 1):
            for y in range(y_de(nord), y_de(sud) + 1):
                yield z, x, y


def _source_du_jour(jour: str | None) -> str:
    jours = [jour] if jour else [(date.today() - timedelta(days=d)).strftime("%Y%m%d") for d in range(0, 10)]
    for j in jours:
        url = SOURCE.format(jour=j)
        try:
            urllib.request.urlopen(urllib.request.Request(url, method="HEAD", headers=ENTETES), timeout=30)
            return url
        except urllib.error.HTTPError:
            continue  # pas de carte ce jour-là
        except (urllib.error.URLError, OSError) as erreur:
            raise SystemExit(f"Protomaps injoignable : {erreur}") from None
    raise SystemExit("Aucune carte Protomaps trouvée pour ces dates.")


def main() -> None:
    try:
        from pmtiles.tile import Compression, deserialize_directory, deserialize_header, find_tile, zxy_to_tileid
        from pmtiles.writer import Writer
    except ImportError:
        raise SystemExit("Installez d'abord la bibliothèque : pip install pmtiles") from None

    url = _source_du_jour(sys.argv[1] if len(sys.argv) > 1 else None)
    print(f"Source : {url}")

    def octets(offset: int, longueur: int) -> bytes:
        for essai in range(5):
            try:
                req = urllib.request.Request(url, headers={**ENTETES, "Range": f"bytes={offset}-{offset + longueur - 1}"})
                with urllib.request.urlopen(req, timeout=60) as r:
                    donnees = r.read()
                if len(donnees) == longueur:
                    return donnees
            except (urllib.error.URLError, http.client.HTTPException, OSError):
                pass  # connexion coupée, réponse incomplète, SSL… : on réessaie
            time.sleep(2 * (essai + 1))
        raise SystemExit("Réseau indisponible pendant le téléchargement.")

    entete = deserialize_header(octets(0, 127))

    @lru_cache(maxsize=4096)
    def repertoire(offset: int, longueur: int):
        return deserialize_directory(octets(offset, longueur))

    def tuile(zxy):
        tile_id = zxy_to_tileid(*zxy)
        offset, longueur = entete["root_offset"], entete["root_length"]
        for _ in range(4):
            trouve = find_tile(repertoire(offset, longueur), tile_id)
            if trouve is None:
                return tile_id, None
            if trouve.run_length == 0:
                offset, longueur = entete["leaf_directory_offset"] + trouve.offset, trouve.length
            else:
                return tile_id, octets(entete["tile_data_offset"] + trouve.offset, trouve.length)
        return tile_id, None

    zxys = list(_tuiles_de_la_zone())
    print(f"{len(zxys)} tuiles à lire (niveaux 0 à {ZOOM_MAX}) …")
    # Les répertoires sont lus d'abord (une seule fois), puis les tuiles en parallèle.
    for zxy in zxys[:50]:
        tuile(zxy)
    with ThreadPoolExecutor(max_workers=8) as pool:
        resultats = [r for r in pool.map(tuile, zxys) if r[1] is not None]
    resultats.sort(key=lambda r: r[0])

    CIBLE.parent.mkdir(parents=True, exist_ok=True)
    meta_source = {}
    try:
        meta_source = json.loads(__import__("gzip").decompress(octets(entete["metadata_offset"], entete["metadata_length"])))
    except Exception:
        pass
    with open(CIBLE, "wb") as f:
        writer = Writer(f)
        for tile_id, donnees in resultats:
            writer.write_tile(tile_id, donnees)
        ouest, sud, est, nord = BBOX
        writer.finalize(
            {
                "tile_type": entete["tile_type"],
                "tile_compression": entete.get("tile_compression", Compression.GZIP),
                "min_lon_e7": int(ouest * 1e7),
                "min_lat_e7": int(sud * 1e7),
                "max_lon_e7": int(est * 1e7),
                "max_lat_e7": int(nord * 1e7),
                "center_zoom": 10,
                "center_lon_e7": int(4.86 * 1e7),
                "center_lat_e7": int(36.68 * 1e7),
            },
            {
                "name": "Wilaya de Béjaïa",
                "attribution": "© OpenStreetMap, Protomaps",
                "vector_layers": meta_source.get("vector_layers", []),
                "source": url,
            },
        )
    print(f"{len(resultats)} tuiles écrites dans {CIBLE} ({CIBLE.stat().st_size / 1e6:.1f} Mo).")


if __name__ == "__main__":
    main()
