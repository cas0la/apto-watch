"""Converte o JSON bruto da coleta assistida (objetos dos portais) no formato do `--ingest`.

O Chrome só junta os objetos que vêm no payload das buscas; a tradução fica aqui, versionada e testada.

Uso:
  python3 -I scripts/converte_coleta.py vivareal coleta/raw/vivareal-raw-AAAA-MM-DD.json coleta/vivareal-AAAA-MM-DD.json
  python3 -I scripts/converte_coleta.py olx coleta/raw/olx-raw-AAAA-MM-DD.json coleta/olx-AAAA-MM-DD.json [coleta/raw/olx-det-AAAA-MM-DD.json]

O quarto argumento do OLX é opcional: {listId: {"seller": ..., "desc": ...}} lido das páginas dos anúncios.
"""
from __future__ import annotations

import json
import re
import sys

# Códigos de amenities.values do VivaReal, traduzidos para o quadro de itens da página.
AM = {
    "PETS_ALLOWED": "Aceita animais", "FURNISHED": "Mobiliado", "KITCHEN": "Cozinha", "PARTY_HALL": "Salão de festas",
    "INTERCOM": "Interfone", "SERVICE_AREA": "Área de serviço", "ELEVATOR": "Elevador", "AIR_CONDITIONING": "Ar-condicionado",
    "BARBECUE_GRILL": "Churrasqueira", "PLAYGROUND": "Playground", "GATED_COMMUNITY": "Condomínio fechado",
    "BALCONY": "Varanda", "GARAGE": "Garagem", "POOL": "Piscina", "KITCHEN_CABINETS": "Armário na cozinha",
    "CARETAKER": "Zelador", "GYM": "Academia", "ELECTRONIC_GATE": "Portão eletrônico", "GOURMET_SPACE": "Espaço gourmet",
    "LAUNDRY": "Lavanderia", "GARDEN": "Jardim", "CONCIERGE_24H": "Portaria 24h", "GAMES_ROOM": "Salão de jogos",
    "DINNER_ROOM": "Sala de jantar", "AMERICAN_KITCHEN": "Cozinha americana", "BATHROOM_CABINETS": "Armário no banheiro",
    "SPORTS_COURT": "Quadra", "BLINDEX_BOX": "Box blindex", "BICYCLES_PLACE": "Bicicletário", "GOURMET_BALCONY": "Varanda gourmet",
    "CHILDRENS_POOL": "Piscina infantil", "SAFETY_CIRCUIT": "Circuito de segurança", "INTERNET_ACCESS": "Internet",
    "TOYS_PLACE": "Brinquedoteca", "WATCHMAN": "Vigia", "CINEMA": "Cinema", "PORCELAIN": "Porcelanato",
    "PLANNED_FURNITURE": "Móveis planejados", "INTEGRATED_ENVIRONMENTS": "Ambientes integrados",
    "BARBECUE_BALCONY": "Churrasqueira na varanda", "MOUNTAIN_VIEW": "Vista para a montanha", "DISABLED_ACCESS": "Acessibilidade",
    "SECURITY_CAMERA": "Câmeras de segurança", "COPA": "Copa", "BUILTIN_WARDROBE": "Armário embutido",
    "SEA_VIEW": "Vista para o mar", "RECEPTION": "Recepção", "LAVABO": "Lavabo", "STOVE": "Fogão", "CABLE_TV": "TV a cabo",
    "BACKYARD": "Quintal", "CLOSET": "Closet", "NATURAL_VENTILATION": "Ventilação natural", "COWORKING": "Coworking",
    "SAUNA": "Sauna", "FITNESS_ROOM": "Sala de ginástica", "BEDROOM_WARDROBE": "Armário nos quartos", "ALARM_SYSTEM": "Alarme",
    "GAS_SHOWER": "Chuveiro a gás", "HOME_OFFICE": "Home office", "PET_SPACE": "Espaço pet", "HEATED_POOL": "Piscina aquecida",
    "FREEZER": "Freezer", "LARGE_WINDOW": "Janela grande", "SERVICE_ENTRANCE": "Entrada de serviço", "GOURMET_KITCHEN": "Cozinha gourmet",
    "LARGE_KITCHEN": "Cozinha grande", "DEPOSIT": "Depósito", "HEATING": "Aquecimento", "FIREPLACE": "Lareira",
    "PANTRY": "Despensa", "DECK": "Deck", "SPA": "Spa", "PRIVATE_POOL": "Piscina privativa", "ADULT_POOL": "Piscina",
    "COOKER": "Cooktop", "SEMI_OLYMPIC_POOL": "Piscina semiolímpica", "SERVICE_BATHROOM": "Banheiro de serviço",
}
# Itens de entorno ou de construção que não dizem nada útil no quadro.
AM_FORA = {"NEAR_SCHOOL", "NEAR_PUBLIC_TRANSPORT", "NEAR_ACCESS_ROADS", "NEAR_SHOPPING_CENTER", "NEAR_HOSPITAL",
           "PAVED_STREET", "ESSENTIAL_PUBLIC_SERVICES", "NUMBER_OF_FLOORS", "STAIR", "ENTRANCE_HALL", "LARGE_ROOM",
           "EXTERIOR_VIEW", "SQUARE", "GREEN_SPACE", "GRASS", "COLD_FLOOR", "DIVIDERS", "TREE_CLIMBING", "RECREATION_AREA"}


