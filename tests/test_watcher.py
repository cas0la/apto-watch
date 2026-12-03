"""Testes com HTML sintético que reproduz a estrutura observada nos sites em 06/11/2026.
Se os sites mudarem o HTML, estes testes continuam passando: o sinal de quebra real é o
status 'erro' ou 0 cards no `python -m watcher --dry-run`.
"""
import json

import pytest

from watcher import criteria, run as runmod
from watcher.sources import ibagy, isci, olx, quintoandar, vivareal

CRIT = {
    "max_total": 3500, "min_banheiros": 2, "min_vagas": 1,
    "regioes": {"Palhoça": {"incluir": ["Pedra Branca"]}, "São José": {"excluir": ["Areias", "Serraria"]},
                "Florianópolis": {"incluir": ["Estreito", "Centro"]}},
}

VR_CARD = """
<li data-cy="rp-property-cd"><a href="https://www.vivareal.com.br/imovel/apartamento-2-quartos-pedra-branca-id-{id}/?source=x">
<img src="https://resizedimgs.vivareal.com/img/vr-listing/{h}/foto.webp?action=fit-in">
<h2 data-cy="card-property-content">Apartamento para alugar com 70 m², 2 quartos</h2>
<div data-cy="rp-cardProperty-price-txt"><span>R$ {rent}</span><span>/mês</span><p>Cond. R$ {cond} • IPTU R$ 880</p></div>
<span data-cy="rp-cardProperty-propertyArea-txt">Tamanho do imóvel 70 m²</span>
<span data-cy="rp-cardProperty-bedroomQuantity-txt">Quantidade de quartos 2</span>
<span data-cy="rp-cardProperty-bathroomQuantity-txt">Quantidade de banheiros {ban}</span>
<span data-cy="rp-cardProperty-parkingSpacesQuantity-txt">Quantidade de vagas de garagem 1</span>
<span data-cy="rp-cardProperty-location-txt">{bairro}, {cidade}</span>
<span data-cy="rp-cardProperty-street-txt">Avenida Pedra Branca</span></a></li>"""


def vr_list(cards, n=None):
    body = "".join(VR_CARD.format(**c) for c in cards)
    return f"<html><body><h1>{n or len(cards)} Apartamentos para alugar</h1><ul>{body}</ul></body></html>"


def card(id="2914776416", rent="3.000", cond="450", ban=2, bairro="Pedra Branca", cidade="Palhoça", h="a" * 32):
    return dict(id=id, rent=rent, cond=cond, ban=ban, bairro=bairro, cidade=cidade, h=h)


def test_vivareal_list():
    items = vivareal.parse_list(vr_list([card()], n=41))
    assert len(items) == 1
    it = items[0]
    assert it["id"] == "2914776416" and it["rent"] == 3000 and it["cond"] == 450
    assert (it["area"], it["quartos"], it["banheiros"], it["vagas"]) == (70, 2, 2, 1)
    assert (it["bairro"], it["cidade"]) == ("Pedra Branca", "Palhoça")
    assert it["url"].endswith("-id-2914776416/")
    assert it["photos"][0].startswith("https://resizedimgs.vivareal.com/img/vr-listing/" + "a" * 32)
    assert vivareal.total_pages(vr_list([card()], n=41)) == 2


def test_vivareal_page_url():
    u = "https://www.vivareal.com.br/aluguel/sc/x/?banheiros=2,3,4&precoMaximo=3500"
    assert "pagina=3" in vivareal.page_url(u, 3) and "banheiros=2,3,4" in vivareal.page_url(u, 3)
    assert "pagina" not in vivareal.page_url(u, 1)


def test_vivareal_detail():
    h1, h2 = "b" * 32, "c" * 32
    html = f"""<html><body>
    <p data-testid="location-address">Rua das Siriemas, 106 - Pedra Branca, Palhoça - SC</p>
    <span data-testid="condoFee">R$ 370/mês</span><span data-testid="iptu">R$ 200</span>
    <ul data-testid="amenities-list"><li>65 m²</li><li>0 suítes</li><li>2º andar</li><li>Aceita animais</li></ul>
    <div data-testid="description-content">Apartamento com gás central e elevador.</div>
    <iframe data-testid="map-iframe" src="https://www.google.com/maps/embed/v1/place?key=K&q=-27.626673%2C-48.67825"></iframe>
    <script>self.__next_f.push([1,"{{\\"images\\":[{{\\"dangerousSrc\\":\\"-listing/{h1}/x.webp\\"}},{{\\"dangerousSrc\\":\\"vr-listing/{h2}/x.webp\\"}}],\\"monthly\\":{{\\"condo_fee\\":370,\\"price\\":2000,\\"yearly_iptu\\":200}}}}"])</script>
    </body></html>"""
    d = vivareal.parse_detail(html)
    assert d["addr"].startswith("Rua das Siriemas") and d["cond"] == 370 and d["rent"] == 2000
    assert d["iptu"] == "R$ 200" and "0 suítes" not in d["amenities"] and "Aceita animais" in d["amenities"]
    assert (d["lat"], d["lon"]) == (-27.626673, -48.67825)
    assert len(d["photos"]) == 1 or len(d["photos"]) == 2  # 'vr-listing/' precisa aparecer no caminho
    assert all("vr-listing" in p for p in d["photos"])


