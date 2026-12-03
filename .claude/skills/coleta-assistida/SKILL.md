---
name: coleta-assistida
description: Varre os portais que recusam robôs (VivaReal, ZAP, OLX) pelo Chrome do usuário e importa os anúncios no apto-watch. Use quando o usuário pedir "coleta assistida", "varre os portais", "atualiza VivaReal/OLX" ou similar.
---

# Coleta assistida dos portais

Os portais VivaReal, ZAP e OLX recusam o watcher identificado como robô (HTTP 403). A coleta deles é feita
aqui, pelo Chrome do usuário, quando ele pedir, e importada com `python -m watcher --ingest`.

## Regras

- Navegue como uma pessoa navegaria: uma página por vez, 3,5 a 5 segundos entre páginas.
- Se aparecer "Confirme que é humano" ou outro desafio, **pare e peça ao usuário** para clicar. Nunca tente resolver.
- Se o site devolver 429 ou bloquear, pare essa fonte e siga com as outras; diga ao usuário o que ficou de fora.
- Não altere favoritos e descartes: eles ficam no Supabase e o `--ingest` não mexe neles.
- Cada chamada do `javascript_tool` tem limite de 45 s e a saída é cortada em ~1000 caracteres (e bloqueada se
  tiver URL com query). Rode os laços em segundo plano (`(async()=>{...})()`), guarde em `window.__x` e confira o progresso.

## Passos

1. Leia `config.yaml`: as buscas com `modo: assistido` e os `criteria`.
2. Suba o receptor local em segundo plano: `python3 -I scripts/receive_collection.py coleta/raw`
   (127.0.0.1:8767; `POST /<nome>` grava `coleta/raw/<nome>.json`, `GET /<nome>` devolve o arquivo).
   Na primeira vez em cada site (`www.vivareal`, `www.olx`, `sc.olx`) o Chrome pede **acesso à rede local**:
   peça ao usuário para clicar em **Permitir** na aba (o aviso não aparece na captura de tela). Enquanto ele não
   clica, o `fetch` fica pendente e o `javascript_tool` estoura o tempo: dispare o `fetch` sem `await` e confira depois.
3. Carregue as ferramentas do Chrome numa única chamada do ToolSearch e abra uma aba por site.
4. **VivaReal**: abra a primeira URL e rode o coletor VivaReal abaixo com as 4 buscas do `config.yaml`
   (`&pagina=N`, 30 por página, até o total do `<h1>`). Envie `Object.values(__raw)` para
   `POST /vivareal-raw-AAAA-MM-DD` e converta:
   `python3 -I scripts/converte_coleta.py vivareal coleta/raw/vivareal-raw-AAAA-MM-DD.json coleta/vivareal-AAAA-MM-DD.json`.
   ZAP repete o VivaReal (mesmos códigos): não precisa coletar.
5. **OLX, busca**: abra a primeira URL no `www.olx.com.br` e rode o coletor OLX (`&o=N`, 50 por página; pare com
   menos de 50 ou nenhum novo). A busca de São José, depois da cidade, traz a região toda: tudo bem, o filtro de
   bairros separa. Envie para `POST /olx-raw-AAAA-MM-DD` e converta sem detalhe
   (`converte_coleta.py olx <raw> coleta/olx-AAAA-MM-DD-sem-det.json`).
6. **OLX, detalhe** (imobiliária e descrição, para as regras de mobília e temporada): com o Python, liste os
   anúncios que passam nos critérios e ainda não têm descrição ou anunciante no banco, grave a lista de URLs em
   `coleta/raw/olx-need-AAAA-MM-DD.json`, abra um anúncio no `sc.olx.com.br` (a página do anúncio fica em outro
   domínio, e o `fetch` cruzado é recusado) e rode o leitor de detalhe abaixo. Envie `__det` para
   `POST /olx-det-AAAA-MM-DD` e converta de novo com o 4º argumento:
   `converte_coleta.py olx <raw> coleta/olx-AAAA-MM-DD.json coleta/raw/olx-det-AAAA-MM-DD.json`.
   **Se o "Permitir" da rede local não funcionar** (aconteceu em 25/11/2026 no `sc.olx.com.br`): cole os `listId`
   direto no código (`/florianopolis-e-regiao/imoveis/x-<listId>` abre o anúncio sem o slug) e tire o resultado
   pela área de transferência: injete um botão que faz `navigator.clipboard.writeText(JSON.stringify(__det))`,
   clique nele com o `computer` (o clique conta como gesto do usuário) e leia com `xclip -selection clipboard -o`.
   Não feche abas do grupo enquanto um laço roda: fechar uma aba pode desfazer o grupo e cortar o acesso às outras.