def _v(x):
    """O payload marca vazio como "$undefined"."""
    return None if x in (None, "", "$undefined") or (isinstance(x, str) and x.startswith("$undefined")) else x


def _first(x):
    if isinstance(x, list):
        x = x[0] if x else None
    return _v(x)


def _int(x) -> int:
    x = _first(x)
    try:
        return int(float(str(x).replace(",", "."))) if x is not None else 0
    except ValueError:
        return int(re.sub(r"\D", "", str(x)) or 0)


def vivareal(o: dict) -> dict:
    rent_p = next((p for p in (o.get("prices") or {}).get("rental", []) or []), None) \
        if isinstance((o.get("prices") or {}).get("rental"), list) else (o.get("prices") or {}).get("rental") or {}
    a = o.get("address") or {}
    am = o.get("amenities") or {}
    street = ", ".join(x for x in [_v(a.get("street")), _v(a.get("streetNumber"))] if x) or None
    bairro, cidade = _v(a.get("neighborhood")), _v(a.get("city"))
    labels = []
    # period DAILY/WEEKLY = temporada: o rótulo leva "diária", que o criteria.temporada reconhece.
    if str(rent_p.get("period") or "MONTHLY").upper() not in ("MONTHLY", "$UNDEFINED"):
        labels.append("Aluguel por diária" if str(rent_p.get("period")).upper() == "DAILY" else "Aluguel de temporada")
    andar = _int(am.get("unitFloor"))
    if andar:
        labels.append(f"{andar}º andar")
    for c in am.get("values") or []:
        if c in AM_FORA:
            continue
        labels.append(AM.get(c) or c.replace("_", " ").capitalize())
    co = (a.get("coordinates") or {}) if not a.get("isApproximateLocation") else {}
    imgs = o.get("images") or []
    hashes = []
    for im in imgs if isinstance(imgs, list) else []:
        s = json.dumps(im) if not isinstance(im, str) else im
        hashes += re.findall(r"vr-listing/([a-f0-9]{32})/", s)
    href = _v(o.get("href")) or ""
    url = ("https://www.vivareal.com.br" + href if href.startswith("/") else href).split("?")[0]
    iptu = _int(rent_p.get("iptu"))
    out = {
        "id": str(o["id"]), "source": "vivareal", "url": url or f"https://www.vivareal.com.br/imovel/x-id-{o['id']}/",
        "anunciante": _v(o.get("adv")), "title": _v(o.get("title")),
        "rent": _int(rent_p.get("value") or rent_p.get("price")), "cond": _int(rent_p.get("condominium") or rent_p.get("condominiumFee")),
        "iptu": f"R$ {iptu}" if iptu else None,
        "area": _int(am.get("usableAreas")), "quartos": _int(am.get("bedrooms")), "banheiros": _int(am.get("bathrooms")),
        "vagas": _int(am.get("parkingSpaces")), "bairro": bairro, "cidade": cidade, "street": street,
        "addr": " - ".join(x for x in [street, ", ".join(y for y in [bairro, cidade] if y)] if x) + " - SC",
        "lat": co.get("latitude"), "lon": co.get("longitude"),
        "descricao": _v(o.get("description")), "amenities": list(dict.fromkeys(labels)),
        "photos": [f"https://resizedimgs.vivareal.com/img/vr-listing/{h}/f.webp?action=fit-in&dimension=800x600"
                   for h in dict.fromkeys(hashes)][:30],
    }
    return {k: v for k, v in out.items() if v not in (None, "", [])}


def olx(a: dict, det: dict | None = None) -> dict:
    p = {x.get("name"): x.get("value") for x in a.get("properties") or []}
    n = lambda s: int(re.sub(r"\D", "", str(s or "")) or 0)  # noqa: E731
    det = det or {}
    anun = det.get("seller") or ("Particular" if a.get("professionalAd") is False else None)
    if a.get("professionalAd") is False:
        anun = "Particular"
    out = {
        "id": f"olx-{a['listId']}", "source": "olx", "url": str(a.get("url") or "").split("?")[0], "title": a.get("subject"),
        "rent": n(a.get("priceValue")), "cond": n(p.get("condominio")), "anunciante": anun,
        "area": n(p.get("size")), "quartos": n(p.get("rooms")), "banheiros": n(p.get("bathrooms")), "vagas": n(p.get("garage_spaces")),
        "bairro": (a.get("locationDetails") or {}).get("neighbourhood"), "cidade": (a.get("locationDetails") or {}).get("municipality"),
        "amenities": [s.strip() for s in str(p.get("re_features") or "").split(",") if s.strip()],
        "photos": [x.get("original") for x in a.get("images") or [] if x.get("original")][:30],
        "descricao": det.get("desc"),
    }
    return {k: v for k, v in out.items() if v not in (None, "", [])}


def main(argv: list[str]) -> int:
    src, raw, dst = argv[1], argv[2], argv[3]
    data = json.load(open(raw, encoding="utf-8"))
    items = list(data.values()) if isinstance(data, dict) else data
    if src == "vivareal":
        rows = [vivareal(o) for o in items]
    else:
        dets = json.load(open(argv[4], encoding="utf-8")) if len(argv) > 4 else {}
        rows = [olx(a, dets.get(str(a["listId"]))) for a in items]
    json.dump(rows, open(dst, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{len(rows)} anúncios em {dst}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
