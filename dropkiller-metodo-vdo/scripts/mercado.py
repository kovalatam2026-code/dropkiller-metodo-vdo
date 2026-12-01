#!/usr/bin/env python3
"""Herramientas para leer resultados del MCP de Dropkiller sin cargarlos en contexto.

Uso:
  python3 mercado.py triage ARCHIVO [ARCHIVO...]     (primer filtro de candidatos, paso V)
  python3 mercado.py ficha  --ids ID1,ID2 ARCHIVO [ARCHIVO...]   (UUID, familia, foto y enlaces)
  python3 mercado.py tabla  [--sin-ordenar] ARCHIVO [ARCHIVO...]
  python3 mercado.py suma   --patron REGEX [--excluir REGEX] [--semilla EXTERNAL_ID]
                            [--max-proveedores N] [--json] ARCHIVO [ARCHIVO...]
  python3 mercado.py oferta --patron REGEX [--excluir REGEX] [--json] ARCHIVO_ADS [...]
                            (paso O: operadores por embudo a partir de search_ads)
  python3 mercado.py veredicto --suma SUMA.json --oferta OFERTA.json [--pais CO]
                            [--stock N] [--costo N] [--precio N] [--o-verificada]
                            (DESPEJADO / CON RESERVA / DESCARTADO con sus motivos)

Cada ARCHIVO es la respuesta JSON cruda de search_products, semantic_search_products,
find_winning_products o find_tiktok_product_in_catalog (el archivo donde el cliente
guarda una respuesta demasiado grande sirve tal cual).

Un ARCHIVO puede ser "-" para leer el JSON por la entrada estandar.

`triage` imprime los candidatos en el orden recibido con precio, stock, fecha y banderas
de descarte (ajuste sospechoso, ventas en pocos dias, foto repetida, precio $1, temporada).
`tabla` imprime una fila corta por producto.
`suma` une los archivos, quita espejos entre plataformas (mismo externalId y proveedor), se queda
con los listados cuyo nombre coincide con --patron (o que comparten foto con la
semilla) y suma las ventas totales del mercado.
`oferta` lee respuestas de search_ads, quita el ruido con --patron, agrupa fanpages del mismo
dominio en un operador, separa tienda / WhatsApp / otros, separa los anunciantes en ingles y
mide cuantos operadores entraron en los ultimos 7 dias (enjambre).
`veredicto` une la suma de mercado (V y D) y la oferta (O) y aplica las reglas del metodo.
"""
import argparse
import datetime
import json
import re
import sys
import unicodedata
from urllib.parse import parse_qs, urlparse

# Etapas por pais: (limite superior exclusivo, etapa) segun ventas totales sumadas del mercado.
# Colombia: video del 2026-10-13. Ecuador y Guatemala: 2026-08-08 (Guatemala aproximado).
# Espana (Dropi Pro): techo de validacion ~1.000 (2026-09-22); el resto como Colombia.
# Para otros paises Juan no dio numeros: se usa Colombia y el script lo avisa.
INF = float("inf")
ETAPAS_PAIS = {
    "CO": [(100, "nuevo"), (2001, "validacion"), (6000, "escalado"), (15000, "saturacion"), (INF, "quemado")],
    "EC": [(90, "nuevo"), (2001, "validacion"), (6000, "escalado"), (10000, "saturacion"), (INF, "quemado")],
    "GT": [(80, "nuevo"), (1001, "validacion"), (5000, "escalado"), (8000, "saturacion"), (INF, "quemado")],
    "ES": [(100, "nuevo"), (1001, "validacion"), (6000, "escalado"), (15000, "saturacion"), (INF, "quemado")],
}
# Maximo de proveedores por pais (2026-07-12, 2026-07-28, 2026-10-13). Colombia ~6; Mexico 3-4;
# Guatemala y Peru 1-2. Para el resto se usa 6 y se avisa.
MAX_PROV_PAIS = {"CO": 6, "MX": 4, "GT": 2, "PE": 2}
ETAPAS = ETAPAS_PAIS["CO"]


def norm(texto):
    texto = unicodedata.normalize("NFKD", texto or "")
    return texto.encode("ascii", "ignore").decode().lower().strip()


def filas_de(ruta):
    if ruta == "-":
        doc = json.load(sys.stdin)
    else:
        with open(ruta, encoding="utf-8") as fh:
            doc = json.load(fh)
    data = doc.get("data", doc) if isinstance(doc, dict) else doc
    if isinstance(data, dict):  # find_tiktok_product_in_catalog
        data = data.get("matches", [])
    pag = doc.get("pagination", {}) if isinstance(doc, dict) else {}
    return [f for f in data if isinstance(f, dict) and "totalSoldUnits" in f], pag


def foto(fila):
    url = fila.get("imageUrl") or fila.get("primaryImageUrl") or ""
    return url.rsplit("/", 1)[-1]


def proveedor(fila):
    return (fila.get("provider") or {}).get("name") or fila.get("providerName") or "?"


def clave_listado(fila):
    """Clave del listado fisico. Las filas compactas de semantic_search_products no traen
    physicalKey y repiten el mismo listado una vez por plataforma (Dropi, Winpy...) con un
    `id` distinto; sin esta clave el mismo listado se sumaba varias veces. Se usa la misma
    clave para filas completas y compactas, para que al unir archivos de los dos tipos el
    listado tambien cuente una sola vez."""
    ext = fila.get("externalId")
    if ext:
        return f"{fila.get('countryCode') or '?'}:{ext}:{norm(proveedor(fila))}"
    return fila.get("physicalKey") or fila.get("id")


