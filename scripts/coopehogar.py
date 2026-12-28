#!/usr/bin/env python3
"""Consulta productos, precios, stock y promos de coopehogar.coop. Solo lectura, sin dependencias."""

import argparse
import html
import http.client
import itertools
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime

API = "https://api.coopehogar.coop/api/"
API_WEB = "https://www.coopehogar.coop/ws/index.php/"
WEB = "https://www.coopehogar.coop/producto/cod/"
ORDENES = {"relevancia": 0, "precio": 3, "precio-desc": 4}
CATEGORIA_PRUEBA = ("1730", "Heladeras")
ESPERAS = (1, 3)
CONECTORES = set("a al con de del e el en la las los o para por un una y".split())


class ErrorCoope(Exception):
    pass


def pedir(ruta, cuerpo=None, base=API):
    datos = None if cuerpo is None else json.dumps(cuerpo).encode()
    pedido = urllib.request.Request(base + ruta, datos, {"Content-Type": "application/json"})
    try:
        contenido = json.loads(descargar(pedido))
    except urllib.error.HTTPError as e:
        raise ErrorCoope(f"{ruta}: la API respondió HTTP {e.code}. Puede haber cambiado.") from e
    except (OSError, http.client.HTTPException) as e:
        raise ErrorCoope(f"{ruta}: no se pudo conectar ({e}).") from e
    except ValueError as e:
        raise ErrorCoope(f"{ruta}: la respuesta no es JSON. La API puede haber cambiado.") from e
    if not isinstance(contenido, dict) or contenido.get("estado") != 1:
        mensaje = contenido.get("mensaje") if isinstance(contenido, dict) else contenido
        raise ErrorCoope(f"{ruta}: {mensaje}")
    return campo(contenido, "datos")


def descargar(pedido):
    for espera in (*ESPERAS, None):
        try:
            with urllib.request.urlopen(pedido, timeout=30) as respuesta:
                return respuesta.read()
        except (OSError, http.client.HTTPException) as e:
            transitorio = not isinstance(e, urllib.error.HTTPError) or e.code == 429 or e.code >= 500
            if espera is None or not transitorio:
                raise
            time.sleep(espera)


def pedir_lista(ruta):
    try:
        return pedir(ruta) or []
    except ErrorCoope as e:
        if "No se encontraron valores" in str(e):
            return []
        raise


def campo(origen, nombre):
    if not isinstance(origen, dict) or nombre not in origen:
        raise ErrorCoope(f"Falta el campo '{nombre}' en la respuesta. La API cambió: hay que actualizar el script.")
    return origen[nombre]


def numero(origen, nombre):
    valor = campo(origen, nombre)
    try:
        return round(float(valor), 2)
    except (TypeError, ValueError) as e:
        raise ErrorCoope(f"El campo '{nombre}' no es un número: {valor!r}. La API cambió.") from e


def producto(a):
    precio = numero(a, "precio")
    anterior = numero(a, "precio_anterior")
    codigo = str(campo(a, "cod_interno"))
    return {
        "codigo": codigo,
        "nombre": campo(a, "descripcion"),
        "marca": campo(a, "marca_desc"),
        "categoria": campo(a, "categoria_desc"),
        "precio_asociado": precio,
        "precio_no_asociado": numero(a, "precio_no_asociado"),
        "precio_anterior": anterior if anterior > precio else None,
        "promo_hasta": campo(a, "vigencia_promo"),
        "precio_sin_impuestos": numero(a, "precio_sin_imp_nac"),
        "stock": numero(a, "stock"),
        "cuotas": [
            {
                "cuotas": f["cuotas"],
                "valor": f["precio_cuota"],
                "sin_interes": bool(f.get("sin_interes")),
                "con": [e["descripcion"] for e in f.get("bancos", []) + f.get("tarjetas", [])],
            }
            for f in campo(a, "financiaciones_destacadas") or []
        ],
        "link": WEB + codigo,
    }


def paginar(ruta, cuerpo):
    vistos, total = {}, 0
    for pagina in itertools.count():
        if pagina:
            time.sleep(0.5)
        datos = pedir(ruta, {**cuerpo, "pagina": pagina})
        total = int(numero(datos, "cantidad_articulos"))
        articulos = campo(datos, "articulos")
        nuevos = {p["codigo"]: p for p in map(producto, articulos) if p["codigo"] not in vistos}
        vistos.update(nuevos)
        if not nuevos or len(vistos) >= total:
            break
    return {"total": total, "completo": len(vistos) == total, "productos": list(vistos.values())}