7. Importe cada arquivo, um de cada vez, com a trava do watcher:
   `flock -w 1800 /run/user/$(id -u)/apto-watch.lock .venv/bin/python -m watcher --ingest coleta/<fonte>-AAAA-MM-DD.json`.
   Sem a trava, duas gravações ao mesmo tempo não enxergam uma à outra e o mesmo imóvel entra duas vezes
   (se acontecer, `scripts/dedupe.py --apply` junta). Se o Supabase estourar o tempo, rode de novo: não duplica.
8. **Sumidos**: anúncio ativo no banco que não veio na coleta → `fetch('/imovel/x-id-<id>/')` no VivaReal (404 = fora
   do ar; 200 com redirecionamento para o próprio anúncio = continua no ar, só saiu do filtro) ou a URL no
   `sc.olx.com.br` (410 = fora) → `update_listing(id, {active: False, inactive_at: now()})`.
9. Rode `scripts/dedupe.py` (mostra) e, se houver pares, `--apply`. Pare o receptor (TaskStop) no fim.
10. Mostre ao usuário o resumo: novos, reduções de preço, duplicados, alertas enviados, sumidos e o que ficou de fora.

## Formato do JSON do `--ingest` (uma lista)

```json
[{"id": "2914186158", "source": "vivareal", "url": "https://www.vivareal.com.br/imovel/...-id-2914186158/",
  "addr": "Rua Recanto dos Santos, 110 - Pedra Branca, Palhoça - SC", "street": "Rua Recanto dos Santos, 110",
  "bairro": "Pedra Branca", "cidade": "Palhoça", "rent": 2380, "cond": 394, "iptu": "R$ 144", "anunciante": "Ibagy Imóveis",
  "area": 65, "quartos": 2, "banheiros": 2, "vagas": 1, "amenities": ["5º andar", "Cozinha"],
  "descricao": "...", "photos": ["https://resizedimgs.vivareal.com/img/vr-listing/<hash>/f.webp?action=fit-in&dimension=800x600"],
  "lat": -27.63, "lon": -48.69}]
```

`id` do OLX: `olx-<listId>`. Campos ausentes podem ser omitidos. Quem monta esse formato é o
`scripts/converte_coleta.py` (tradução dos códigos de itens do VivaReal, `$undefined` vira vazio, diária vira
"Aluguel por diária", que o critério de temporada tira).

## Coletor VivaReal (JSON da busca, 25/11/2026)

O HTML de cada página de busca traz, no payload `self.__next_f.push([1,"..."])`, um objeto por anúncio começando em
`{"id":"<código>","prices"`, com preço (e `period`: MONTHLY/DAILY), endereço, coordenadas, itens (`amenities.values`),
fotos e `advertiser.name`. A descrição só vem nos destaques; nos demais a regra de mobília usa o item `FURNISHED`.
Não abra a página de detalhe: dá 429 depois de ~35 seguidas.

```js
window.__parse = h => { const t=[...new DOMParser().parseFromString(h,'text/html').scripts].map(s=>s.textContent).join('\n');
 const f=(t.match(/self\.__next_f\.push\(\[1,"(.*?)"\]\)/gs)||[]).map(x=>{try{return JSON.parse(x.slice(19,-1))[1]}catch(e){return ''}}).join('');
 const out=[]; const re=/\{"id":"(\d{8,11})","prices"/g; let m;
 while((m=re.exec(f))){ let d=0,s=false,e=false,j=m.index; for(;j<f.length;j++){const c=f[j]; if(s){ if(e)e=false; else if(c=='\\')e=true; else if(c=='"')s=false; continue;} if(c=='"')s=true; else if(c=='{')d++; else if(c=='}'&&!--d)break;}
 try{const o=JSON.parse(f.slice(m.index,j+1)); out.push({id:o.id,prices:o.prices,title:o.title,href:o.href,address:o.address,amenities:o.amenities,description:o.description,adv:o.advertiser?.name,images:(o.medias?.images||o.medias||[])});}catch(x){} re.lastIndex=j; }
 const tot=parseInt((new DOMParser().parseFromString(h,'text/html').querySelector('h1')?.textContent||'').replace(/\./g,''))||0;
 return {out,tot}; };
window.__raw = {}; window.__st = {done:false, log:[]};
const SEARCHES=[/* caminhos das buscas do config.yaml, ex. '/aluguel/santa-catarina/sao-jose/apartamento_residencial/' */];
const Q='?banheiros=1,2,3,4&vagas=1,2,3,4&precoMaximo=3500';
(async()=>{ for(const p of SEARCHES){ let tot=null;
  for(let pg=1; pg<=60; pg++){ try{ const r=await fetch(p+Q+(pg>1?'&pagina='+pg:'')); if(r.status!=200){ __st.log.push(p+' '+pg+' HTTP '+r.status); break; }
    const {out,tot:t}=__parse(await r.text()); if(pg==1) tot=t; out.forEach(o=>__raw[o.id]=o);
    __st.log.push(p.split('/')[3]+' p'+pg+' '+out.length+' tot'+tot); if(!out.length || pg*30>=tot) break; }catch(e){ __st.log.push('err '+e.message); break; }
   await new Promise(z=>setTimeout(z,4000)); } } __st.done=true; })();
```