def cargar(rutas):
    """Une archivos y deja un listado por listado fisico (el de mas ventas totales)."""
    unicos, avisos, paginas = {}, [], []
    for ruta in rutas:
        filas, pag = filas_de(ruta)
        totales = [f.get("totalSoldUnits", 0) for f in filas]
        paginas.append((ruta, pag, totales))
        for f in filas:
            clave = clave_listado(f)
            previa = unicos.get(clave)
            if previa is None or f.get("totalSoldUnits", 0) > previa.get("totalSoldUnits", 0):
                plataformas = set(f.get("platforms") or [])
                if previa:
                    plataformas |= set(previa.get("platforms") or [])
                f = dict(f, platforms=sorted(plataformas))
                unicos[clave] = f
            else:
                previa["platforms"] = sorted(set(previa.get("platforms") or []) | set(f.get("platforms") or []))

    # Paginas con continuacion que no se trajo: cuanto puede faltar como maximo.
    for ruta, pag, totales in paginas:
        if not pag.get("hasNext") or not totales:
            continue
        minimo = min(totales)
        continuada = any(
            r2 != ruta and "limit" in p2 and t2 and max(t2) <= minimo for r2, p2, t2 in paginas
        )
        if continuada:
            continue
        ordenada = totales == sorted(totales, reverse=True)
        faltan = pag.get("total", 0) - len(totales) if isinstance(pag.get("total"), int) else 0
        if ordenada and faltan > 0:
            avisos.append(
                f"{ruta.rsplit('/', 1)[-1]}: faltan {faltan} listados de esta busqueda, cada uno con <= {minimo} "
                f"ventas. La suma es un PISO; lo que falta agrega como maximo {faltan * minimo} "
                "(solo la parte que coincida con el producto)."
            )
        else:
            avisos.append(f"{ruta.rsplit('/', 1)[-1]}: esta pagina tiene continuacion que no se trajo; la suma es un piso.")
    return list(unicos.values()), avisos


def linea(f):
    comp = f.get("competition") or {}
    prov_n = comp.get("providersCount")
    viejo = "*" if comp.get("stale") else ""
    return "{:>7} {:>5} {:>5} {:>3} {:<3} {:>4}{:<1} {:<9} {:<8} {:<40} | {}".format(
        f.get("totalSoldUnits", 0),
        f.get("soldUnitsLast30Days", 0),
        f.get("soldUnitsLast7Days", 0),
        f.get("restockCount", "-") if f.get("restockCount") is not None else "-",
        (f.get("status") or "?")[:3],
        prov_n if prov_n is not None else "-",
        viejo,
        str(f.get("externalId", ""))[:9],
        foto(f)[:8],
        (f.get("name") or "")[:40],
        proveedor(f)[:22],
    )


ENCABEZADO = "{:>7} {:>5} {:>5} {:>3} {:<3} {:>5} {:<9} {:<8} {:<40} | {}".format(
    "total", "30d", "7d", "rst", "est", "prov", "idExt", "foto", "nombre", "proveedor"
)


def cmd_tabla(args):
    filas, avisos = cargar(args.archivos)
    if not args.sin_ordenar:
        filas.sort(key=lambda f: -f.get("totalSoldUnits", 0))
    print(ENCABEZADO)
    for f in filas:
        print(linea(f))
    print(f"\n{len(filas)} listados unicos. 'prov' = proveedores segun Dropkiller (* = calculo viejo, no confiar).")
    for a in avisos:
        print("AVISO:", a)


def banderas(f, fotos_repetidas, max_prov=6):
    b = []
    total, d30, dias = f.get("totalSoldUnits", 0), f.get("soldUnitsLast30Days", 0), f.get("salesDays30d")
    if f.get("suspectedSalesAdjustment"):
        b.append("AJUSTE")
    if total and not d30:
        b.append("SIN-VENTA-30D")
    if isinstance(dias, int) and d30 >= 50 and dias <= 5:
        edad = None
        try:
            creado = datetime.datetime.fromisoformat((f.get("createdAt") or "")[:10])
            edad = (datetime.datetime.now() - creado).days
        except ValueError:
            pass
        # Pocos dias con venta: en un listado recien creado es normal; en uno viejo huele a compra por lotes.
        b.append(f"RECIEN({dias}d)" if edad is not None and edad <= 10 else f"LOTES({dias}d)")
    if (f.get("salePrice") or 0) <= 1:
        b.append("PRECIO$1")
    elif (f.get("suggestedPrice") or 0) <= 1:
        b.append("SUGERIDO$1")
    if foto(f) in fotos_repetidas:
        b.append("FOTO-GENERICA?")
    if re.search(r"\bpriv|obsequi|bolsas? de regalo|empaques? (de|para) regalo|^empaques?\b|envio prioritario", norm(f.get("name"))):
        b.append("NO-PRODUCTO?")
    if f.get("seasons"):
        b.append("TEMP:" + ",".join(x.get("id", "?") for x in f["seasons"]))
    comp = f.get("competition") or {}
    if (comp.get("providersCount") or 0) > max_prov and not comp.get("stale"):
        b.append(f"PROV>{max_prov}")
    return " ".join(b)


