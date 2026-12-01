---
name: dropkiller-metodo-vdo
description: Encuentra y valida productos ganadores de dropshipping con el método VDO de Juan Vargas (Validación, Demanda, Oferta) usando el MCP de Dropkiller. Busca candidatos con sus filtros exactos, suma las ventas reales del mercado entre todos los proveedores, cuenta anunciantes por embudo, mide si la competencia está entrando en enjambre y entrega un veredicto DESPEJADO, CON RESERVA o DESCARTADO con la etapa del producto (validación, escalado, saturado, quemado). Úsala siempre que pidan productos ganadores, "qué vendo", "busca en Dropkiller", validar un producto, saber si está saturado o quemado, cuántos proveedores o cuántas ventas totales tiene, espiar tiendas con el Store Radar, traer productos de otro país, productos de TikTok Shop, productos de temporada (Black Friday, Navidad, Halloween), productos para España con Dropi Pro, o creativos para testear o escalar un producto, aunque no nombren el método.
---

# Método VDO con Dropkiller

Esta skill aplica la forma en que Juan Vargas (creador de Dropkiller) selecciona productos. La idea central: **un producto ganador es un producto que se vende y deja plata**. No se evalúa por "efecto wow" ni por listas de características, sino por tres datos que se miran en orden y descartan al primer fallo:

| | Qué mide | Regla |
|---|---|---|
| **V** Validación | Ventas totales del producto, sumando todos los proveedores | Entre 100 y 2.000 en Colombia (Ecuador 90–2.000, Guatemala 80–1.000, España ~100–1.000) |
| **D** Demanda | Proveedores que lo tienen | Ideal 1; máximo ~6 en Colombia, 3–4 en México, 1–2 en Guatemala y Perú |
| **O** Oferta | Anunciantes que lo pautan | Más de 8 en un mismo embudo es demasiada competencia |

Por qué funciona: un producto con 100 ventas ya convenció a 100 personas, así que puede convencer a miles. El techo de 2.000 sale de cómo trabaja el proveedor: un primer contenedor trae 100 a 2.000 unidades, así que pasar de ahí significa que ya se repuso porque varios lo venden. Con pocos proveedores casi nadie lo ve, porque Dropi muestra su catálogo al azar y un producto repetido en 100 proveedores aparece 100 veces más. Con pocos anunciantes todavía hay espacio para entrar. Juan dice que con V y D ya hay ~70 % de probabilidad de ganador, y que el método le subió la tasa de acierto de 30 % a 70 %. La velocidad importa más que el análisis perfecto: "al dropshipping le encanta la velocidad".

## Antes de empezar

Necesitas dos datos. Si faltan y no se deducen de la conversación, pregúntalos en un solo mensaje:

- **País donde vende** (código ISO: CO, MX, EC, PE, CL, GT, ES...).
- **Plataforma con la que vende** (DROPI por defecto; `list_product_filters` da las válidas por país).

Los números de esta skill son los vigentes al 17-11-2026. Juan los fue cambiando entre videos (el techo de ventas pasó de 3.000 a 2.000; el máximo de anunciantes, de 7 a 8 por embudo): cuando dos videos se contradicen, vale el más reciente.

Si la persona no dice qué ruta quiere, usa la **ruta principal** (catálogo). Las demás rutas están en [references/rutas.md](references/rutas.md): Store Radar de otros países, tiendas de marca, Ads Killer, TikTok Shop, arbitraje entre países, España con Dropi Pro y temporadas. Léelo cuando pidan "espiar tiendas", "otro país", "marcas", "TikTok Shop", "España" o una temporada.

Las herramientas del MCP se llaman `search_products`, `semantic_search_products`, `search_ads`, etc., con un prefijo que cambia por instalación. Los parámetros verificados y las trampas conocidas están en [references/mcp-dropkiller.md](references/mcp-dropkiller.md); léelo antes de la primera llamada de la sesión, porque el servidor **ignora en silencio** los parámetros que no reconoce y una búsqueda mal armada devuelve resultados que parecen válidos.

El MCP limita las llamadas a la vez: `search_ads` admite **máximo 2 simultáneas** (rechaza la tercera), y con las demás herramientas lanza como máximo 3 en paralelo. También falla a ratos con "internal error": reintenta una vez la que falle.