def marcas_disponibles(ruta, cuerpo):
    return [
        {
            "id": str(campo(m, "id_marca")),
            "marca": campo(m, "marca_desc"),
            "productos": int(numero(m, "cantidad")),
            "desde": numero(m, "preciomenor"),
            "hasta": numero(m, "preciomayor"),
        }
        for m in campo(pedir(ruta, {**cuerpo, "pagina": 0}), "marcas")
    ]


def consultar(ruta, cuerpo, minimo=None, maximo=None, marcas=(), ofertas=False):
    filtros = dict(cuerpo["filtros"])
    if minimo is not None:
        filtros["preciomenor"] = minimo
    if maximo is not None:
        filtros["preciomayor"] = maximo
    if ofertas:
        filtros["ofertas"] = True
    pedidas = {normalizar(m) for m in marcas}
    if pedidas:
        disponibles = {normalizar(m["marca"]): m for m in marcas_disponibles(ruta, cuerpo)}
        faltan = pedidas - disponibles.keys()
        if faltan:
            hay = ", ".join(m["marca"] for m in disponibles.values()) or "ninguna"
            raise ErrorCoope(f"No hay productos de: {', '.join(sorted(faltan))}. Marcas disponibles: {hay}.")
        filtros["marca"] = [{"id": disponibles[m]["id"]} for m in pedidas]

    resultado = paginar(ruta, {**cuerpo, "filtros": filtros})
    for p in resultado["productos"]:
        if not cumple(p, minimo, maximo, pedidas, ofertas):
            raise ErrorCoope(f"La API no respetó los filtros (devolvió {p['codigo']}). Puede haber cambiado.")
    return resultado


def cumple(p, minimo=None, maximo=None, marcas=(), ofertas=False):
    return (
        (minimo is None or p["precio_asociado"] >= minimo)
        and (maximo is None or p["precio_asociado"] <= maximo)
        and (not marcas or normalizar(p["marca"]) in marcas)
        and (not ofertas or bool(p["promo_hasta"] or p["precio_anterior"]))
    )


def categorias(texto=""):
    todas = {c["id_categoria"]: c for c in pedir("categorias/listado")}

    def camino(c):
        nombres, visitadas = [], set()
        while c and c["id_categoria"] not in visitadas:
            visitadas.add(c["id_categoria"])
            nombres.append(c["descripcion"])
            c = todas.get(c["id_categoria_padre"])
        return " > ".join(reversed(nombres))

    buscado = normalizar(texto)
    return [
        {"id": i, "nombre": c["descripcion"], "camino": camino(c)}
        for i, c in todas.items()
        if buscado in normalizar(c["descripcion"])
    ]


def consulta_categoria(id_categoria, orden="relevancia"):
    return "articulos/pagina", {
        "id_busqueda": id_categoria,
        "orden": ORDENES[orden],
        "filtros": {"tipo_seleccion": "categoria"},
    }


def listar(id_categoria, orden="relevancia", **filtros):
    return consultar(*consulta_categoria(id_categoria, orden), **filtros)


def buscar(termino, orden="relevancia", **filtros):
    # Sin "version" la API responde 500.
    cuerpo = {
        "orden": ORDENES[orden],
        "version": "elastic",
        "filtros": {"tipo_seleccion": "busqueda", "termino": termino},
    }
    resultado = consultar("articulos/pagina_busqueda", cuerpo, **filtros)
    productos = resultado["productos"]
    ausentes = [palabras_ausentes(termino, p) for p in productos]
    en_ninguno = [w for w in (ausentes[0] if ausentes else []) if all(w in a for a in ausentes)]
    for p, palabras in zip(productos, ausentes):
        p["palabras_ausentes"] = [w for w in palabras if w not in en_ninguno]
    return {"palabras_en_ninguno": en_ninguno, **resultado}


def palabras_ausentes(termino, p):
    nombre = normalizar(p["nombre"])
    texto = normalizar(f"{nombre} {p['marca']} {p['categoria']}")
    palabras = [w for w in re.findall(r"\w+", normalizar(termino)) if w not in CONECTORES]
    # Los números van solo contra el nombre: hay categorías como 'Más de 50"'.
    return [
        w
        for w in palabras
        if not re.search(rf"\b{re.escape(singular(w))}", nombre if re.search(r"\d", w) else texto)
    ]


def singular(palabra):
    return re.sub(r"(?<=[^aeiou])es$|s$", "", palabra) if len(palabra) > 4 else palabra


def marcas(id_categoria):
    return marcas_disponibles(*consulta_categoria(id_categoria))