def rango_validacion(pais):
    etapas = ETAPAS_PAIS.get((pais or "").upper(), ETAPAS)
    piso = next(lim for lim, nombre in etapas if nombre == "nuevo")
    techo = next(lim for lim, nombre in etapas if nombre == "validacion") - 1
    return piso, techo


def cmd_triage(args):
    filas, _ = cargar(args.archivos)
    # El servidor ha ignorado maxTotalSold (2026-12-01): se filtra aqui el rango de validacion del pais.
    piso, techo = rango_validacion(args.pais)
    piso = args.min_total if args.min_total is not None else piso
    techo = args.max_total if args.max_total is not None else techo
    fuera_rango = [f for f in filas if not piso <= (f.get("totalSoldUnits") or 0) <= techo]
    if not args.todo:
        filas = [f for f in filas if f not in fuera_rango]
    nombres_por_foto = {}
    for f in filas:
        nombres_por_foto.setdefault(foto(f), set()).add(norm(f.get("name"))[:12])
    repetidas = {k for k, v in nombres_por_foto.items() if k and len(v) > 1}
    max_prov = MAX_PROV_PAIS.get((args.pais or "").upper(), 6)
    print("{:>6} {:>5} {:>5} {:>4} {:>3} {:>5} {:>8} {:>6} {:<10} {:<9} {:<34} | {:<18} | {}".format(
        "total", "30d", "7d", "dias", "rst", "prov", "precio", "stock", "creado", "idExt", "nombre", "proveedor", "banderas"))
    for f in filas:
        comp = f.get("competition") or {}
        prov = comp.get("providersCount")
        print("{:>6} {:>5} {:>5} {:>4} {:>3} {:>4}{:<1} {:>8} {:>6} {:<10} {:<9} {:<34} | {:<18} | {}".format(
            f.get("totalSoldUnits", 0), f.get("soldUnitsLast30Days", 0), f.get("soldUnitsLast7Days", 0),
            f.get("salesDays30d", "-") if f.get("salesDays30d") is not None else "-",
            f.get("restockCount", "-") if f.get("restockCount") is not None else "-",
            prov if prov is not None else "-", "*" if comp.get("stale") else "",
            int(f.get("salePrice") or 0), f.get("stock", 0), (f.get("createdAt") or "")[:10],
            str(f.get("externalId", ""))[:9], (f.get("name") or "")[:34], proveedor(f)[:18],
            banderas(f, repetidas, max_prov)))
    print(f"\n{len(filas)} listados. 'dias' = dias con venta en los ultimos 30. 'prov' subestima (* = calculo viejo).")
    if fuera_rango and not args.todo:
        print(f"Se quitaron {len(fuera_rango)} listados con ventas totales fuera de {piso}-{techo} "
              "(el servidor puede ignorar maxTotalSold). Usa --todo para verlos.")
    print("Banderas: AJUSTE y NO-PRODUCTO? se descartan; LOTES = ventas en muy pocos dias (posible compra por lotes);")
    print("RECIEN = pocos dias con venta porque el listado es nuevo; FOTO-GENERICA? = misma foto en listados de nombre distinto;")
    print("SUGERIDO$1 / PRECIO$1 = suele ser un listado privado o de plantilla: mira su foto antes de evaluarlo.")
    print("Para los datos que pide el paso D (UUID, familia, foto, enlaces): mercado.py ficha --ids ID1,ID2 ARCHIVO")


def cmd_ficha(args):
    filas, _ = cargar(args.archivos)
    pedidos = {x.strip() for x in args.ids.split(",") if x.strip()}
    for f in filas:
        if str(f.get("externalId")) not in pedidos:
            continue
        print(f"== {f.get('name')}  |  {proveedor(f)}")
        for k in ("externalId", "id", "familyId", "physicalKey", "status", "createdAt", "salePrice", "suggestedPrice",
                  "stock", "totalSoldUnits", "soldUnitsLast30Days", "soldUnitsLast7Days", "salesDays30d",
                  "restockCount", "imageUrl", "appUrl", "externalUrl"):
            if f.get(k) is not None:
                print(f"  {k}: {f.get(k)}")
        print(f"  tags: {f.get('tags') or f.get('tagNames')}")
        if f.get("familyId") is None:
            print("  (esta fila no trae familyId: viene de una busqueda compacta; pide el producto con search_products ids:[id])")


def etapa_de(total, etapas=None):
    for limite, nombre in etapas or ETAPAS:
        if total < limite:
            return nombre
    return "quemado"