Si las herramientas de Dropkiller no están disponibles, dilo: el MCP exige el plan Advance y se conecta en `https://app.dropkiller.com/api/mcp`.

### Memoria entre corridas

Antes de buscar, llama `list_saved_items` con `type: "PRODUCT"` (no gasta cupo). Los productos guardados con una nota que empieza por `VDO` ya se entregaron en una corrida anterior: no los presentes como nuevos; si vuelven a salir y siguen pasando, menciónalos en una línea como "siguen vigentes" con sus ventas de hoy.

Al terminar, **solo si la persona lo pidió** (o la tarea programada lo dice), guarda cada producto entregado como DESPEJADO con `save_item` (`itemType: "PRODUCT"`, `itemId` = su UUID, `title` = nombre, `note` = `VDO DESPEJADO AAAA-MM-DD · V [ventas] · D [proveedores] · O [tienda]/[WhatsApp]`). Así la persona los encuentra en sus Guardados de Dropkiller y la próxima corrida no los repite. No guardes descartados: llenarían sus Guardados.

## Ruta principal: catálogo → V → D → O

### 1. V — Traer candidatos en validación

`search_products` con los filtros de Juan:

- `countryCode`, `platformType`
- `minTotalSold: 100`, `maxTotalSold: 2000`, y además `maxSold: 2000`: el servidor ha ignorado `maxTotalSold` (el 1-12-2026 devolvió listados de 19.600 ventas); `maxSold` reduce el ruido y `triage` quita solo los que quedan fuera del rango del país
- `maxRestocks: 5` (su curso más reciente; en el video del método usó 3, que es más estricto)
- `createdAfter`: hoy menos 3 meses
- `minStock: 100` (80 en versiones anteriores): que se pueda pautar mañana mismo, porque "en este modelo gana la rapidez"
- `status: "ACTIVE"`

Las ventas de 7 y 30 días se dejan libres, como hace él. Para leerlas: ventas diarias = ventas de 7 días ÷ 7. Con menos de ~10 a 15 diarias el producto todavía no está escalado. Ordena por `soldUnitsLast7Days` descendente y pide `limit: 80`: con ese tamaño la respuesta se guarda en un archivo en vez de llenar el contexto. Léela con:

```bash
python3 scripts/mercado.py triage --pais CO ARCHIVO
```

Muestra cada candidato con ventas, días con venta, restocks, precio, stock, fecha y banderas de descarte, y quita los listados con ventas totales fuera del rango de validación del país (dice cuántos quitó; `--todo` los muestra). Si una respuesta llega en línea (pasa cuando trae pocas filas), léela directamente.

Descarta de entrada, sin gastar más llamadas:

- `AJUSTE` (`suspectedSalesAdjustment`), o exactamente 100 ventas totales con 0 en 30 días: suelen ser ajustes de inventario, no ventas.
- `NO-PRODUCTO?`: nombres con "priv.", "obsequio", bolsas o empaques.
- `LOTES`: Juan descarta las ventas concentradas ("22 ventas, todas en un solo día") y prefiere las repartidas en muchos días. La bandera marca muchas ventas en 5 días o menos de los últimos 30, en un listado que no es nuevo. (`RECIEN` es lo mismo en un listado de menos de 10 días: ahí es normal.) Suele ser un comprador por lotes, no demanda de dropshippers. Si el producto interesa igual, mira su historial diario con `get_product` antes de seguir.
- `competition.providersCount` por encima del máximo del país con `competition.stale` en false. Ese número **subestima** (marcó 4 donde había 12), así que sirve para descartar cuando es alto, nunca para aprobar. `competition.activeAdsCount` no es confiable en ningún sentido: ignóralo.
- Productos de temporada (`TEMP`): los **nuevos** (creados hace semanas) siguen por VDO como cualquier otro y se entregan etiquetados como de temporada; los viejos y saturados que reviven cada año van por la ruta de temporadas, no por aquí.

`FOTO-GENERICA?`, `PRECIO$1` y `SUGERIDO$1` no descartan, pero cambian cómo se evalúa: algunos proveedores usan una misma imagen para todos sus listados. Con esa foto la búsqueda por imagen devuelve productos sin relación. En el paso D, busca primero por nombre y usa la foto real de otro proveedor. Muchas veces son además listados **privatizados** (la foto dice "producto privatizado"): sus ventas valen como señal de mercado, pero ese listado no se puede vender, y hay que encontrar proveedores abiertos con stock.

