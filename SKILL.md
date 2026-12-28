---
name: coopehogar
description: Busca, lista y compara productos de CoopeHogar (coopehogar.coop, la tienda de hogar y tecnología de la Cooperativa Obrera), con precio de asociado, promos, cuotas, stock, ficha técnica, fotos y promos bancarias. Usar cuando se pregunte por productos, precios, stock o comparaciones en CoopeHogar o la Coope.
---

# Productos de CoopeHogar

No leas las páginas de listado de la web: el HTML llega sin productos. Usá
`scripts/coopehogar.py`, que está en la carpeta de esta skill y consulta la
misma API que la web. Necesita Python 3 e internet, sin instalar nada.

Si tu entorno bloquea la red, pedí acceso a `api.coopehogar.coop` y
`www.coopehogar.coop`. Si no lo conseguís, decí que no pudiste consultar: no
respondas con precios de memoria ni de otra fuente como si fueran actuales.

## Comandos

Desde la carpeta de esta skill, con `python3 scripts/coopehogar.py` adelante:

| Comando | Qué da |
|---|---|
| `categorias heladera` | IDs de las categorías que coinciden |
| `marcas 1730` | Marcas de una categoría, con cantidad y rango de precios |
| `listar 1730` | Todos los productos de una categoría |
| `buscar "microondas"` | Búsqueda por texto |
| `detalle 608015` | Precio, promo, cuotas, stock, ficha técnica y fotos |
| `relacionados 608015` | Alternativas y accesorios que sugiere la tienda |
| `promos coopeplus` | Promos bancarias vigentes. Sin texto, todas |
| `verificar` | Controla que la API siga funcionando igual |

Opciones de `listar` y `buscar`, que se pueden combinar:

- `--min 200000 --max 300000`: rango de precio de asociado
- `--marca samsung`: se puede repetir para sumar marcas
- `--ofertas`: solo productos en promo o rebajados
- `--orden`: `relevancia` (por defecto), `precio` o `precio-desc`
- `--cuotas`: agrega las cuotas de cada producto
- `--limite 10`: recorta lo que se muestra. El total informado sigue siendo el real

Además, `promos --condiciones` muestra la letra chica y `--json` anda en todos
menos `verificar`.

Ejemplo: `listar 1730 --marca samsung --marca bgh --max 2000000 --orden precio`

## Cómo trabajar

1. Para comparar un tipo de producto, buscá la categoría con `categorias` y
   traela con `listar`, con los filtros que hagan falta. Para algo puntual,
   usá `buscar`.
2. Filtrá con lo que pidió la persona. Si un límite importa, como el ancho,
   confirmá si es estricto: a veces queda afuera algo por milímetros.
3. Pedí `detalle` solo de los finalistas: ahí están las medidas y el consumo.
4. Si un dato visual importa y no está en la ficha, como hacia dónde abre la
   puerta, mirá las fotos: `curl -s -o /tmp/foto.jpg URL`. Aclará que lo
   sacaste de la foto.
5. Para las cuotas de los finalistas, revisá con `promos BANCO --condiciones`
   qué tarjeta exige cada una. Usá una sola palabra del banco: `promos chubut`.

## Qué incluir siempre en la respuesta

Aunque no lo pidan:

- **Fecha y hora** de la consulta
- De cada producto: **precio** que corresponda, **stock** y **link**
- **Vencimiento de la promo**. Si es una rebaja sin fecha, decilo
- **Cuotas sin interés** de los finalistas: cantidad, valor y con qué banco y
  tarjeta
- **Qué excluiste y por qué**, si el producto apareció en los resultados pero no
  corresponde a lo pedido, como una exhibidora al buscar heladeras
- **Qué no pudiste confirmar**, como un dato que falta en la ficha

Si son muchos productos, usá una tabla y dejá las cuotas para los finalistas.

## Cómo leer los datos

- **Precio**: `asociado` es para asociados de la Cooperativa Obrera y
  `no asociado`, para el resto. Si no sabés cuál le corresponde a la persona,
  mostrá los dos. `--min`, `--max` y `--orden` usan el de asociado. Según los
  términos de la tienda (12/2026), quien no es asociado puede hacer hasta dos
  pedidos a precio de asociado
- **Promo**: "antes" es el precio tachado. Avisá si vence pronto. Si hay
  "antes" sin vencimiento, es una rebaja sin fecha informada. En
  `relacionados` el vencimiento nunca figura: está en `detalle`
- **Cuotas**: las del producto dicen solo el banco, pero pueden valer para una
  tarjeta puntual. Con Credicoop, por ejemplo, las 18 eran solo para Cabal, y
  Visa y Mastercard tenían 12 (27/12/2026). Eso está en `promos`. Además, son
  solo las destacadas: puede haber otros bancos en `promos`, pero si dice
  "seleccionados" no asegures que el producto entra
- **Capacidad y medidas**: son texto libre ("386 neto / 407 bruto"). Compará
  neto con neto
- **Stock**: es el que informa la web, no el de una sucursal
- **Agotados**: pueden no aparecer en `listar`. Si falta un producto conocido,
  probá `detalle` con su código, que es el número final del link
- **Búsqueda sin resultados**: a veces una palabra de más la deja en 0.
  "heladera con freezer" da 0 y "heladera freezer", 60. "cafetera eléctrica"
  da 0 y "cafetera", decenas. Antes de decir que no hay, sacá palabras como
  "con", probá con menos o usá `categorias`
- **Búsqueda con de más**: mezcla accesorios. "microondas" también trae muebles
  y racks. Mirá la categoría de cada resultado
- **Búsqueda que ignora palabras**: "televisor 50" trae los mismos que
  "televisor". Cada resultado dice con "no menciona" qué palabras no están en
  su nombre, marca o categoría (los números, solo en el nombre), y arriba
  figuran las que no están en ninguno.
  Puede ser un sinónimo (las teles figuran como "smart tv") o una palabra
  ignorada: no afirmes que cumple sin confirmarlo en `detalle`
- **Fichas**: a veces tienen errores o se contradicen con la descripción.
  Señalalo y no completes los datos que faltan. Para una compra grande,
  confirmá con la ficha del fabricante

## Límites

No informa formas de entrega ni planes por tarjeta (piden login), y no hay
stock por sucursal, opiniones ni historial de precios.

Solo consulta. No inicies sesión, no toques el carrito y no compres.

Consultá lo necesario para responder. No copies el catálogo entero ni publiques
sus datos o fotos: los términos de la tienda prohíben reproducir su contenido
sin autorización.

## Si algo falla

Corré `verificar`: indica qué parte dejó de funcionar. Si es un problema de
conexión, probá más tarde.

Si la API cambió, arreglá el script así:

1. Bajá el HTML de `https://www.coopehogar.coop/` y buscá los archivos
   `main.*.js` y `runtime.*.js`. El segundo tiene los nombres de los demás.
2. En `main.*.js`, `back_url_v2` es la dirección de la API y
   `articulos_pagina`, `articulos_filtrado_busqueda`, `articulo_detalle`,
   `articulo_atributos`, `categorias_plano`, `articulos_relacionados`,
   `articulos_up_cross_selling` y `promociones_bancarias` son las rutas. La
   última usa `back_url_v1`.
3. En los demás archivos, `getArticulosSeleccion` y
   `getArticulosSeleccionBusqueda` muestran qué se envía en cada consulta.
4. Corregí el script y volvé a correr `verificar`.

Mientras tanto, las páginas `https://www.coopehogar.coop/producto/cod/CODIGO`
traen nombre, precio y disponibilidad en el HTML, en un bloque
`application/ld+json`.