def cmd_suma(args):
    filas, avisos = cargar(args.archivos)
    patron = re.compile(args.patron) if args.patron else None
    excluir = re.compile(args.excluir) if args.excluir else None

    semilla = next((f for f in filas if str(f.get("externalId")) == str(args.semilla)), None) if args.semilla else None
    if args.semilla and semilla is None:
        avisos.append(f"la semilla {args.semilla} no esta en los archivos; no se calcula 'mismo listado'")
    foto_semilla = foto(semilla) if semilla else None

    def coincide_nombre(f):
        nombre = norm(f.get("name"))
        return bool(patron and patron.search(nombre)) and not (excluir and excluir.search(nombre))

    # Foto generica: muchos proveedores usan una misma imagen para listados distintos. Si la foto
    # de la semilla aparece en listados cuyo nombre no es el producto, no se suma por foto.
    solo_foto = [f for f in filas if foto_semilla and foto(f) == foto_semilla and not coincide_nombre(f)
                 and f is not semilla]
    foto_generica = bool(patron) and bool(solo_foto)
    if foto_generica:
        ejemplos = ", ".join(f"'{(f.get('name') or '')[:28]}' ({f.get('totalSoldUnits', 0)})" for f in solo_foto[:3])
        avisos.append(
            "FOTO GENERICA: la foto de la semilla aparece en listados con otro nombre (" + ejemplos + "). "
            "No se sumo por foto. Repite la busqueda por imagen con la foto real de otro proveedor del mismo producto."
        )

    dentro, fuera = [], []
    for f in filas:
        por_foto = bool(foto_semilla) and foto(f) == foto_semilla and (not foto_generica or f is semilla)
        (dentro if (por_foto or coincide_nombre(f)) else fuera).append(f)

    dentro.sort(key=lambda f: -f.get("totalSoldUnits", 0))
    # En "no coinciden" van primero los que comparten foto con algun listado que si coincide
    # (candidatos a ser el mismo producto con otro nombre); los privados y de plantilla, al final.
    fotos_dentro = {foto(f) for f in dentro} - ({foto_semilla} if foto_generica else set())
    no_producto = re.compile(r"\bpriv|obsequi|envio prioritario|bolsas? de regalo")
    fuera.sort(key=lambda f: (foto(f) not in fotos_dentro, bool(no_producto.search(norm(f.get("name")))),
                              -f.get("totalSoldUnits", 0)))

    def total(fs):
        return sum(f.get("totalSoldUnits", 0) for f in fs)

    pais = (args.pais or "").upper()
    if pais and pais not in ETAPAS_PAIS:
        avisos.append(f"no hay rangos de etapa para {pais}; se usan los de Colombia (para un mercado chico, usa --pais GT)")
    etapas = ETAPAS_PAIS.get(pais, ETAPAS)
    techo_validacion = next(lim for lim, nombre in etapas if nombre == "validacion") - 1
    max_prov = args.max_proveedores if args.max_proveedores is not None else MAX_PROV_PAIS.get(pais, 6)
    proveedores = sorted({norm(proveedor(f)) for f in dentro})
    misma_foto = [f for f in dentro if foto_semilla and foto(f) == foto_semilla and not foto_generica]
    activos = [f for f in dentro if f.get("status") == "ACTIVE"]
    dormidos = [f for f in dentro if not f.get("soldUnitsLast30Days")]
    sospechosos = [f for f in dentro if f.get("suspectedSalesAdjustment")]
    mercado = total(dentro)

    resumen = {
        "ventas_listado_semilla": semilla.get("totalSoldUnits") if semilla else None,
        "ventas_mismo_listado_misma_foto": total(misma_foto) if (semilla and not foto_generica) else None,
        "foto_generica": foto_generica,
        "ventas_mismo_producto": mercado,
        "ventas_sin_sospechosos": mercado - total(sospechosos),
        "proveedores": len(proveedores),
        "listados": len(dentro),
        "pais_rangos": pais if pais in ETAPAS_PAIS else "CO",
        "etapa": etapa_de(mercado, etapas),
        "apenas_pasado_de_validacion": techo_validacion < mercado <= techo_validacion * 1.25,
        "ventas_30d": sum(f.get("soldUnitsLast30Days", 0) for f in dentro),
        "ventas_7d": sum(f.get("soldUnitsLast7Days", 0) for f in dentro),
        "ventas_listados_activos": total(activos),
        "ventas_listados_inactivos": mercado - total(activos),
        "ventas_listados_sin_venta_30d": total(dormidos),
        "ventas_sospechosas_ajuste_stock": total(sospechosos),
        "max_proveedores_usado": max_prov,
        "pasa_demanda": (len(proveedores) <= max_prov) if dentro else None,
        # Excepcion de Juan (2026-08-23): muchos proveedores con pocas ventas no es saturacion,
        # es un producto que nadie supo comunicar. Se marca para que se revise, no se aprueba solo.
        "muchos_proveedores_pocas_ventas": bool(dentro) and len(proveedores) > max_prov and mercado <= techo_validacion,
        "avisos": avisos,
    }

    if args.json:
        resumen["coinciden"] = [
            {"externalId": f.get("externalId"), "nombre": f.get("name"), "proveedor": proveedor(f),
             "total": f.get("totalSoldUnits"), "ventas30d": f.get("soldUnitsLast30Days"),
             "estado": f.get("status"), "precio": f.get("salePrice"), "stock": f.get("stock"),
             "appUrl": f.get("appUrl")}
            for f in dentro
        ]
        resumen["no_coinciden_top"] = [
            {"nombre": f.get("name"), "total": f.get("totalSoldUnits"), "foto": foto(f)} for f in fuera[: args.top]
        ]
        json.dump(resumen, sys.stdout, ensure_ascii=False, indent=1)
        print()
        return

    for a in avisos:
        print("AVISO:", a)
    print("== SUMA DE MERCADO ==")
    for k, v in resumen.items():
        if k != "avisos":
            print(f"{k:>34}: {v}")
    print("\nProveedores (" + str(len(proveedores)) + "):")
    for nombre_prov in proveedores:
        print("  -", nombre_prov[:60])
    print("\n-- Coinciden (entran en la suma) --")
    print(ENCABEZADO)
    for f in dentro:
        print(linea(f))
    if args.top > 0:
        print("\n-- NO coinciden (revisa que ninguno sea el mismo producto con otro nombre) --")
        print(ENCABEZADO)
    for f in fuera[: args.top]:
        print(linea(f))
    if len(fuera) > args.top:
        print(f"... y {len(fuera) - args.top} mas (usa --top N para ver mas)")
    if avisos:
        print(f"\n({len(avisos)} aviso(s) arriba)")


