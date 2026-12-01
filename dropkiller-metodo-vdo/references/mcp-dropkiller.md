# MCP de Dropkiller: parámetros verificados y trampas

Verificado en vivo el 17 de noviembre de 2026. El MCP cambia seguido; si algo no se comporta como dice aquí, confía en lo que ves y avisa.

## La trampa principal

El servidor **ignora en silencio los parámetros que no reconoce**. Una llamada con un filtro mal escrito devuelve resultados sin ese filtro, sin error. Después de usar un filtro, confirma en las filas que se aplicó (por ejemplo, que ninguna pase de 2.000 ventas). Si un parámetro de esta lista no aparece en el esquema de la herramienta que ves, pruébalo igual y verifica: el esquema publicado ha ido por detrás del servidor.

Límite de llamadas a la vez: `search_ads` admite **máximo 2 simultáneas**; el servidor rechaza la tercera. Con las demás herramientas, máximo 3 en paralelo. Además falla a ratos con "internal error", sobre todo con muchas llamadas simultáneas (4 de 9 fallaron al lanzarlas juntas); reintenta una vez la que falle.

`maxTotalSold` **tampoco se aplico** el 1 de diciembre de 2026 (devolvio listados de 14.000 a 19.600 ventas con `maxTotalSold: 2000`). Agrega `maxSold: 2000` (ventas de 30 dias) para que la pagina traiga menos ruido y descarta tu mismo las filas con `totalSoldUnits` fuera del rango antes del triage.

`maxProviders` **no funciona** (devolvió productos con 9 y 10 proveedores). El filtro de proveedores se hace leyendo `competition.providersCount` en cada fila.

## Productos

**`search_products`** — catálogo con filtros exactos.

| Parámetro | Notas |
|---|---|
| `countryCode`, `platformType` | ISO y plataforma (DROPI, DROPLATAM, WINPY, SEVENTY_BLOCK, MASTERSHOP, ALICLICK...) |
| `minTotalSold`, `maxTotalSold` | Ventas totales del listado. |
| `maxRestocks` | Máximo de reposiciones de stock |
| `minSold`/`maxSold`, `minSold7d`/`maxSold7d` | Ventas de 30 y 7 días |
| `createdAfter`, `createdBefore` | YYYY-MM-DD |
| `minStock`, `status` | Sin `status` devuelve activos e inactivos |
| `familyIds` | Lista de familias; admite varias a la vez |
| `ids` | Lista de UUID: trae las filas completas (con `familyId`) de productos vistos en una búsqueda compacta |
| `season` | Solo filtra si la temporada está en curso o empieza en menos de 60 días |
| `q` | Frase literal que puede caer dentro de otra palabra: "falda" trae "mafalda", pero "pulmoflox" no trae "pulmofloz" y "mochila parlante" no trae "mochila con parlante bluetooth". Prueba dos o tres redacciones y descarta lo que no sea el producto. No sirve para "todos los parecidos" |
| `sort`, `order`, `limit`, `cursor` | `sort`: totalSoldUnits, soldUnitsLast7Days, soldUnitsLast30Days, createdAt, daily... |

Cada fila trae, entre otros: `totalSoldUnits`, `soldUnitsLast7Days`, `soldUnitsLast30Days`, `salesDays30d`, `restockCount`, `stock`, `salePrice` (precio del proveedor), `suggestedPrice`, `createdAt`, `providerName`, `imageUrl`, `familyId`, `physicalKey`, `suspectedSalesAdjustment`, `salesConfidence`, `competition {score, level, providersCount, activeAdsCount, ageDays, stale}`, `seasons`, `appUrl`, `externalUrl`.

Las filas pesan ~1,7 KB. Hasta unas 28 llegan en línea (y ocupan ~45 KB de contexto); por encima de eso el cliente guarda la respuesta en un archivo, que se lee con `scripts/mercado.py tabla ARCHIVO`, nunca directamente. Para explorar (paso V) pide 40, que va a archivo y se lee con `triage`; para sumar mercado pide 60 a 80. Lo que decide si va a archivo es el tamaño de la respuesta, no el `limit`: una búsqueda por imagen con `limit: 80` que encuentra 42 filas llega en línea (~45 KB).

`competition.providersCount` subestima (4 donde había 12; 6 donde había 21) y vale 3 en la mayoría de listados nuevos, como valor por defecto. `competition.activeAdsCount` solo informa cuando es alto (225, 37); bajo no significa nada (0 a 1 donde había 207 anuncios activos), aun con `stale: false`.

`createdAt` puede ser reciente en un listado recreado: un `externalId` de un rango viejo con fecha de creación nueva no es un producto nuevo.

**`semantic_search_products`** — "buscar similares" por imagen y/o texto.

- `imageUrl` debe ser una URL pública. La `imageUrl` de cualquier fila de producto sirve. Una imagen pegada en el chat no: pide el enlace.
- `mode: "compact"` quita el historial diario (sin esto cada fila trae 30 días de historia), pero tampoco trae `familyId`.
- `includeSuspected: true` incluye los listados marcados como ajuste de stock (por defecto los esconde). Para sumar mercado inclúyelos y el script los separa.
- Con `query` de texto en vez de imagen da resultados pobres: en una prueba devolvió casi solo listados de un proveedor con 50 ventas cada uno, que parecen ajustes aunque no estén marcados. Prefiere la imagen.
- Ya une espejos: `platforms` lista dónde está el mismo listado.
- Solo devuelve activos con ventas recientes. Con `status: "INACTIVE"` devuelve productos sin relación.