## Coletor OLX (busca)

Desde 25/11/2026 o caminho é `/imoveis/aluguel/apartamentos/estado-sc/<cidade>?pe=3500&bas=1&gsp=1`
(o antigo, `florianopolis-e-regiao/grande-florianopolis/<cidade>`, redireciona). A busca não traz o nome da
imobiliária: `professionalAd: false` vira "Particular"; o nome vem do detalhe.

```js
window.__olxAds = h => { const t=[...new DOMParser().parseFromString(h,'text/html').scripts].map(s=>s.textContent).join('\n');
 const f=(t.match(/self\.__next_f\.push\(\[1,"(.*?)"\]\)/gs)||[]).map(x=>{try{return JSON.parse(x.slice(19,-1))[1]}catch(e){return ''}}).join('');
 const i=f.indexOf('{"ads":['); if(i<0) return null; let dep=0,j=i+7; for(;j<f.length;j++){ if(f[j]=='[')dep++; else if(f[j]==']'&&!--dep)break;}
 return JSON.parse(f.slice(i+7,j+1)); };
window.__olx={}; window.__ost={done:false,log:[]};
const P=['/imoveis/aluguel/apartamentos/estado-sc/palhoca','/imoveis/aluguel/apartamentos/estado-sc/sao-jose','/imoveis/aluguel/apartamentos/estado-sc/florianopolis'];
(async()=>{ for(const p of P){ for(let o=1;o<=40;o++){ try{ const x=await fetch(p+'?pe=3500&bas=1&gsp=1'+(o>1?'&o='+o:'')); if(x.status!=200){ __ost.log.push(p+' o'+o+' HTTP '+x.status); break; }
 const ads=(__olxAds(await x.text())||[]).filter(a=>a.listId); let nw=0; ads.forEach(a=>{ if(!__olx[a.listId]){ nw++; __olx[a.listId]=a; } });
 __ost.log.push(p.split('/').pop()+' o'+o+' '+ads.length+' new'+nw); if(ads.length<50||!nw) break; }catch(e){ __ost.log.push('err '+e.message); break; }
 await new Promise(z=>setTimeout(z,4000)); } } __ost.done=true; })();
```

## Detalhe OLX (na aba de um anúncio em `sc.olx.com.br`)

A página traz `"adDetail":{...,"professionalAd":true,"sellerName":"<imobiliária>",...}` e a descrição completa no
`ld+json`.

```js
window.__adParse = h => { const i=h.indexOf('"adDetail":'); if(i<0) return null; const s=h.indexOf('{',i); let d=0,q=false,e=false,j=s; for(;j<h.length;j++){const c=h[j]; if(q){ if(e)e=false; else if(c=='\\')e=true; else if(c=='"')q=false; continue;} if(c=='"')q=true; else if(c=='{')d++; else if(c=='}'&&!--d)break;} return JSON.parse(h.slice(s,j+1)); };
window.__adDet = async url => { const x=await fetch(url); if(x.status!=200) return {status:x.status}; const h=await x.text(); const a=__adParse(h)||{};
 const doc=new DOMParser().parseFromString(h,'text/html'); let desc=null;
 for(const s of doc.querySelectorAll('script[type="application/ld+json"]')){ try{ const f=o=>{ if(!o||typeof o!='object')return; if(typeof o.description=='string'&&o.description.length>(desc||'').length) desc=o.description; Object.values(o).forEach(f); }; f(JSON.parse(s.textContent)); }catch(e){} }
 if(desc) desc=desc.replace(/<br\s*\/?>/gi,'\n').replace(/<[^>]+>/g,'').replace(/&amp;/g,'&').trim();
 return {status:200, seller:a.sellerName||null, prof:a.professionalAd, desc}; };
window.__det={}; window.__dst={done:false,n:0,err:[]};
fetch('http://127.0.0.1:8767/olx-need-AAAA-MM-DD').then(r=>r.json()).then(async urls=>{ for(const u of urls){ const id=u.match(/-(\d+)$/)?.[1];
 try{ const r=await __adDet(u); if(r.status!=200){ __dst.err.push(id+' '+r.status); if(r.status==429||r.status==403) break; } else __det[id]={seller:r.seller,desc:r.desc}; }catch(e){ __dst.err.push(id+' '+e.message); }
 __dst.n++; await new Promise(z=>setTimeout(z,3500)); } __dst.done=true; });
```

## Anunciante (imobiliária)

O watcher normaliza o nome (`criteria.anunciante`: tira a filial " - X" e "Ltda"). Ibagy, Isci e QuintoAndar
são a própria imobiliária (`ANUNCIANTE_FONTE` em `watcher/run.py`).