def test_olx_list():
    ads = [{"listId": 123, "subject": "Apto 2 quartos", "priceValue": "R$ 2.800", "url": "https://sc.olx.com.br/x-123?y=1",
            "locationDetails": {"municipality": "São José", "neighbourhood": "Barreiros"},
            "properties": [{"name": "condominio", "value": "R$ 450"}, {"name": "iptu", "value": "R$ 0"},
                           {"name": "size", "value": "70m²"}, {"name": "rooms", "value": "2"},
                           {"name": "bathrooms", "value": "2"}, {"name": "garage_spaces", "value": "1"},
                           {"name": "re_features", "value": "Aceita animais, Piscina"}],
            "images": [{"original": "https://img.olx.com.br/1.jpg"}]}]
    payload = json.dumps('0:["$","x",null,' + json.dumps({"ads": ads}, separators=(",", ":")) + "]")[1:-1]
    html = f'<html><script>self.__next_f.push([1,"{payload}"])</script></html>'
    it = olx.parse_list(html)[0]
    assert it["id"] == "olx-123" and it["rent"] == 2800 and it["cond"] == 450 and it["iptu"] is None
    assert (it["area"], it["quartos"], it["banheiros"], it["vagas"]) == (70, 2, 2, 1)
    assert it["bairro"] == "Barreiros" and it["url"] == "https://sc.olx.com.br/x-123"
    assert "pagina" not in olx.page_url("https://www.olx.com.br/a", 2) and "o=2" in olx.page_url("https://www.olx.com.br/a", 2)


@pytest.mark.parametrize("text,expected", [
    ("Não são aceitos animais de estimação.", "NAO"),
    ("Proibido pets no condomínio", "NAO"),
    ("Piso sem carpete, ótimo estado", "?"),
    ("Aceita animais", "SIM"),
    ("Apartamento amplo", "?"),
])
def test_pet(text, expected):
    assert criteria.pet_status(text)[0] == expected


def test_base_ok():
    ok = {"rent": 3000, "cond": 450, "banheiros": 2, "vagas": 1, "cidade": "Palhoça", "bairro": "Pedra Branca"}
    assert criteria.base_ok(ok, CRIT)[0]
    assert not criteria.base_ok({**ok, "cond": 600}, CRIT)[0]               # 3600 > 3500
    assert not criteria.base_ok({**ok, "bairro": "Aririú"}, CRIT)[0]         # Palhoça fora de Pedra Branca
    assert not criteria.base_ok({**ok, "cidade": "São José", "bairro": "Areias"}, CRIT)[0]
    assert criteria.base_ok({**ok, "cidade": "Sao Jose", "bairro": "Barreiros"}, CRIT)[0]
    assert not criteria.base_ok({**ok, "banheiros": 1}, CRIT)[0]
    assert not criteria.base_ok({**ok, "pet": "NAO"}, CRIT)[0]


def test_alert_match():
    l = {"rent": 2500, "cond": 400, "regiao": "São José", "bairro": "Kobrasol", "quartos": 2, "banheiros": 2, "vagas": 1, "pet": "?"}
    assert criteria.alert_match(l, {"max_total": 3000})
    assert not criteria.alert_match(l, {"max_total": 2800})
    assert not criteria.alert_match(l, {"regioes": ["Florianópolis"]})
    assert criteria.alert_match(l, {"bairros_incluir": ["kobrasol"]})
    assert not criteria.alert_match(l, {"bairros_excluir": ["Kobrasol"]})
    assert not criteria.alert_match(l, {"min_quartos": 3})
    assert not criteria.alert_match(l, {"exigir_pet": True})


# ---------- fluxo completo com fakes ----------
class FakeClient:
    def __init__(self, pages):
        self.pages = pages

    def get(self, url):
        for k, v in self.pages.items():
            if k in url:
                return v
        return "<html><h1>0</h1></html>"


