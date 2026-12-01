#!/usr/bin/env python3
"""Herramientas para leer resultados del MCP de Dropkiller sin cargarlos en contexto.

Uso:
  python3 mercado.py triage ARCHIVO [ARCHIVO...]     (primer filtro de candidatos, paso V)
  python3 mercado.py ficha  --ids ID1,ID2 ARCHIVO [ARCHIVO...]   (UUID, familia, foto y enlaces)
  python3 mercado.py tabla  [--sin-ordenar] ARCHIVO [ARCHIVO...]
  python3 mercado.py suma   --patron REGEX [--excluir REGEX] [--semilla EXTERNAL_ID]
                            [--max-proveedores N] [--json] ARCHIVO [ARCHIVO...]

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
"""
import argparse
import datetime
import json
import re
import sys
import unicodedata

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


def cmd_triage(args):
    filas, _ = cargar(args.archivos)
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


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("triage", help="primer filtro de candidatos con banderas de descarte")
    g.add_argument("--pais", help="codigo ISO: ajusta el maximo de proveedores de la bandera PROV")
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

    args = p.parse_args()
    if args.cmd == "suma" and not (args.patron or args.semilla):
        p.error("suma necesita --patron o --semilla")
    args.fn(args)


if __name__ == "__main__":
    main()