# ---------------------------------------------------------------------------------------------
# Paso O: operadores por embudo a partir de respuestas de search_ads.

MAX_OPERADORES_EMBUDO = 8  # Juan (2026-11): mas de 8 operadores distintos en un embudo es demasiada competencia
DIAS_CONFIRMADO = 7  # un anuncio que lleva 7 dias o mas gastando es competencia confirmada
ENJAMBRE_NUEVOS_7D = 6  # cautela de esta skill: tantos operadores nuevos en 7 dias = el producto se esta llenando

WHATSAPP_RE = re.compile(r"wa\.me|wa\.link|whatsapp\.com|api\.whatsapp")
PERFILES_RE = re.compile(r"(^|\.)(instagram\.com|facebook\.com|fb\.me|m\.me|messenger\.com|tiktok\.com)$")
HOSTS_COMPARTIDOS = ("myshopify.com", "vercel.app", "netlify.app", "wixsite.com", "mitiendanube.com",
                     "godaddysites.com", "blogspot.com", "carrd.co", "linktr.ee")
EN_RE = re.compile(r"\b(the|and|your|you|with|this|for|no more|hair|skin|now|get|free shipping|order)\b")
ES_RE = re.compile(r"\b(el|la|los|las|de|que|con|tu|para|y|en|sin|por|envio|gratis|paga|pago)\b")


def filas_ads(ruta):
    if ruta == "-":
        doc = json.load(sys.stdin)
    else:
        with open(ruta, encoding="utf-8") as fh:
            doc = json.load(fh)
    data = doc.get("data", doc) if isinstance(doc, dict) else doc
    return [a for a in data if isinstance(a, dict) and ("advertiserName" in a or "publisherId" in a)]


def texto_ad(a):
    partes = []
    for k, v in a.items():
        if isinstance(v, str) and (k in ("title", "copyPreview", "body", "description", "caption", "linkTitle",
                                         "linkDescription", "advertiserName") or "copy" in k.lower()
                                   or "body" in k.lower()):
            partes.append(v)
        elif isinstance(v, list) and ("bod" in k.lower() or "cop" in k.lower() or "title" in k.lower()):
            partes.extend(x for x in v if isinstance(x, str))
    return norm(" ".join(partes))


def dominio(host):
    host = (host or "").lower().split(":")[0]
    host = host[4:] if host.startswith("www.") else host
    if not host or any(host.endswith(h) for h in HOSTS_COMPARTIDOS):
        return host
    partes = host.split(".")
    if len(partes) >= 3 and partes[-2] in ("com", "net", "org", "gov", "edu", "co") and len(partes[-1]) == 2:
        return ".".join(partes[-3:])
    return ".".join(partes[-2:])


def embudo_y_operador(a):
    url = a.get("landingUrl") or ""
    cta = norm(a.get("cta"))
    try:
        u = urlparse(url)
    except ValueError:
        u = urlparse("")
    host = (u.hostname or "").lower()
    nombre = norm(a.get("advertiserName")) or "?"
    if WHATSAPP_RE.search(host) or "whatsapp" in cta:
        tel = (parse_qs(u.query).get("phone") or [""])[0]
        return "whatsapp", ("tel:" + tel[-10:]) if tel else ("fanpage:" + nombre)
    if "mensaje" in cta or "message" in cta or (host and PERFILES_RE.search(host) and ("m.me" in host or "messenger" in host)):
        return "whatsapp", "fanpage:" + nombre  # "enviar mensaje" cuenta como embudo de chat
    if host and PERFILES_RE.search(host):
        return "otros", "fanpage:" + nombre
    if host:
        return "tienda", dominio(host)
    return "otros", "fanpage:" + nombre


def idioma(texto):
    en, es = len(EN_RE.findall(texto)), len(ES_RE.findall(texto))
    return "ingles" if en >= 2 and en > es else "espanol"


def fecha(valor):
    try:
        return datetime.date.fromisoformat((valor or "")[:10])
    except ValueError:
        return None