`competition.providersCount` vale 3 en casi todos los listados nuevos, como valor por defecto: un 3 no dice nada. Y un producto obviamente navideño puede venir sin bandera `TEMP`; trátalo como de temporada igual.

Si todos los candidatos de la página mueren en D, pide la página siguiente con el `cursor` (los de más abajo tienen menos ventas recientes pero también menos competencia).

No te enamores de un candidato: si está saturado, al siguiente. Vas a descartar muchísimos, y está bien.

Elige **5 o 6 candidatos** para llevar hasta el final. La mayoría muere en la primera llamada de D (una búsqueda por imagen que ya muestra saturación), así que la primera búsqueda se le puede hacer a 10 o 12; el límite de 5 o 6 es para los que reciben D y O completos, que cuestan 3 a 5 llamadas cada uno. Una corrida completa para 2 productos con O verificada en Ad Library tarda 15 a 35 minutos. Prefiere los que "nunca has visto": creados hace poco, con ventas en muchos días distintos y pocos proveedores. No elijas solo por tener nombre de marca: son más fáciles de medir, pero en salud y belleza suelen ser los más saturados; mezcla categorías.

Marca aparte, sin descartarlos por tu cuenta, los que traen un riesgo que el método no cubre: marcas registradas a precio de réplica (confirmar originalidad con el proveedor) y productos de salud con promesas médicas (registro sanitario y políticas de anuncios). Se entregan con la advertencia.

### 2. D — Sumar el mercado real

Las ventas del listado engañan. Un producto con 1.832 ventas puede llevar 81.000 entre todos sus proveedores; uno con 154 puede llevar 5.000. La búsqueda por imagen sola no alcanza, porque no ve los listados sin ventas en los últimos 30 días ni los inactivos, y ahí suele estar la mitad de la historia.

Sigue el procedimiento de [references/ventas-mercado.md](references/ventas-mercado.md). En resumen, por cada candidato:

1. **Búsqueda por imagen** (`semantic_search_products` con su `imageUrl`, modo compacto): encuentra los listados vivos. **Si esta sola búsqueda ya suma saturación o más proveedores de los permitidos, descarta y no sigas.**
2. **Listados dormidos**, solo para los que siguen vivos: por marca o palabra distintiva con `q` si el producto la tiene; por `familyIds` si el nombre es genérico (la familia del candidato viene en su fila de `search_products`; el mismo producto suele estar repartido en 2 a 4, y la referencia explica cómo sacar las demás).
3. Corre `scripts/mercado.py suma --pais XX` con un patrón de nombre que describa el producto. `--pais` ajusta los rangos de etapa y el máximo de proveedores (hay números de Juan para CO, EC, GT, ES, MX y PE; para otros países usa los de Colombia y lo avisa).
4. **Lee la lista de "coinciden" completa** y la de "no coinciden": el patrón decide todo. `medicube|pdrn` sumó 33.485 (toda la línea de la marca) donde el producto real llevaba 2.068.

El script devuelve las ventas del mismo producto, los proveedores únicos y la **etapa** (rangos de Colombia; los de otros países están en el script):

| Ventas sumadas | Etapa | Qué hacer |
|---|---|---|
| 0–99 | Nuevo | Sin validar; solo si hay señal fuerte en otro país |
| 100–2.000 | Validación | El objetivo |
| 2.001–5.999 | Escalado | No entrar, salvo que puedas importarlo más barato que el proveedor y competir por precio |
| 6.000–14.999 | Saturación | Descartar |
| 15.000 o más | Quemado | Descartar (salvo temporada, ver rutas) |

Juan da los rangos como aproximados ("2.000 a 5.000", "6.000 a 13.000", "15.000 en adelante"); la tabla cierra los huecos. Descarta si la etapa pasa de validación o si hay más proveedores de los permitidos, con una excepción de Juan: **muchos proveedores con pocas ventas** no es saturación sino un producto que nadie supo vender (el script lo marca como `muchos_proveedores_pocas_ventas`). Entrégalo aparte, explicado, para que la persona decida. Hay flexibilidad con el que se pasa "un poquito" (el script lo marca hasta 2.500) si tiene pocos proveedores y pocos anunciantes.