class FakeStore:
    def __init__(self, existing=None, marks=None, alerts=None):
        self.rows = dict(existing or {})
        self._marks = marks or {}
        self._alerts = alerts or []
        self.history, self.updates, self.sent_keys, self.runs = [], [], set(), []

    def listings_by_id(self, ids):
        return {i: self.rows[i] for i in ids if i in self.rows}

    def listings_missing_details(self, limit, sources=None):
        return []

    def find_duplicate(self, l, key):
        for r in self.rows.values():
            if r.get("source") != l["source"] and key and runmod._street_key(r) == key and r["total"] == runmod._total(l):
                return r
        return None

    def add_alt_url(self, lid, current, item):
        self.rows[lid]["alt_urls"] = current + [item]

    def upsert_listings(self, rows):
        for r in rows:
            self.rows[r["id"]] = {**r, "total": (r.get("rent") or 0) + (r.get("cond") or 0)}

    def update_listing(self, lid, data):
        self.updates.append((lid, data))

    def add_price(self, lid, total):
        self.history.append((lid, total))

    def deactivate_stale(self, sources, before):
        self.deactivated = sources

    def marks(self):
        return self._marks

    def alerts(self):
        return self._alerts

    def sent(self, lid, aid, kind):
        return (lid, aid, kind) in self.sent_keys

    def mark_sent(self, lid, aid, kind):
        self.sent_keys.add((lid, aid, kind))

    def start_run(self, source):
        self.runs.append(source)
        return len(self.runs)

    def finish_run(self, rid, **data):
        pass


class FakeTG:
    enabled = True

    def __init__(self):
        self.msgs = []

    def send(self, text, preview=None):
        self.msgs.append(text)
        return True


def test_run_new_and_drop(monkeypatch):
    html = vr_list([card(id="1111111111", rent="3.000", cond="450"),            # novo
                    card(id="2222222222", rent="2.500", cond="400"),            # já existe, baixou de 3200 para 2900
                    card(id="3333333333", rent="2.000", cond="300", ban=1)])    # fora (1 banheiro)
    client = FakeClient({"vivareal.com.br/aluguel": html})
    monkeypatch.setattr(runmod, "PoliteClient", lambda *a, **k: client)
    monkeypatch.setattr(runmod, "fetch_details", lambda c, l: {"details_at": "x", "descricao": "Aceita animais"})
    store = FakeStore(existing={"2222222222": {"id": "2222222222", "total": 3200, "rent": 2800, "cond": 400}},
                      marks={"2222222222": {"status": "desc", "at": "2026-11-01T00:00:00+00:00"}},
                      alerts=[{"id": "A", "name": "Geral", "max_total": 3500, "avisar_reducao": True}])
    tg = FakeTG()
    cfg = {"user_agent": "t", "delay_seconds": 0, "max_pages_per_search": 1, "detail_limit": 5, "criteria": CRIT,
           "searches": [{"source": "vivareal", "url": "https://www.vivareal.com.br/aluguel/x/"}]}
    s = runmod.run(cfg, store, tg, page_url="https://x")
    assert s["new"] == 1 and s["drops"] == 1 and s["alerts"] == 2
    assert "1111111111" in store.rows and store.rows["1111111111"]["pet"] == "SIM"
    assert "3333333333" not in store.rows
    upd = dict(store.updates)["2222222222"]
    assert upd["prev_total"] == 3200 and "price_drop_at" in upd
    assert any("Novo imóvel" in m for m in tg.msgs) and any("Baixou R$ 300" in m for m in tg.msgs)
    # segunda execução não repete avisos
    s2 = runmod.run(cfg, store, tg)
    assert s2["alerts"] == 0


IBAGY_BOX = """<div class="col-xs-12 imovel-box-single" data-codigo="97691"><div class="swiper-container">
<a class="swiper-wrapper" href="https://ibagy.com.br/imovel/97691/apartamento-2-quartos-x-pedra-branca-palhoça/">
<div class="swiper-slide foto-imovel" style="background-image: url(https://rocketstatic4.com.br/media/ibagy/imo-fotos/97691/a.jpg.webp?v=1);"></div>
<div class="swiper-slide foto-imovel" data-background="https://rocketstatic4.com.br/media/ibagy/imo-fotos/97691/b.jpg.webp?v=2"></div></a></div>
<h2 class="titulo-grid">Apartamento 2 Quartos Pedra Branca 56m²</h2>
<h3>Rua dos Cravos, 220, Cidade Universitária Pedra Branca - Palhoça <font>/Sc</font> <small>BOULEVARD</small></h3>
<span class="item-price-rent">Aluguel R$ 2.200,00</span><span class="item-price-condominio">Taxa condominial Aprox. R$ 451,00</span>
<span class="item-price-iptu">IPTU Aprox. R$ 126,00</span>
<div><span>2</span><small>Quartos</small><span>1</span><small>Suíte</small><span>1</span><small>Vaga</small></div></div>"""