def calcular_oferta(rutas, patron=None, excluir=None, hoy=None):
    hoy = hoy or datetime.date.today()
    patron = re.compile(patron) if patron else None
    excluir = re.compile(excluir) if excluir else None
    vistos, ruido, operadores = set(), [], {}
    for ruta in rutas:
        for a in filas_ads(ruta):
            clave = a.get("externalId") or a.get("id")
            if clave in vistos:
                continue
            vistos.add(clave)
            texto = texto_ad(a)
            if (patron and not patron.search(texto)) or (excluir and excluir.search(texto)):
                ruido.append(a)
                continue
            emb, op = embudo_y_operador(a)
            lengua = idioma(texto)
            grupo = "internacional" if lengua == "ingles" else emb
            o = operadores.setdefault((grupo, op), {
                "embudo": grupo, "operador": op, "fanpages": set(), "anuncios": 0, "max_dias": 0,
                "inicio": None, "ultimo_visto_hace": None, "ejemplo": ""})
            o["fanpages"].add(a.get("advertiserName") or "?")
            o["anuncios"] += 1
            o["max_dias"] = max(o["max_dias"], a.get("activeDays") or 0)
            ini = fecha(a.get("startDate"))
            if ini and (o["inicio"] is None or ini < o["inicio"]):
                o["inicio"] = ini
            st = a.get("staleDays")
            if st is not None:
                o["ultimo_visto_hace"] = st if o["ultimo_visto_hace"] is None else min(o["ultimo_visto_hace"], st)
            if not o["ejemplo"]:
                o["ejemplo"] = (a.get("copyPreview") or a.get("title") or "")[:80].replace("\n", " ")
    embudos = {}
    for o in operadores.values():
        o["confirmado"] = o["max_dias"] >= DIAS_CONFIRMADO
        o["nuevo_7d"] = bool(o["inicio"] and (hoy - o["inicio"]).days <= 7)
        e = embudos.setdefault(o["embudo"], {"operadores": 0, "confirmados": 0, "probando": 0, "nuevos_7d": 0})
        e["operadores"] += 1
        e["confirmados" if o["confirmado"] else "probando"] += 1
        e["nuevos_7d"] += o["nuevo_7d"]
    for nombre in ("tienda", "whatsapp"):
        embudos.setdefault(nombre, {"operadores": 0, "confirmados": 0, "probando": 0, "nuevos_7d": 0})
    lista = sorted(operadores.values(), key=lambda o: (o["embudo"], -o["max_dias"], -o["anuncios"]))
    return {
        "fecha": hoy.isoformat(),
        "anuncios_validos": sum(o["anuncios"] for o in lista),
        "anuncios_ruido": len(ruido),
        "embudos": embudos,
        "nuevos_7d_total": sum(e["nuevos_7d"] for k, e in embudos.items() if k != "internacional"),
        "operadores": [dict(o, fanpages=sorted(o["fanpages"]), inicio=o["inicio"].isoformat() if o["inicio"] else None)
                       for o in lista],
        "ruido_ejemplos": [f"{a.get('advertiserName')}: {(a.get('copyPreview') or a.get('title') or '')[:60]}"
                           for a in ruido[:6]],
    }


def cmd_oferta(args):
    hoy = fecha(args.hoy) if args.hoy else None
    r = calcular_oferta(args.archivos, args.patron, args.excluir, hoy)
    if args.json:
        json.dump(r, sys.stdout, ensure_ascii=False, indent=1)
        print()
        return
    print(f"== OFERTA ({r['fecha']}) == anuncios del producto: {r['anuncios_validos']} | ruido descartado: {r['anuncios_ruido']}")
    for nombre in ("tienda", "whatsapp", "otros", "internacional"):
        e = r["embudos"].get(nombre)
        if not e:
            continue
        alerta = "  <-- MAS DE 8" if nombre in ("tienda", "whatsapp") and e["operadores"] > MAX_OPERADORES_EMBUDO else ""
        print(f"{nombre:>13}: {e['operadores']:>2} operadores ({e['confirmados']} confirmados >=7d, "
              f"{e['probando']} probando) | entraron en 7 dias: {e['nuevos_7d']}{alerta}")
    print(f"\n{'embudo':<13} {'dias':>4} {'ads':>3} {'inicio':<10} operador / fanpages")
    for o in r["operadores"]:
        print(f"{o['embudo']:<13} {o['max_dias']:>4} {o['anuncios']:>3} {o['inicio'] or '-':<10} "
              f"{o['operador'][:34]} / {', '.join(o['fanpages'])[:50]}")
    if r["ruido_ejemplos"]:
        print("\nRuido (no coincide con --patron; revisa que ninguno sea el producto):")
        for x in r["ruido_ejemplos"]:
            print("  -", x)
    print("\nOJO: la biblioteca de Dropkiller es una muestra. Esto es un MINIMO; verifica en la Ad Library de Meta.")


# ---------------------------------------------------------------------------------------------
# Veredicto: V + D + O con las reglas del metodo.