**Mira las fotos de los finalistas.** Antes de dar por buena la D, descarga la imagen de cada listado que entra en la suma y de los dudosos (`curl` a su `imageUrl`, y ábrela con la herramienta de lectura de imágenes). Es lo que más corrige el resultado: confirma que varios listados son el mismo modelo físico, destapa los que son otro modelo con nombre parecido, y revela listados privatizados. "Mismo producto" es el mismo modelo físico; otros modelos de la misma categoría (otra lámpara-ventilador, otra cámara) no se suman, pero si la categoría entera está saturada, dilo. Una versión nueva de un producto quemado (otro estampado, una edición de temporada, otra presentación) se suma aparte y se puede evaluar, pero la entrega dice cuánto vende la base: Juan vio oportunidad en una presentación nueva de una marca quemada, pero la competencia de la base puede saltar a la versión nueva en días.

**¿A quién se le puede comprar?** Lista los proveedores abiertos con su precio y stock. Si el listado que pasó V es privado o tiene stock bajo, el precio y la disponibilidad reales son los de los otros proveedores: sin al menos uno abierto con stock para pautar (unas 80 a 100 unidades), el producto no es testeable esta semana aunque pase VDO.

Si el script avisa que faltan páginas, la suma es un piso y el aviso dice cuánto puede faltar como máximo. Si piso y techo caen en la misma etapa, no traigas más páginas.

### 3. O — Contar anunciantes en la Ad Library real

Solo para los que pasaron V y D. Lo que cuenta son **anunciantes** (fanpages), no anuncios: 50 anuncios pueden ser 2 personas.

Este paso no se salta ni se resuelve solo con Dropkiller. Su biblioteca de anuncios es una muestra y se queda corta: marcó 3 anunciantes donde la Biblioteca de anuncios de Meta mostraba 5, y le faltaba una fanpage con 16 anuncios lanzados el día anterior. La O se confirma en la biblioteca de Meta, en el país del usuario. El procedimiento completo está en [references/oferta-ad-library.md](references/oferta-ad-library.md); léelo antes del primer conteo.

**3a. Colador con Dropkiller (barato).** `search_ads` con `q` = nombre distintivo, `countryCodes: [país]`, `status: "ACTIVE"`, `maxStaleDays: 7`, `distinctAdvertisers: true`, `includeTotal: true`, `limit: 30`. Si aquí ya hay más de 8 operadores en un embudo, descarta sin ir más lejos: la realidad solo puede ser igual o peor. Guarda las `landingUrl`: sirven para saber el embudo de cada fanpage. `countryCodes` no filtra por idioma; ignora filas con copy en otro idioma.

**3b. Verificación en la Ad Library de Meta (obligatoria para los finalistas).** Busca 3 a 5 términos por producto (marca, nombre genérico, variantes, nombres vistos en anuncios) en el país del usuario, solo anuncios activos, con una de estas vías:

- **Conector de Meta Ads** (`ads_library_search`), si está en la sesión: total exacto y fanpages, 50 anuncios por consulta, sin destino del anuncio.
- **Navegador** sobre la biblioteca pública más `scripts/adlibrary_extraer.js`: total, fanpages y a dónde manda cada una (dominio o WhatsApp).

Lo ideal es la primera para contar rápido y la segunda para separar embudos. Si no hay ninguna de las dos, la O queda **"sin verificar"**: entrega los enlaces de búsqueda armados y presenta el producto como candidato, no como listo para testear.

**3c. Contar con el script.** Pide cada término con `mode: "full"` y `limit: 100` para que la respuesta se guarde en un archivo, y pasa todos los archivos juntos:

```bash
python3 scripts/mercado.py oferta --patron 'REGEX DEL PRODUCTO' [--excluir REGEX] ADS1 ADS2 ...
```

El script aplica las reglas de abajo: une los términos sin repetir anuncios, agrupa fanpages del mismo dominio (o del mismo teléfono de WhatsApp) en un operador, separa tienda / WhatsApp / otros, separa a los anunciantes en inglés, marca confirmados (7 días o más) y probando, y cuenta cuántos operadores **entraron en los últimos 7 días**. El `--patron` se aplica al texto del anuncio: escríbelo como en `suma`, a partir de cómo nombran el producto los anuncios. **Lee la lista de "Ruido"**: los anuncios que no nombran el producto quedan ahí aunque sean competencia real (en una prueba, 2 vendedores del perfume en barra no lo nombraban); si uno es el producto, amplía el patrón. Si usas la Ad Library de Meta (3b), suma a mano los operadores que el script no vio.

