# Método VDO con Dropkiller — skill para Claude

Skill de Claude que encuentra y valida **productos ganadores de dropshipping** con el método VDO de Juan Vargas (creador de [Dropkiller](https://app.dropkiller.com)), usando el MCP de Dropkiller y la Biblioteca de anuncios de Meta.

Le dices a Claude, por ejemplo, *"Vendo en Colombia con Dropi, búscame 2 productos ganadores para testear esta semana"*, y la skill hace lo que harías a mano en Dropkiller:

| | Qué mide | Regla (Colombia) |
|---|---|---|
| **V** · Validación | Ventas totales, sumando **todos** los proveedores del mismo producto | 100 a 2.000 |
| **D** · Demanda | Cuántos proveedores lo tienen | Ideal 1, máximo ~6 |
| **O** · Oferta | Cuántos anunciantes lo pautan, separados por embudo (tienda / WhatsApp), contados en la Ad Library de Meta del país | Más de 8 en un embudo = demasiada competencia |

Cada producto sale con un veredicto: **DESPEJADO** (vía libre para testear en Meta), **CON RESERVA** o **DESCARTADO**, con el motivo y el número. Además de contar anunciantes, mide el **enjambre**: cuántos competidores entraron en los últimos 7 días, para descartar productos que se ven libres hoy pero se están llenando.

Entrega una lista con los productos que pasan, por dónde entrar, creativos de otros países para testear, enlaces a cada producto y los descartados con el número que los descartó. Si pides 2 y solo pasa 1, te da 1.

También cubre las otras rutas del método: Store Radar de otros países, tiendas de marca, Ads Killer, TikTok Shop, "TikTok made me buy it", arbitraje entre países, España con Dropi Pro y productos de temporada.

## Qué necesitas

**Obligatorio**

- **Plan Advance de Dropkiller.** El MCP solo funciona con ese plan.
- **El MCP de Dropkiller conectado en Claude**, como conector personalizado: `https://app.dropkiller.com/api/mcp`
- **Claude con skills y ejecución de código** (app de escritorio o Claude Code). La skill trae un script en Python que suma las ventas entre proveedores.

**Para que la O quede verificada** (si no, se entrega como "sin verificar"), una de estas dos o ambas:

- El **conector de Meta Ads** en Claude, con una cuenta publicitaria activa.
- La **extensión de Claude para Chrome**, que abre la Biblioteca de anuncios pública y cuenta anunciantes y a dónde mandan. No hace falta iniciar sesión en Facebook.

## Instalación

**En la app de Claude:** descarga `dropkiller-metodo-vdo.skill` desde [Releases](../../releases/latest), ábrelo en Claude y guárdalo (o súbelo en la sección de skills de la configuración).

**En Claude Code:**

```bash
git clone https://github.com/juanvargas27f/dropkiller-metodo-vdo.git
cp -r dropkiller-metodo-vdo/dropkiller-metodo-vdo ~/.claude/skills/
```

## Cómo usarla

Dile a Claude tu **país** y tu **plataforma**, y qué quieres:

- "Vendo en Colombia con Dropi, dame 2 productos para testear esta semana."
- "Valida este producto: [enlace de Dropkiller]."
- "Espía tiendas de Chile y México y tráeme productos para Colombia."
- "Productos para Black Friday en Ecuador."
- "Prográmame 5 productos ganadores todos los días a las 8 AM."

## Ten en cuenta

- **Tarda.** Una búsqueda de 2 productos con la O verificada toma entre 15 y 35 minutos, y consume bastante uso de Claude.
- **Es una preselección, no una garantía.** Antes de pautar: abre cada producto, confirma stock con el proveedor, costea y revisa la competencia el día en que vas a pautar.
- **Países:** tiene los rangos del método para Colombia, Ecuador, Guatemala, España, México y Perú. Para otros países usa los de Colombia y lo avisa.
- **No calcula rentabilidad.** Da las referencias del método (precio de venta ~3 veces el costo, CPA máximo 20 %, escalar por debajo del 10 %); el costeo final es tuyo.
- **Casi solo lee.** No toca tu cuenta de Facebook y no pauta. Solo si se lo pides (o en la tarea diaria) guarda en tus Guardados de Dropkiller los productos que entrega como DESPEJADOS, con una nota `VDO`, para no repetirlos al día siguiente.
- **El MCP de Dropkiller cambia seguido.** Si algo deja de funcionar, revisa si hay una versión nueva de la skill aquí.

## Contenido

```
dropkiller-metodo-vdo/
├── SKILL.md                         # Instrucciones principales (ruta de catálogo, V-D-O, formato de entrega)
├── references/
│   ├── rutas.md                     # Las demás rutas de búsqueda
│   ├── ventas-mercado.md            # Cómo sumar las ventas reales entre proveedores
│   ├── oferta-ad-library.md         # La O verificada en la Biblioteca de anuncios de Meta
│   ├── mcp-dropkiller.md            # Parámetros del MCP verificados y trampas conocidas
│   └── creativos-y-escalado.md      # Creativos, ángulos, testeo, escalado y costeo de referencia
└── scripts/
    ├── mercado.py                   # Triage, suma de mercado, oferta por embudo y veredicto DESPEJADO
    └── adlibrary_extraer.js         # Cuenta anunciantes en la Biblioteca de anuncios de Meta
```

## Uso

Puedes descargar esta skill, usarla y modificarla para tu uso personal o el de tu negocio. No está permitido venderla ni publicar versiones modificadas como propias.

Basada en los videos del canal de YouTube de Juan Vargas. Los números son los vigentes a noviembre de 2026.