def calcular_veredicto(suma, oferta, pais="CO", stock=None, costo=None, precio=None, o_verificada=False):
    pais = (pais or suma.get("pais_rangos") or "CO").upper()
    piso, techo = rango_validacion(pais)
    descartes, reservas, avisos, ventajas = [], [], [], []
    mercado = suma.get("ventas_mismo_producto") or 0
    etapa = suma.get("etapa")
    prov, max_prov = suma.get("proveedores") or 0, suma.get("max_proveedores_usado") or MAX_PROV_PAIS.get(pais, 6)

    # V
    if etapa in ("saturacion", "quemado"):
        descartes.append(f"V: {mercado} ventas en el mercado = {etapa}")
    elif etapa == "escalado":
        (reservas if suma.get("apenas_pasado_de_validacion") else descartes).append(
            f"V: {mercado} ventas = escalado" + (" (apenas pasado del techo)" if suma.get("apenas_pasado_de_validacion") else ""))
    elif etapa == "nuevo":
        reservas.append(f"V: {mercado} ventas = todavia no validado (piso {piso})")
    if suma.get("foto_generica"):
        avisos.append("la foto del candidato es generica: confirma la suma con la foto real")
    sin_sosp = suma.get("ventas_sin_sospechosos")
    if sin_sosp is not None and sin_sosp != mercado and etapa_de(sin_sosp, ETAPAS_PAIS.get(pais, ETAPAS)) != etapa:
        avisos.append(f"sin los ajustes de stock sospechosos serian {sin_sosp} ventas: la etapa es dudosa")

    # D
    if prov > max_prov:
        if suma.get("muchos_proveedores_pocas_ventas"):
            reservas.append(f"D: {prov} proveedores (max {max_prov}) pero con pocas ventas: nadie lo supo vender")
        else:
            descartes.append(f"D: {prov} proveedores (max {max_prov})")

    # O
    emb = oferta.get("embudos", {})
    t, w = emb.get("tienda", {}), emb.get("whatsapp", {})
    cerrados = [n for n, e in (("tienda", t), ("whatsapp", w)) if e.get("confirmados", 0) > MAX_OPERADORES_EMBUDO]
    if len(cerrados) == 2:
        descartes.append(f"O: tienda {t.get('confirmados')} y WhatsApp {w.get('confirmados')} operadores confirmados (max 8)")
    abiertos = [n for n in ("tienda", "whatsapp") if n not in cerrados]
    mejor = min(abiertos, key=lambda n: (emb.get(n, {}).get("operadores", 0), n)) if abiertos else None
    if mejor and emb[mejor].get("operadores", 0) > MAX_OPERADORES_EMBUDO:
        reservas.append(f"O: el embudo menos lleno ({mejor}) ya tiene {emb[mejor]['operadores']} operadores "
                        "contando a los que estan probando")
    nuevos = oferta.get("nuevos_7d_total", 0)
    if nuevos >= 2 * ENJAMBRE_NUEVOS_7D:
        descartes.append(f"O: enjambre fuerte, {nuevos} operadores entraron en los ultimos 7 dias "
                         "(se esta quemando en tiempo real)")
    elif nuevos >= ENJAMBRE_NUEVOS_7D:
        reservas.append(f"O: enjambre, {nuevos} operadores entraron en los ultimos 7 dias (se va a llenar)")
    total_ops = t.get("operadores", 0) + w.get("operadores", 0) + emb.get("otros", {}).get("operadores", 0)
    if total_ops == 0 and mercado >= piso:
        reservas.append("O: cero anunciantes encontrados con ventas reales: prueba mas terminos o se vende por otro canal")
    intl = emb.get("internacional", {}).get("operadores", 0)
    if intl:
        avisos.append(f"{intl} anunciante(s) internacional(es) en otro idioma pautan en el pais (contados aparte)")
    if not o_verificada:
        avisos.append("O medida en la biblioteca de Dropkiller (muestra): verificala en la Ad Library de Meta antes de pautar")

    # Testeable esta semana
    if stock is None:
        vivos = [c for c in suma.get("coinciden", []) if c.get("estado") == "ACTIVE" and (c.get("stock") or 0) > 0]
        stock = max((c.get("stock") or 0 for c in vivos), default=None)
    if stock is not None and stock < 80:
        reservas.append(f"stock: el mejor proveedor abierto tiene {stock} unidades (minimo ~80-100 para pautar)")

    # Ventana y margen
    v7 = suma.get("ventas_7d") or 0
    if v7 and mercado <= techo:
        dias = (techo - mercado) / (v7 / 7)
        texto = f"ventana: al ritmo actual ({v7:.0f}/semana) cruza las {techo} ventas en ~{dias:.0f} dias"
        (reservas if dias < 7 else avisos).append(
            texto + (": sale de validacion esta semana, entra ya o no entres" if dias < 7 else ""))
    if costo and precio:
        if precio < 3 * costo:
            avisos.append(f"margen: precio {precio:.0f} es {precio / costo:.1f}x el costo (referencia ~3x)")
        avisos.append(f"CPA maximo ~{0.2 * precio:.0f} (20% del precio); escalar por debajo de {0.1 * precio:.0f}")
    if mejor and emb[mejor].get("operadores", 0) <= 3:
        ventajas.append(f"embudo {mejor} casi libre ({emb[mejor].get('operadores', 0)} operadores)")
    if nuevos <= 2 and total_ops:
        ventajas.append("la competencia no esta acelerando")

    veredicto = "DESCARTADO" if descartes else ("CON RESERVA" if reservas else "DESPEJADO")
    return {"veredicto": veredicto, "embudo_recomendado": mejor if veredicto != "DESCARTADO" else None,
            "fuente_O": "Ad Library de Meta" if o_verificada else "Dropkiller (sin verificar)",
            "ventas_mercado": mercado, "etapa": etapa, "proveedores": prov,
            "tienda": t, "whatsapp": w, "nuevos_7d": nuevos, "stock_proveedor_abierto": stock,
            "descartes": descartes, "reservas": reservas, "avisos": avisos, "ventajas": ventajas}