Las reglas que aplica (y que aplicas tú si cuentas a mano):

1. Une los términos; el mismo anuncio cuenta una vez.
2. Agrupa por **operador**: fanpages distintas que mandan al mismo dominio son una sola competencia.
3. Separa por embudo: tienda/landing, WhatsApp (incluye "enviar mensaje"), otros.
4. Pesa a cada operador por la antigüedad de sus anuncios: con anuncios de más de 7 días es competencia confirmada (Juan: nadie deja gastando un anuncio que no vende); con todos de menos de 7 días está probando. Si solo sumando a los que prueban se pasa de 8, entrégalo "con reserva" (cautela de esta skill, no regla de Juan). Mide también a cada operador por su dominio: la búsqueda por palabra no ve los anuncios que no nombran el producto.
5. Los anunciantes internacionales que pautan en el país en otro idioma o con otra moneda se cuentan aparte. Repórtalos; si con ellos un embudo pasa de 8, dilo y deja la decisión a la persona.
6. Descarta el ruido leyendo el texto de cada anuncio: un término genérico ("mochila parlante") trae parlantes y radios que no son el producto. En una prueba, 6 fanpages se redujeron a 1 operador real.
7. Fíjate si el proveedor mismo pauta el producto: compite con mejor margen que tú.

Regla: más de 8 operadores distintos en un embudo es demasiada competencia en ese embudo. Si todos pautan a WhatsApp, la oportunidad es landing, y al revés.

Cero anunciantes en la biblioteca con ventas reales no es "vía libre" automática: puede venderse por un canal que la biblioteca no ve (orgánico, un comprador por lotes) o pautarse con un nombre que no buscaste. Prueba más términos y cruza con los días con venta antes de concluir.

**Enjambre.** Lo que más quema un producto no es cuántos anunciantes tiene hoy sino cuántos están entrando. Con 6 o más operadores nuevos en 7 días el producto se está llenando (con reserva); con 12 o más se está quemando en tiempo real (descartado aunque hoy tenga menos de 8 por embudo). Es una cautela de esta skill, no una regla de Juan: el perfume en barra Sweet Spot tenía 1.967 ventas y 3 proveedores (pasaba V y D) pero 16 operadores nuevos en una semana.

`search_stores_by_image` no sirve para contar: devuelve decenas de tiendas con parecido visual vago, sin puntaje y sin limitar por país de la tienda. Úsala solo para descubrir cómo se llama el producto en las tiendas y sacar más términos de búsqueda.

### 4. Veredicto: DESPEJADO, CON RESERVA o DESCARTADO

Ningún producto se entrega como "para testear" sin pasar por aquí. Guarda la salida de `suma --json` y de `oferta --json` en archivos y corre:

```bash
python3 scripts/mercado.py veredicto --suma SUMA.json --oferta-json OFERTA.json --pais CO \
  [--stock N] [--costo PRECIO_PROVEEDOR] [--precio PRECIO_DE_VENTA] [--o-verificada]
```

(o pasa los archivos de `search_ads` con `--patron` en vez de `--oferta-json`). Reglas:

| Veredicto | Cuándo |
|---|---|
| **DESCARTADO** | Mercado en saturación o quemado; escalado que no es "apenas pasado"; más proveedores que el máximo del país (salvo muchos proveedores con pocas ventas); más de 8 operadores confirmados **en los dos** embudos; enjambre fuerte (12+ operadores nuevos en 7 días) |
| **CON RESERVA** | Apenas pasado del techo; muchos proveedores con pocas ventas; el embudo menos lleno pasa de 8 contando a los que prueban; enjambre (6+ nuevos en 7 días); sale de validación en menos de 7 días al ritmo actual; el mejor proveedor abierto tiene menos de 80 unidades; cero anunciantes con ventas reales; todavía no validado |
| **DESPEJADO** | Nada de lo anterior. Dice por qué embudo entrar (el menos lleno) |

`--o-verificada` solo si contaste en la Ad Library de Meta; sin él, el veredicto dice "O sin verificar" y así se entrega. `--costo` y `--precio` agregan el chequeo de ~3x y el CPA máximo. Si pasan menos de los pedidos, entrega los CON RESERVA aparte con el motivo; nunca los subas a DESPEJADO.