def test_ibagy():
    html = f"<html><body><p>60 imóveis encontrados</p>{IBAGY_BOX}</body></html>"
    it = ibagy.parse_list(html, "ibagy", {"banheiros": 2})[0]
    assert it["id"] == "ibagy-97691" and it["rent"] == 2200 and it["cond"] == 451 and it["iptu"] == "R$ 126"
    assert (it["quartos"], it["vagas"], it["banheiros"], it["area"]) == (2, 1, 2, 56)
    assert it["bairro"] == "Cidade Universitária Pedra Branca" and it["cidade"] == "Palhoça"
    assert len(it["photos"]) == 2 and ibagy.total_pages(html) == 5
    assert criteria.base_ok(it, CRIT)[0]  # 'Cidade Universitária Pedra Branca' conta como Pedra Branca


def test_quintoandar():
    data = {"props": {"pageProps": {"initialState": {"houses": {"numberOfListingsViewed": 3, "895": {
        "id": "895", "forRent": True, "rentPrice": 2490, "condoIptu": 600, "bathrooms": 2, "parkingSpots": 1, "bedrooms": 2,
        "area": 70, "neighbourhood": "Barreiros", "address": {"address": "Rua X", "city": "São José"},
        "isFurnished": True, "amenities": ["AREA_DE_SERVICO"], "installations": ["PISCINA"],
        "photos": [{"url": "https://quintoandar.com.br/img/v2/med/photo/a.jpg"}]}}}}}}
    html = f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script></html>'
    it = quintoandar.parse_list(html)[0]
    assert it["id"] == "qa-895" and it["rent"] == 2490 and it["cond"] == 600 and "Mobiliado" in it["amenities"]
    assert it["url"] == "https://www.quintoandar.com.br/imovel/895" and criteria.base_ok(it, CRIT)[0]


def test_assisted_sources_are_skipped(monkeypatch):
    calls = []
    class C:
        def get(self, url):
            calls.append(url)
            return "<html></html>"
    cfg = {"searches": [{"source": "vivareal", "modo": "assistido", "url": "https://www.vivareal.com.br/x"}]}
    seen, report = runmod.collect(cfg, C())
    assert calls == [] and report == []


def test_ingest_and_dedupe(tmp_path):
    rows = [{"id": "2914186158", "source": "vivareal", "url": "https://vr/1", "street": "Rua Recanto dos Santos, 110",
             "bairro": "Pedra Branca", "cidade": "Palhoça", "rent": 2380, "cond": 394, "banheiros": 2, "vagas": 1, "area": 65,
             "descricao": "Cozinha planejada"}]
    f = tmp_path / "coleta.json"
    f.write_text(json.dumps(rows))
    seen, report = runmod.ingest_file(str(f))
    store = FakeStore(existing={}, alerts=[])
    store.rows["ibagy-1"] = {"id": "ibagy-1", "source": "ibagy", "street": "R. Recanto dos Santos, 110", "total": 2774, "area": 65}
    cfg = {"criteria": CRIT, "detail_limit": 0}
    s = runmod.process(cfg, store, None, seen, report)
    assert s["dupes"] == 1 and s["new"] == 0
    assert store.rows["ibagy-1"]["alt_urls"] == [{"source": "vivareal", "url": "https://vr/1", "anunciante": None}]


def test_robots_blocks():
    from watcher.http import Blocked, PoliteClient
    c = PoliteClient("apto-watch/test", 0)
    rp = __import__("urllib.robotparser").robotparser.RobotFileParser()
    rp.parse(["User-agent: *", "Disallow: /"])
    c._robots["https://exemplo.com"] = rp
    with pytest.raises(Blocked):
        c.get("https://exemplo.com/aluguel")


def test_sync_message_and_gap():
    from datetime import datetime, timedelta, timezone
    from watcher.__main__ import minutes_since, sync_message
    rep = [{"source": "ibagy", "status": "ok"}, {"source": "quintoandar", "status": "bloqueado"}]
    assert sync_message({"new": 1, "drops": 0, "report": rep[:1]}) == "1 anúncio novo"
    assert sync_message({"new": 3, "drops": 2, "report": rep}) == "3 anúncios novos · 2 reduções de preço · sem resposta de quintoandar"
    ten = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat().replace("+00:00", "Z")
    assert 9.5 < minutes_since(ten) < 10.5
    assert minutes_since(None) is None