def cmd_veredicto(args):
    with open(args.suma, encoding="utf-8") as fh:
        suma = json.load(fh)
    if args.oferta_json:
        with open(args.oferta_json, encoding="utf-8") as fh:
            oferta = json.load(fh)
    else:
        oferta = calcular_oferta(args.ads, args.patron, args.excluir, fecha(args.hoy) if args.hoy else None)
    r = calcular_veredicto(suma, oferta, args.pais, args.stock, args.costo, args.precio, args.o_verificada)
    if args.json:
        json.dump(r, sys.stdout, ensure_ascii=False, indent=1)
        print()
        return
    print(f"== {r['veredicto']} ==" + (f"  entrar por: {r['embudo_recomendado']}" if r["embudo_recomendado"] else ""))
    print(f"V {r['ventas_mercado']} ({r['etapa']}) | D {r['proveedores']} proveedores | O tienda "
          f"{r['tienda'].get('operadores', 0)} / WhatsApp {r['whatsapp'].get('operadores', 0)} "
          f"(nuevos en 7 dias: {r['nuevos_7d']}) | fuente O: {r['fuente_O']}")
    for titulo, clave in (("Descarta", "descartes"), ("Reserva", "reservas"), ("Ventaja", "ventajas"), ("Ojo", "avisos")):
        for x in r[clave]:
            print(f"  {titulo}: {x}")



def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("triage", help="primer filtro de candidatos con banderas de descarte")
    g.add_argument("--pais", help="codigo ISO: ajusta el rango de ventas y el maximo de proveedores de la bandera PROV")
    g.add_argument("--min-total", type=int, default=None, help="piso de ventas totales (defecto: el del pais, CO 100)")
    g.add_argument("--max-total", type=int, default=None, help="techo de ventas totales (defecto: el del pais, CO 2000)")
    g.add_argument("--todo", action="store_true", help="no quitar los listados fuera del rango de ventas")
    g.add_argument("archivos", nargs="+")
    g.set_defaults(fn=cmd_triage)

    fi = sub.add_parser("ficha", help="datos completos de uno o varios listados por externalId")
    fi.add_argument("--ids", required=True, help="externalId separados por coma")
    fi.add_argument("archivos", nargs="+")
    fi.set_defaults(fn=cmd_ficha)

    t = sub.add_parser("tabla", help="tabla corta de productos")
    t.add_argument("--sin-ordenar", action="store_true", help="conserva el orden recibido (relevancia de la busqueda)")
    t.add_argument("archivos", nargs="+")
    t.set_defaults(fn=cmd_tabla)

    s = sub.add_parser("suma", help="ventas totales del mercado para un producto")
    s.add_argument("--patron", help="regex sobre el nombre en minusculas y sin tildes")
    s.add_argument("--excluir", help="regex de nombres que NO son el producto")
    s.add_argument("--semilla", help="externalId del candidato (suma aparte los listados con su misma foto)")
    s.add_argument("--pais", help="codigo ISO del pais (CO, EC, GT, ES, MX, PE...): ajusta etapas y maximo de proveedores")
    s.add_argument("--max-proveedores", type=int, default=None, help="sobrescribe el maximo del pais (CO 6, MX 4, GT y PE 2)")
    s.add_argument("--top", type=int, default=10, help="cuantos 'no coinciden' mostrar (defecto 10)")
    s.add_argument("--json", action="store_true")
    s.add_argument("archivos", nargs="+")
    s.set_defaults(fn=cmd_suma)

    o = sub.add_parser("oferta", help="paso O: operadores por embudo a partir de respuestas de search_ads")
    o.add_argument("--patron", help="regex sobre el texto del anuncio (minusculas, sin tildes): deja solo el producto")
    o.add_argument("--excluir", help="regex de anuncios que NO son el producto")
    o.add_argument("--hoy", help="fecha de referencia YYYY-MM-DD (defecto: hoy)")
    o.add_argument("--json", action="store_true")
    o.add_argument("archivos", nargs="+", help="respuestas JSON de search_ads (varios terminos se unen sin repetir)")
    o.set_defaults(fn=cmd_oferta)

    v = sub.add_parser("veredicto", help="DESPEJADO / CON RESERVA / DESCARTADO a partir de V, D y O")
    v.add_argument("--suma", required=True, help="salida de 'suma --json' guardada en un archivo")
    v.add_argument("--oferta-json", help="salida de 'oferta --json' guardada en un archivo")
    v.add_argument("--patron", help="si se pasan archivos de search_ads en vez de --oferta-json")
    v.add_argument("--excluir")
    v.add_argument("--hoy")
    v.add_argument("--pais", default="CO")
    v.add_argument("--stock", type=int, help="stock del proveedor abierto (defecto: el mayor entre los listados activos)")
    v.add_argument("--costo", type=float, help="precio del proveedor")
    v.add_argument("--precio", type=float, help="precio de venta al publico que piensas usar")
    v.add_argument("--o-verificada", action="store_true", help="la O se confirmo en la Ad Library de Meta")
    v.add_argument("--json", action="store_true")
    v.add_argument("ads", nargs="*", help="respuestas de search_ads (alternativa a --oferta-json)")
    v.set_defaults(fn=cmd_veredicto)

    args = p.parse_args()
    if args.cmd == "veredicto" and not (args.oferta_json or args.ads):
        p.error("veredicto necesita --oferta-json o archivos de search_ads")
    if args.cmd == "suma" and not (args.patron or args.semilla):
        p.error("suma necesita --patron o --semilla")
    args.fn(args)


if __name__ == "__main__":
    main()