**`find_winning_products`** — atajo de "lo que se vende ahora" (ventana 7d, 30d o trending). Útil para la ruta de arbitraje y para ver lo más vendido de un país; **no** aplica el método VDO.

**`get_product`, `get_product_history`** — detalle e historial diario (precio, stock, unidades). Úsalo cuando `salesDays30d` es bajo para las ventas que tiene: ventas en bloques cada pocos días apuntan a uno o dos compradores por lotes, no a muchos dropshippers.

`pagination.total` viene como `-1` en las páginas pedidas con `cursor`; el total real está en la primera página.

**`list_product_filters`** — países, plataformas y categorías válidas.

## Espejos entre plataformas

El mismo listado físico aparece una vez por plataforma con la misma `physicalKey` (ej. `CO:dropi:2271433`) y el mismo `externalId`, con ventas casi iguales. No son proveedores distintos. `scripts/mercado.py` los une; si cuentas a mano, cuenta por `physicalKey` y por nombre de proveedor.

## Anuncios (Ads Killer)

La biblioteca de Dropkiller es una muestra de la de Meta, no un espejo: en las pruebas le faltaron fanpages y anuncios recientes. Sirve para descartar rápido, ver landings, días activos y creativos. El conteo que decide la O se hace en la Biblioteca de anuncios de Meta (ver oferta-ad-library.md).

**`search_ads`**

| Parámetro | Notas |
|---|---|
| `q`, `keywords` | Texto del copy o nombre del anunciante. Coincide por prefijo: "pulmoflo" trae pulmofloz y pulmoflox. Una palabra corta o común trae ruido |
| `countryCodes` | Lista ISO. Para "todos menos mi país", pasa la lista sin él. No filtra por idioma: revisa el copy |
| `status: "ACTIVE"` + `maxStaleDays` | Juntos. ACTIVE solo incluye anuncios no vistos hace semanas |
| `minActiveDays`, `maxActiveDays` | Días corriendo (el 7–50 de Juan) |
| `distinctAdvertisers: true` | Un anuncio por fanpage, pero la misma fanpage puede repetirse con `publisherId` distintos: une por `advertiserName`. Tampoco une fanpages del mismo operador: agrupa por dominio de `landingUrl`. Puede devolver muchas menos filas que el `total` de anuncios |
| `includeTotal` / `countOnly` | Total de **anuncios**, no de anunciantes |
| `minAdvertiserActiveAds` | Solo anunciantes con N anuncios activos (tiendas que venden) |
| `landingDomain` | Anuncios de una tienda concreta |
| `mediaType`, `sort` | image/video; date, duration, winner, lastSeen, duplicates |

Cada fila trae `advertiserName`, `publisherId`, `landingUrl`, `cta`, `activeDays`, `staleDays`, `winnerScore`, `collationCount` (duplicados), `countries`, `imageUrl`/`videoUrl`, `appUrl`, `externalUrl` (Ad Library).

**`semantic_search_ads`** — anuncios por imagen o descripción. Con la foto de catálogo de un producto puede devolver cero aunque haya anuncios (la foto del proveedor no se parece al creativo); usa primero el nombre con `search_ads`.

**`get_ad_transcripts`**, **`get_ad_hooks`**, **`get_ad_creatives`** — guion hablado, otros creativos con el mismo copy, y ver creativos como imagen. Para sacar ángulos.

## Tiendas (Store Radar)

**`search_stores`**

- `minActiveAds`, `maxActiveAds`, `minTotalAds`
- `minProducts`, `maxProducts`
- `countryCodes` (lista). `countryCode` es de un solo país
- `sort: "activeAds"`

Fila: `title`, `customDomain`, `countryCode`, `productCount`, `activeAdsCount`, `activeVideoAdsCount`, `activeImageAdsCount`, `totalAdsCount`, `appUrl`, `externalUrl`.

**`list_store_running_products`** — "Productos corriendo" de una tienda: por producto, `adCount`, `activeAdCount`, `share`, `phase` (testing, scaling, evergreen), `firstAdAt`, `externalUrl` (la página del producto). `trendTop` agrega tendencia, pero los valores de hace 7 y 30 días suelen venir vacíos; con `trendTop: 0` es más rápido y estable.

**`search_stores_by_image`** — tiendas con creativos visualmente parecidos a una imagen. Devuelve muchas (77 a 160 en las pruebas), sin puntaje de similitud y con coincidencias vagas; `countryCodes` filtra por país donde corrió el anuncio, no por país de la tienda. Sirve para descubrir tiendas, no para contarlas.

**`list_store_products`**, **`get_store`**, **`brief_store`**, **`list_store_ads`** — catálogo, detalle y anuncios de una tienda.

## TikTok Shop

- **`search_tiktok_products`**: `categoryId`, `q`, `minSold`/`maxSold`, `sort`. Pide `limit` bajo (cada fila trae varias URLs de imagen).
- **`find_tiktok_product_in_catalog`**: "similares en LatAm" de un producto de TikTok Shop, por país. Devuelve filas compactas del catálogo.
- **`list_tiktok_categories`**: categorías.

## Temporadas

**`list_season_families`**: familias que subieron en una temporada el año pasado, con `lastYearMultiplier` (el "3,3x") y `peakMultiplier`. Pasa el `familyId` a `search_products.familyIds` para ver sus productos.

## Guardados

`save_item`, `list_saved_items`, `track_advertiser`, `daily_radar`: guardar productos o tiendas y ver novedades. Guardar es una acción en la cuenta del usuario: hazlo solo si lo pide.