def detalle(codigo):
    datos = pedir(f"articulo/detalle?cod_interno={codigo}")
    grupos = pedir_lista(f"articulo/atributos?cod_interno={codigo}")
    return {
        **producto(datos),
        "id_categoria": str(campo(datos, "id_categoria")),
        "promo_nombre": campo(datos, "descripcion_promo"),
        "promo_desde": campo(datos, "vigencia_general_desde"),
        "ean": campo(datos, "ean13"),
        "ficha": {
            g["clasificacion_descripcion"]: {a["atributo_descripcion"]: a["valor"] for a in g["atributos"]}
            for g in grupos
            if g["clasificacion_descripcion"] != "resumen"
        },
        "descripcion": limpiar(campo(datos, "desc_larga")),
        "fotos": campo(datos, "imagenes_max") or [],
    }


def relacionados(codigo):
    # Estas rutas no informan el vencimiento de la promo.
    def traer(ruta):
        return [producto({"vigencia_promo": None, **a}) for a in pedir_lista(f"{ruta}?cod_interno={codigo}")]

    resultado = {
        "alternativas": traer("articulos/relacionados"),
        "accesorios": traer("articulos/relacionados_up_cross_selling"),
    }
    if not any(resultado.values()):
        pedir(f"articulo/detalle?cod_interno={codigo}")
    return resultado


def promos(texto=""):
    hoy = datetime.now().strftime("%Y-%m-%d")
    buscado = normalizar(texto)
    resultado = []
    for p in pedir("contenido/ContenidoController/bloque_financiaciones", base=API_WEB):
        promo = {
            "nombre": limpiar(campo(p, "descripcion")),
            "detalle": limpiar(" ".join(campo(p, f"texto_{i}") or "" for i in (1, 2, 3))),
            "desde": campo(p, "fecha_desde"),
            "hasta": campo(p, "fecha_hasta"),
            "condiciones": limpiar(campo(p, "texto_legales")),
        }
        vigente = (promo["desde"] or hoy) <= hoy <= (promo["hasta"] or hoy)
        if vigente and buscado in normalizar(f"{promo['nombre']} {promo['detalle']} {promo['condiciones']}"):
            resultado.append(promo)
    return resultado