def test_supabase_env():
    from watcher.store import supabase_env
    assert "Defina" in supabase_env(None, "x")
    assert "exemplo" in supabase_env("https://SEU-PROJETO.supabase.co", "cole-a-service-role-key-aqui")
    assert "Project URL" in supabase_env("abc.supabase.co", "k")
    assert supabase_env("https://abcd.supabase.co", "eyJ...") is None


ISCI_JSON = json.dumps({"quantidade": 21, "lista": [
    {"codigo": 1931, "finalidade": "Aluguel", "titulo": "Apartamento de 2 Dormitórios no Pedra Branca", "valor": "R$ 2.500,00",
     "valorcondominio": "R$ 450,00", "bairro": "Pedra Branca", "cidade": "Palhoça", "endereco": "*****",
     "numeroquartos": "2", "numerobanhos": "2", "numerovagas": "1", "areaprincipal": "60,40",
     "url_amigavel": "apartamento-de-2-dormitorios-no-pedra-branca-palhoca",
     "fotos": [{"urlp": "https://cdn.imoview.com.br/isciimoveis/Imoveis/1931/a.jpeg?179"}]},
    {"codigo": 5, "finalidade": "Venda", "valor": "R$ 500.000,00"}]})

ISCI_DETAIL = """<div class="descricao">Apartamento semimobiliado. Aceita pet de pequeno porte.</div>
<ul class="lista-caracteristicas-extras caracteristicas-internas">
<li class="caracteristicas-extras extras-none"><img> Ar condicionado</li>
<li class="caracteristicas-extras extras-active"><img> Armário cozinha</li></ul>
<ul class="lista-caracteristicas-extras caracteristicas-externas">
<li class="caracteristicas-extras extras-active"><img> Gás canalizado</li></ul>
<p>Valor R$ 2.500,00 Condomínio R$ 450,00 IPTU R$ 150,00 Total R$ 3.100,00</p>"""


def test_isci_list_and_payload():
    items = isci.parse_list(ISCI_JSON)
    assert len(items) == 1
    it = items[0]
    assert it["id"] == "isci-1931" and it["rent"] == 2500 and it["cond"] == 450 and it["area"] == 60
    assert it["banheiros"] == 2 and it["vagas"] == 1 and it["street"] is None
    assert it["url"] == "https://www.isciimoveis.com.br/imovel/apartamento-de-2-dormitorios-no-pedra-branca-palhoca/1931"
    assert it["photos"] == ["https://cdn.imoview.com.br/isciimoveis/Imoveis/1931/a.jpeg"]
    assert isci.total_pages(ISCI_JSON) == 2
    p = isci.payload("https://www.isciimoveis.com.br/aluguel/apartamento?banheiros=2&vagas=1", 3)
    assert p["finalidade"] == "aluguel" and p["numerobanhos"] == "2" and p["numerovagas"] == "1"
    assert p["numeropagina"] == 3 and p["tipos[0][codigo]"] == 2


def test_isci_error_and_detail():
    with pytest.raises(ValueError):
        isci.parse_list(json.dumps({"error": True, "message": "Ocorreu um erro inesperado."}))
    d = isci.parse_detail(ISCI_DETAIL)
    assert d["amenities"] == ["Armário cozinha", "Gás canalizado"] and d["iptu"] == "R$ 150"
    assert d["descricao"].startswith("Apartamento semimobiliado")


def test_isci_collect_uses_post(monkeypatch):
    posts = []

    class C:
        def post(self, url, data):
            posts.append((url, data["numeropagina"]))
            return ISCI_JSON

    cfg = {"max_pages_per_search": 4,
           "searches": [{"source": "isci", "url": "https://www.isciimoveis.com.br/aluguel/apartamento?banheiros=2&vagas=1"}]}
    seen, report = runmod.collect(cfg, C())
    assert posts == [(isci.ENDPOINT, 1), (isci.ENDPOINT, 2)]
    assert list(seen) == ["isci-1931"] and report[0]["complete"] is True


def test_duplicate_without_street(monkeypatch):
    from watcher.store import Store
    st = Store("https://x.supabase.co", "k")
    rows = [{"id": "2914186158", "source": "vivareal", "street": "Rua Recanto dos Santos, 110", "bairro": "Pedra Branca",
             "cidade": "Palhoça", "area": 65, "banheiros": 2, "total": 2774, "alt_urls": []}]
    monkeypatch.setattr(st, "_get", lambda *a, **k: rows)
    l = {"source": "isci", "bairro": "Pedra Branca", "cidade": "Palhoça", "rent": 2380, "cond": 393, "area": 65, "banheiros": 2}
    assert st.find_duplicate(l, "")["id"] == "2914186158"
    assert st.find_duplicate({**l, "area": 70}, "") is None
    assert st.find_duplicate({**l, "rent": 2300}, "") is None
    assert st.find_duplicate({**l, "bairro": "Centro"}, "") is None