### 5. Creativos y señal de afuera

Para cada producto que pasó las tres letras, busca material para testear **fuera del país del usuario**: `search_ads` con el nombre, `countryCodes` = lista hispana sin el país propio (AR, BO, CL, CO, CR, DO, EC, SV, GT, MX, PA, PY, PE, ES, UY, VE; agrega US y BR si sirve contenido en otro idioma), `minActiveDays: 7`, `maxStaleDays: 7`, ordenado por `duration` o `winner`. Prueba sinónimos regionales: el mismo producto es "parlante" en Colombia, "bocina" en México y "altavoz" en España. Si el producto es una marca local que no existe afuera, busca por el problema que resuelve ("jarabe flemas", "caída del cabello") y trae anuncios de productos relacionados. Un anuncio que lleva más de 7 días gastando sin apagarse está validado. Reglas completas de creativos, ángulos, CPA y escalado en [references/creativos-y-escalado.md](references/creativos-y-escalado.md).

Si hay una tienda de otro país con muchos anuncios de ese producto, es la mejor señal posible: dilo y enlázala.

## Formato de entrega

Entrega una tabla con los productos que pasaron y, debajo, los descartados con su motivo en una línea (sirve para que la persona aprenda el criterio y no los vuelva a mirar).

```
## Productos para testear — [país], [plataforma], [fecha]

| Producto | Veredicto | Ventas listado | Ventas mercado | Proveedores | Operadores (tienda / WhatsApp) · nuevos 7d | Etapa | Precio y stock del proveedor abierto |
|---|---|---|---|---|---|---|---|

### [Producto]
- V: ...   D: ...
- O (Ad Library de Meta, [país], [fecha], vía [conector/navegador]): términos buscados y anuncios activos de cada uno; operadores con su embudo y desde cuándo pautan; si el conteo es completo o un mínimo
- Enlaces de búsqueda en la Ad Library para comprobarlo
- Veredicto: [DESPEJADO / CON RESERVA] y sus motivos; ventana (días hasta salir de validación al ritmo actual)
- Por dónde entrar: [embudo libre] con ángulo [ángulo que no se usa en el país]
- Creativos de referencia: [enlaces appUrl de Dropkiller y de Ad Library]
- Enlaces: [producto en Dropkiller] · [producto en la plataforma]
- Ojo: [stock bajo, ventas sospechosas, conteo aproximado, etc.]

### Descartados
- [Producto]: [motivo con el número]
```

Muestra siempre los enlaces `appUrl` y `externalUrl` que devuelve el MCP: la persona va a abrirlos.

## Honestidad con los datos

- Las ventas de Dropkiller salen de cambios de stock. Reporta aparte lo marcado como ajuste sospechoso; no lo escondas ni lo sumes sin avisar.
- Distingue lo que mediste de lo que estimaste. Si no trajiste todas las páginas de una familia o el patrón de nombre es dudoso, la suma es un piso, no un total.
- "No comer entero": esto es una preselección. Recomienda abrir cada producto, confirmar con el proveedor que hay stock y hacer el costeo antes de pautar. Los videos de Juan no dan una fórmula de costeo; no inventes márgenes. Sí dan referencias: precio de venta de ~3 veces el costo, CPA máximo 20% del precio de venta y escalar solo por debajo del 10% (detalle en creativos-y-escalado.md). Señala cuando el precio del país no llega a ~3 veces el costo.
- Di siempre de dónde sale la O. "Verificada en Ad Library" y "según Dropkiller, sin verificar" no son lo mismo y no se presentan igual.
- La competencia cambia en días. Un producto visto hoy puede tener 40 anunciantes la próxima semana; pon la fecha en la entrega.
- Si pasan menos de los que pidieron, no rellenes: entrega los que pasan y, aparte, los que más se acercaron "con reserva", diciendo qué letra no cumplen. Colombia es el mercado más competido; es normal revisar 25 para que quede 1.

## Tarea diaria

Si piden "productos todos los días", la corrida es la ruta principal completa con 5 productos finales (Juan también la usa con 10 productos, 10 creativos y 10 tiendas), más un mini estudio por producto de dónde se vende mucho afuera y poco en el país. Entrega solo DESPEJADOS como productos del día y usa la memoria entre corridas para no repetir. Propón programarla con la herramienta de tareas programadas que tenga el cliente.