def verificar():
    def exigir(condicion, mensaje):
        if not condicion:
            raise ErrorCoope(mensaje)

    id_categoria, nombre = CATEGORIA_PRUEBA
    contexto = {}

    def productos_listados():
        exigir("listado" in contexto, "no se pudo probar porque falló el listado")
        return contexto["listado"]["productos"]

    def probar_categorias():
        exigir(
            any(c["id"] == id_categoria and c["nombre"] == nombre for c in categorias(nombre)),
            f"la categoría {nombre} ya no es la {id_categoria}",
        )

    def probar_listado():
        r = contexto["listado"] = listar(id_categoria, "precio")
        exigir(r["productos"], "el listado vino vacío")
        exigir(r["completo"], f"llegaron {len(r['productos'])} de {r['total']} productos")

    def probar_precios():
        productos = productos_listados()
        precios = [p["precio_asociado"] for p in productos]
        exigir(min(precios) > 0, "hay precios en cero")
        exigir(precios == sorted(precios), "el orden por precio ya no funciona")
        exigir(
            all(p["precio_asociado"] <= p["precio_no_asociado"] for p in productos),
            "hay precios de asociado mayores que los de no asociado",
        )

    def probar_busqueda():
        r = buscar("microondas")
        exigir(r["productos"], "la búsqueda no encontró microondas")
        exigir(r["completo"], f"llegaron {len(r['productos'])} de {r['total']} productos")

    def probar_detalle():
        esperado = productos_listados()[0]
        d = detalle(esperado["codigo"])
        exigir(d["precio_asociado"] == esperado["precio_asociado"], "el precio del detalle no coincide con el listado")
        exigir(d["ficha"], "la ficha técnica vino vacía")
        exigir(d["fotos"], "no vinieron las fotos")

    def probar_filtros():
        productos = productos_listados()
        medio = int(productos[len(productos) // 2]["precio_asociado"])
        marca = productos[0]["marca"]
        for nombre_filtro, filtro in (
            ("precio máximo", {"maximo": medio}),
            ("precio mínimo", {"minimo": medio}),
            ("marca", {"marcas": [marca]}),
            ("ofertas", {"ofertas": True}),
        ):
            local = {**filtro, "marcas": {normalizar(marca)}} if "marcas" in filtro else filtro
            esperados = {p["codigo"] for p in productos if cumple(p, **local)}
            obtenidos = {p["codigo"] for p in listar(id_categoria, **filtro)["productos"]}
            exigir(
                obtenidos == esperados,
                f"el filtro por {nombre_filtro} trajo {len(obtenidos)} productos y se esperaban {len(esperados)}",
            )

    def probar_relacionados():
        exigir(relacionados(productos_listados()[0]["codigo"])["alternativas"], "no vinieron alternativas")

    def probar_promos():
        exigir(promos(), "no vino ninguna promo bancaria vigente")

    fallas = 0
    for etiqueta, prueba in (
        ("categorías", probar_categorias),
        ("listado", probar_listado),
        ("precios", probar_precios),
        ("búsqueda", probar_busqueda),
        ("detalle", probar_detalle),
        ("filtros", probar_filtros),
        ("relacionados", probar_relacionados),
        ("promos bancarias", probar_promos),
    ):
        try:
            prueba()
            print(f"OK     {etiqueta}")
        except Exception as e:
            fallas += 1
            print(f"FALLA  {etiqueta}: {type(e).__name__}: {e}")
    return fallas


def normalizar(texto):
    sin_tildes = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in sin_tildes if unicodedata.category(c) != "Mn")


def limpiar(texto):
    plano = re.sub(r"<[^>]+>", " ", html.unescape(html.unescape(texto or "")))
    return re.sub(r"\s+", " ", plano).strip()


def pesos(valor):
    return f"${valor:,.0f}".replace(",", ".")


def linea(p, con_cuotas=False):
    promo = ""
    if p["precio_anterior"]:
        promo += f" (antes {pesos(p['precio_anterior'])})"
    if p["promo_hasta"]:
        promo += f" promo hasta {p['promo_hasta']}"
    partes = [
        p["codigo"],
        p["nombre"],
        p["marca"],
        p["categoria"],
        f"asociado {pesos(p['precio_asociado'])}{promo}",
        f"no asociado {pesos(p['precio_no_asociado'])}",
        f"stock {p['stock']:g}",
    ]
    if con_cuotas:
        partes.append("; ".join(map(texto_cuota, p["cuotas"])) or "sin cuotas informadas")
    if p.get("palabras_ausentes"):
        partes.append(f"no menciona: {', '.join(p['palabras_ausentes'])}")
    return " | ".join([*partes, p["link"]])


def texto_cuota(c):
    interes = "sin interés" if c["sin_interes"] else "con interés"
    return f"{c['cuotas']} cuotas {interes} de {pesos(c['valor'])} con {', '.join(c['con'])}"


def mostrar_listado(r, con_cuotas):
    print(f"{r['total']} productos en total, se muestran {len(r['productos'])}")
    if r.get("palabras_en_ninguno"):
        print(f"OJO: ningún resultado menciona: {', '.join(r['palabras_en_ninguno'])}")
    dudosos = sum(bool(p.get("palabras_ausentes")) for p in r["productos"])
    if dudosos:
        print(f"OJO: {dudosos} de los mostrados dicen 'no menciona': les falta parte de lo buscado")
    for p in r["productos"]:
        print(linea(p, con_cuotas))


def mostrar_detalle(d):
    print(linea(d))
    if d["promo_nombre"]:
        print(f"Promo: {d['promo_nombre']}, desde {d['promo_desde']} hasta {d['promo_hasta']}")
    print(f"Precio sin impuestos nacionales: {pesos(d['precio_sin_impuestos'])}")
    print(f"EAN: {d['ean']} | id de categoría: {d['id_categoria']}")
    for c in d["cuotas"]:
        print(texto_cuota(c))
    for grupo, atributos in d["ficha"].items():
        print(f"\n{grupo}")
        for nombre, valor in atributos.items():
            print(f"  {nombre}: {valor}")
    print(f"\nDescripción: {d['descripcion']}")
    print("\nFotos")
    for foto in d["fotos"]:
        print(f"  {foto}")


def mostrar_relacionados(r):
    for grupo, productos in r.items():
        print(f"\n{grupo.capitalize()}: {len(productos)}")
        for p in productos:
            print(linea(p))


def mostrar_promos(r, con_condiciones):
    print(f"{len(r)} promos vigentes")
    for p in r:
        print(f"{p['nombre']} | {p['detalle']} | desde {p['desde']} hasta {p['hasta']}")
        if con_condiciones:
            print(f"  {p['condiciones']}")


def codigo_numerico(texto):
    if not texto.isascii() or not texto.isdigit():
        raise argparse.ArgumentTypeError(f"tiene que ser un número, no {texto!r}")
    return texto


def entero_positivo(texto):
    if int(codigo_numerico(texto)) < 1:
        raise argparse.ArgumentTypeError("tiene que ser mayor que cero")
    return int(texto)


def monto(texto):
    return entero_positivo(texto.replace(".", ""))


def argumentos():
    parser = argparse.ArgumentParser(description=__doc__)
    comandos = parser.add_subparsers(dest="comando", required=True)
    formato = argparse.ArgumentParser(add_help=False)
    formato.add_argument("--json", action="store_true", help="salida en JSON")
    lista = argparse.ArgumentParser(add_help=False)
    lista.add_argument("--orden", choices=ORDENES, default="relevancia")
    lista.add_argument("--limite", type=entero_positivo, help="cuántos mostrar")
    lista.add_argument("--min", type=monto, dest="minimo", help="precio de asociado mínimo")
    lista.add_argument("--max", type=monto, dest="maximo", help="precio de asociado máximo")
    lista.add_argument("--marca", action="append", default=[], dest="marcas", help="se puede repetir")
    lista.add_argument("--ofertas", action="store_true", help="solo productos en promo o rebajados")
    lista.add_argument("--cuotas", action="store_true", help="mostrar las cuotas de cada producto")

    c = comandos.add_parser("categorias", parents=[formato], help="IDs de categorías")
    c.add_argument("texto", nargs="?", default="")
    c = comandos.add_parser("marcas", parents=[formato], help="marcas de una categoría, con cantidad y precios")
    c.add_argument("id_categoria", type=codigo_numerico)
    c = comandos.add_parser("listar", parents=[formato, lista], help="productos de una categoría")
    c.add_argument("id_categoria", type=codigo_numerico)
    c = comandos.add_parser("buscar", parents=[formato, lista], help="búsqueda por texto")
    c.add_argument("termino")
    c = comandos.add_parser("detalle", parents=[formato], help="precio, promo, cuotas, ficha y fotos de un producto")
    c.add_argument("codigo", type=codigo_numerico)
    c = comandos.add_parser("relacionados", parents=[formato], help="alternativas y accesorios de un producto")
    c.add_argument("codigo", type=codigo_numerico)
    c = comandos.add_parser("promos", parents=[formato], help="promos bancarias vigentes")
    c.add_argument("texto", nargs="?", default="", help="banco o tarjeta")
    c.add_argument("--condiciones", action="store_true", help="mostrar la letra chica")
    comandos.add_parser("verificar", help="controla que la API siga funcionando igual")
    args = parser.parse_args()
    if getattr(args, "minimo", None) and args.maximo and args.minimo > args.maximo:
        parser.error("--min no puede ser mayor que --max")
    return args


def main():
    args = argumentos()
    if args.comando == "verificar":
        return 1 if verificar() else 0

    if args.comando == "categorias":
        resultado = {"categorias": categorias(args.texto)}
    elif args.comando == "marcas":
        resultado = {"marcas": marcas(args.id_categoria)}
    elif args.comando == "detalle":
        resultado = detalle(args.codigo)
    elif args.comando == "relacionados":
        resultado = relacionados(args.codigo)
    elif args.comando == "promos":
        resultado = {"promos": promos(args.texto)}
    else:
        filtros = {"minimo": args.minimo, "maximo": args.maximo, "marcas": args.marcas, "ofertas": args.ofertas}
        if args.comando == "listar":
            resultado = listar(args.id_categoria, args.orden, **filtros)
        else:
            resultado = buscar(args.termino, args.orden, **filtros)
        if not resultado["completo"]:
            print(
                f"AVISO: la API informa {resultado['total']} productos y llegaron {len(resultado['productos'])}.",
                file=sys.stderr,
            )
        resultado["productos"] = resultado["productos"][: args.limite]

    fecha = datetime.now().strftime("%Y-%m-%d %H:%M")
    if args.json:
        print(json.dumps({"consultado": fecha, **resultado}, ensure_ascii=False, indent=1))
        return 0
    print(f"Consultado: {fecha}")
    if args.comando == "categorias":
        for c in resultado["categorias"]:
            print(f"{c['id']} | {c['camino']}")
    elif args.comando == "marcas":
        for m in resultado["marcas"]:
            print(f"{m['marca']} | {m['productos']} productos | {pesos(m['desde'])} a {pesos(m['hasta'])}")
    elif args.comando == "detalle":
        mostrar_detalle(resultado)
    elif args.comando == "relacionados":
        mostrar_relacionados(resultado)
    elif args.comando == "promos":
        mostrar_promos(resultado["promos"], args.condiciones)
    else:
        mostrar_listado(resultado, args.cuotas)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ErrorCoope as e:
        sys.exit(f"ERROR: {e}")
    except (KeyError, TypeError, AttributeError) as e:
        sys.exit(f"ERROR: la respuesta no tiene la forma esperada ({type(e).__name__}: {e}). La API cambió.")