def _l(**k):
    base = {"cidade": "São José", "bairro": "Barreiros", "area": 63, "quartos": 2, "banheiros": 2}
    return {**base, **k}


def test_mesmo_imovel_rua_com_e_sem_numero():
    ib = _l(source="ibagy", street="Rua José Victor da Rosa, 722", total=3277)
    vr = _l(source="vivareal", street="Rua José Victor da Rosa", total=3277)
    assert criteria.mesmo_imovel(ib, vr) and criteria.mesmo_imovel(vr, ib)
    # outro número na mesma rua: outro prédio
    assert not criteria.mesmo_imovel(ib, _l(source="vivareal", street="Rua José Victor da Rosa, 94", total=3277))
    # condomínio arredondado num dos sites
    assert criteria.mesmo_imovel(ib, {**vr, "total": 3380})
    assert not criteria.mesmo_imovel(ib, {**vr, "total": 3500})
    # área diferente
    assert not criteria.mesmo_imovel(ib, {**vr, "area": 74})


def test_mesmo_imovel_mesmo_site_e_sem_rua():
    a = _l(source="vivareal", street="Rua José de Lyra Telles, 20", total=3272, area=60)
    assert not criteria.mesmo_imovel(a, {**a, "total": 3214})        # mesmo prédio, valores diferentes
    assert criteria.mesmo_imovel(a, {**a, "total": 3290})            # outra imobiliária, mesmo apartamento
    assert not criteria.mesmo_imovel(a, {**a, "street": "Rua José de Lyra Telles"})  # mesmo site sem número
    olx = _l(source="olx", street=None, total=3270, area=61)
    assert criteria.mesmo_imovel(a, olx)
    assert not criteria.mesmo_imovel(a, {**olx, "total": 3200})
    assert not criteria.mesmo_imovel(olx, {**olx, "id": "outro"})  # dois do OLX sem rua: não junta
    assert criteria.rua({"street": "Pedra Branca, Palhoça", "bairro": "Pedra Branca"}) is None


def test_alerta_um_banheiro_e_anunciante():
    l = {"rent": 2000, "cond": 300, "banheiros": 1, "bairro": "Centro", "regiao": "São José"}
    assert not criteria.alert_match(l, {"max_total": 3500})
    assert criteria.alert_match(l, {"max_total": 3500, "min_banheiros": 1})
    assert criteria.anunciante("Ibagy Imóveis - Kobrasol") == "Ibagy Imóveis"
    assert criteria.anunciante("Imobiliária X Ltda.") == "Imobiliária X"


def test_lote_junta_duplicados_do_mesmo_envio():
    rows = [{"id": "1", "source": "vivareal", "url": "https://vr/1", "street": "Rua A, 10", "bairro": "Centro", "cidade": "São José",
             "rent": 2500, "cond": 400, "area": 60, "banheiros": 2, "vagas": 1, "descricao": "x"},
            {"id": "olx-2", "source": "olx", "url": "https://olx/2", "bairro": "Centro", "cidade": "São José",
             "rent": 2500, "cond": 400, "area": 61, "banheiros": 2, "vagas": 1}]
    seen = {r["id"]: runmod._normalize(dict(r)) for r in rows}
    store = FakeStore(existing={}, alerts=[])
    s = runmod.process({"criteria": {**CRIT, "regioes": {"São José": {}}}, "detail_limit": 0}, store, None, seen, [])
    assert s["new"] == 1 and s["dupes"] == 1
    assert store.rows["1"]["alt_urls"][0]["url"] == "https://olx/2"


def test_mobilia_so_cozinha_e_banheiro():
    m = criteria.mobilia_excede
    assert m("Apartamento todo mobiliado") == "mobiliado"
    assert m("Apartamento 2 quartos", ["Mobiliado"]) == "mobiliado"
    assert m("Semimobiliado com armários na cozinha e banheiros", ["Mobiliado"]) is None
    assert m("Semi-mobiliado: armários nos quartos").startswith("mobília além")
    assert m("Sala com sofá e rack").startswith("mobília além")
    assert m("Não mobiliado. Cozinha com armários") is None
    assert m("Salão de festas mobiliado e espaço gourmet com mesas e cadeiras") is None
    assert m("Cozinha com fogão de mesa e coifa") is None


