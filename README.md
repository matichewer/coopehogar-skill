# coopehogar-skill

Skill para que una IA busque y compare productos de
[CoopeHogar](https://www.coopehogar.coop), la tienda de hogar y tecnología de la
Cooperativa Obrera, con precios y stock del momento.

Usa el formato abierto [Agent Skills](https://agentskills.io). Solo necesita
Python 3 e internet.

> Proyecto personal, sin relación con la Cooperativa Obrera. Usa la API interna
> de la web, que no está documentada y puede cambiar sin aviso. Antes de comprar,
> confirmá precio y stock en la tienda.

## Qué le podés pedir

- "Buscame una heladera no frost inverter de hasta $1.200.000 y 60 cm de ancho"
- "Smart TV de 55 pulgadas, Samsung o LG, la más barata"
- "¿Qué microondas están en oferta?"
- "¿En cuántas cuotas puedo pagar con Coopeplus?"

Solo consulta: no inicia sesión, no toca el carrito y no compra.

## Uso responsable

Este repo no incluye el catálogo. Los datos y las fotos son de la Cooperativa
Obrera, y sus [términos](https://www.coopehogar.coop/informacion/terminos-y-condiciones)
prohíben reproducirlos sin autorización. Usalo para tus propias consultas, no
para copiar o republicar el catálogo.

## Uso sin IA

```bash
python3 scripts/coopehogar.py categorias heladera
python3 scripts/coopehogar.py listar 1730 --marca samsung --max 2000000 --orden precio
python3 scripts/coopehogar.py detalle 608015
python3 scripts/coopehogar.py --help
```

Todos los comandos están en [SKILL.md](SKILL.md).

## Si deja de andar

```bash
python3 scripts/coopehogar.py verificar
```

Prueba la API real e indica qué parte cambió. `SKILL.md` explica cómo encontrar
las rutas nuevas.

## Licencia

El código es [GPL-3.0](LICENSE). No cubre los datos, las fotos ni las marcas de
la tienda.