def test_temporada():
    t = criteria.temporada
    assert t("Locação diária perto da praia", 2500) and t("Aluguel por temporada", 3000)
    assert t("Faxina diária nas áreas comuns", 2500) is None
    assert t("Kitnet", 450) and t("Apartamento anual", 3000) is None


def test_base_ok_com_mobilia_e_temporada():
    crit = {**CRIT, "sem_mobilia": True, "so_longa_duracao": True, "regioes": {"Palhoça": {"incluir": ["Pedra Branca", "Pagani"]}}}
    l = {"rent": 2500, "cond": 400, "banheiros": 2, "vagas": 1, "bairro": "Pagani", "cidade": "Palhoça"}
    assert criteria.base_ok(l, crit)[0]
    assert criteria.base_ok({**l, "descricao": "Apartamento mobiliado"}, crit) == (False, "mobiliado")
    assert criteria.base_ok({**l, "title": "Temporada verão"}, crit)[1].startswith("temporada")
    assert criteria.base_ok({**l, "bairro": "Ponte do Imaruim"}, crit)[1].startswith("bairro")


IBAGY_DETAIL = """<html><head><script>var dataLayer=[];var imovelDataLayer={"Codigo":"115544","BanheiroSocialQtd":"2",
"AceitaPet":"Nao","Latitude":"","Longitude":"","DescricaoWeb":"Apartamento semi mobiliado com arm\\u00e1rios na cozinha.",
"Caracteristicas":{"Semi Mobiliado":"Sim","Mobiliado":"Nao","Permite Pet":"Nao","Cozinha Armarios":"Sim","Sala Armarios":"Nao",
"Sacada":"Sim","Andar Do Apto":"3"},"InfraEstrutura":{"Elevador":"Sim","Gas Central":"Sim"},
"FotosWebp":{"45":{"Foto":"https://rocketstatic4.com.br/media/ibagy/imo-fotos/115544/a.jpg.webp?v=1"},
"29":{"Foto":"https://rocketstatic4.com.br/media/ibagy/imo-fotos/115544/b.jpg.webp?v=1"}}};</script></head>
<body><iframe src="https://www.google.com/maps/embed/v1/place?key=K&q=-27.6798412, -48.6597214&zoom=16"></iframe></body></html>"""


def test_ibagy_detail():
    d = ibagy.parse_detail(IBAGY_DETAIL)
    assert d["banheiros"] == 2 and d["descricao"].startswith("Apartamento semi mobiliado")
    assert d["amenities"] == ["3º andar", "Semimobiliado", "Armários na cozinha", "Sacada", "Elevador", "Gás central"]
    assert "Aceita animais" not in d["amenities"]  # "Nao" é o padrão do site: não diz nada
    assert (d["lat"], d["lon"]) == (-27.6798412, -48.6597214) and len(d["photos"]) == 2
    assert criteria.mobilia_excede(d["descricao"], d["amenities"]) is None
    mob = ibagy.parse_detail(IBAGY_DETAIL.replace('"Mobiliado":"Nao"', '"Mobiliado":"Sim"')
                             .replace('"Semi Mobiliado":"Sim"', '"Semi Mobiliado":"Nao"').replace("semi mobiliado", "novo"))
    assert criteria.mobilia_excede(mob["descricao"], mob["amenities"]) == "mobiliado"
    assert criteria.mobilia_excede("semimobiliado", ["Armários na sala"])


def test_backfill_removes_furnished(monkeypatch):
    row = {"id": "ibagy-1", "source": "ibagy", "url": "https://ibagy.com.br/imovel/1/", "cidade": "Palhoça",
           "bairro": "Pedra Branca", "rent": 2000, "cond": 300, "total": 2300, "banheiros": 1, "vagas": 1}
    fav = {**row, "id": "ibagy-2"}
    store = FakeStore()
    store.missing = [row, fav]
    store.listings_missing_details = lambda limit, sources=None: store.missing
    store.deleted = []
    store.delete_listing = store.deleted.append
    store._marks = {"ibagy-2": {"status": "fav"}}
    monkeypatch.setattr(runmod, "fetch_details", lambda c, l: {"details_at": "x", "descricao": "Apartamento mobiliado"})
    cfg = {"criteria": CRIT, "detail_limit": 5, "searches": [{"source": "ibagy", "url": "u"}]}
    s = runmod.process(cfg, store, None, {}, [], client=object())
    assert store.deleted == ["ibagy-1"] and s["removed"] == 1
    assert [u[0] for u in store.updates] == ["ibagy-2"]  # favorito fica, com o detalhe gravado


def test_sem_undefined():
    assert runmod._sem_undefined("$undefined, $undefined") is None
    assert runmod._sem_undefined("Rua Jornalista Orion Augusto Platt, $undefined") == "Rua Jornalista Orion Augusto Platt"
    assert runmod._sem_undefined("$undefined, $undefined - Pedra Branca, Palhoça - SC") == "Pedra Branca, Palhoça - SC"
    assert runmod._sem_undefined("Rua A, 10") == "Rua A, 10"


def _conv():
    import importlib.util
    from pathlib import Path
    p = Path(__file__).resolve().parent.parent / "scripts" / "converte_coleta.py"
    spec = importlib.util.spec_from_file_location("converte_coleta", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_converte_vivareal():
    cv = _conv()
    h = "a" * 32
    o = {"id": "2488203777", "title": "Apartamento para alugar", "adv": "Reis & Godoy Imóveis Ltda",
         "href": "https://www.vivareal.com.br/imovel/x-id-2488203777/",
         "prices": {"rental": {"iptu": 50, "value": 2000, "condominium": 300, "period": "MONTHLY"}},
         "address": {"city": "Palhoça", "neighborhood": "Pedra Branca", "street": "$undefined", "streetNumber": "$undefined",
                     "isApproximateLocation": False, "coordinates": {"latitude": -27.6, "longitude": -48.6}},
         "amenities": {"usableAreas": [60], "bedrooms": [2], "bathrooms": [2], "parkingSpaces": [1], "unitFloor": 3,
                       "values": ["PETS_ALLOWED", "BEDROOM_WARDROBE", "NEAR_SCHOOL"]},
         "images": [{"dangerousSrc": f"https://resizedimgs.vivareal.com/img/vr-listing/{h}/{{description}}.webp"}]}
    r = cv.vivareal(o)
    assert (r["rent"], r["cond"], r["iptu"], r["banheiros"], r["area"]) == (2000, 300, "R$ 50", 2, 60)
    assert "street" not in r and r["addr"] == "Pedra Branca, Palhoça - SC"
    assert r["amenities"] == ["3º andar", "Aceita animais", "Armário nos quartos"] and len(r["photos"]) == 1
    assert criteria.mobilia_excede("", r["amenities"])  # armário nos quartos passa do limite
    d = cv.vivareal({**o, "prices": {"rental": {"value": 200, "period": "DAILY"}}})
    assert criteria.temporada(" ".join(d["amenities"]), d["rent"])


def test_converte_olx():
    cv = _conv()
    a = {"listId": 1555929099, "url": "https://sc.olx.com.br/x-1555929099?a=1", "subject": "Apto", "priceValue": "R$ 1.800",
         "professionalAd": True, "properties": [{"name": "condominio", "value": "R$ 269"}, {"name": "bathrooms", "value": "1"}],
         "locationDetails": {"neighbourhood": "Bela Vista", "municipality": "Palhoça"}, "images": [{"original": "https://img/1.jpg"}]}
    r = cv.olx(a, {"seller": "Nexa Imobiliária", "desc": "Semimobiliado"})
    assert (r["id"], r["rent"], r["cond"], r["anunciante"], r["descricao"]) == ("olx-1555929099", 1800, 269, "Nexa Imobiliária", "Semimobiliado")
    assert r["url"] == "https://sc.olx.com.br/x-1555929099"
    assert cv.olx({**a, "professionalAd": False})["anunciante"] == "Particular" and "anunciante" not in cv.olx(a)


def test_mobilia_falsos_positivos():
    f = criteria.mobilia_excede
    assert f("2 dormitórios, cozinha mobiliada, banheiro social") is None
    assert f("cozinha e banheiro mobiliado, fogão e geladeira ficam") is None
    assert f("banheiro mobiliado; área de serviço") is None
    assert f("Mobílias nas imagens, não significa que o imóvel será locado mobiliado") is None
    assert f("1 ampla sala, cabe mesa de jantar e mais um sofá grande") is None
    assert f("apartamento mobiliado com 2 dormitórios") == "mobiliado"
    assert f("sala com estante, sofá e ventilador de teto")


def test_mesmo_imovel_imobiliaria_propria():
    a = {"source": "ibagy", "cidade": "São José", "bairro": "Barreiros", "street": "Rua Santo Antônio, 571",
         "area": 36, "quartos": 1, "rent": 2000, "cond": 200, "total": 2200}
    assert not criteria.mesmo_imovel(a, {**a})  # dois códigos da Ibagy = duas unidades
    assert criteria.mesmo_imovel(a, {**a, "source": "olx"})
