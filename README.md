# Destino3

CLI que busca hoteles en lenguaje natural, los puntúa con IA y devuelve los mejores candidatos.

```bash
python -m src.main
```

## Qué hace

1. **Interpreta la frase con Gemini**: extrae ciudad, país, fechas, ocupación, presupuesto (monto, moneda y si es por noche o total), preferencias, distancia máxima y, si se pide, un punto de referencia específico (ej. "cerca del metro", "cerca del aeropuerto", "cerca de la playa El Rodadero").
2. **Consulta Google Hotels vía SerpAPI**: usa las fechas, la ocupación y la moneda de la búsqueda (COP por defecto, configurable) y responde en español.
3. **Persiste en PostgreSQL**: crea o reutiliza el destino y hace upsert de los hoteles por `google_place_id`, incluidas sus coordenadas GPS y el grupo de precio (noche, total, impuestos y fecha de consulta).
4. **Calcula distancias verificables**: geocodifica el punto de referencia pedido (o el centro de la ciudad si no se especifica) con Nominatim (OSM), calcula la distancia en línea recta (haversine) y estima tiempos en auto, transporte público y a pie. Si la frase pide un radio ("a menos de 1 km"), descarta los hoteles fuera de él.
5. **Aplica filtros duros y preselecciona**: corta por presupuesto y distancia, separa los hoteles sin tarifa y deja hasta 10 candidatos para la IA.
6. **Analiza y puntúa con Gemini**:
   - análisis intrínseco del hotel, persistido en `analisis_ia` y reutilizado;
   - doble score por búsqueda: calidad y cumplimiento de lo pedido;
   - la distancia y los tiempos ya calculados se pasan como datos objetivos, indicando desde qué punto se midieron.
7. **Rankea y muestra**: cumplimiento primero, calidad después y, como desempate, el precio total más bajo; top 3 con distancia, tiempos, punto de referencia usado, requisitos cumplidos/faltantes y URL de reserva. Los hoteles con tarifa verificable se muestran con el total de la estancia, el precio por noche y si los impuestos están incluidos; los que no tienen tarifa se listan aparte.

Si la IA falla, la búsqueda continúa sin análisis o sin puntaje. Si fallan SerpAPI, PostgreSQL o la configuración, el CLI muestra el error y sale con código distinto de 0.

## Requisitos

- Python 3.13
- PostgreSQL 15 o superior
- Cuenta y API key de [SerpAPI](https://serpapi.com/)
- API key de Gemini

## Instalación

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
```

Completa en `.env` las credenciales de SerpAPI, Gemini y las tres bases.

## Base de datos

El proyecto usa tres entornos seleccionados con `ENVIRONMENT`: `testing`, `demo` y `production`.

Para crear roles, bases y esquema:

```bash
set -a
source .env
set +a
psql -h "$DB_HOST" -p "$DB_PORT" -d postgres -f sql/crear_bases.sql
```

Ese script aplica `sql/schema.sql` en cada base.

### Actualizar una base existente

Aplica las migraciones en orden. Cada una es idempotente en lo posible, pero
está pensada para ejecutarse una sola vez:

```bash
set -a
source .env
set +a
for migracion in sql/migraciones/*.sql; do
  psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_TEST_USER" -d "$DB_TEST_NAME" \
    -f "$migracion"
done
```

Repite el comando para la base de demo o producción cambiando las variables.
Las migraciones actuales:

- `001_direccion_text.sql`: permite descripciones de más de 200 caracteres.
- `002_descripcion.sql`: separa `descripcion` de `direccion` y mueve los
  datos antiguos.
- `003_analisis_version.sql`: versiona el análisis y registra su última
  actualización.
- `004_coordenadas_hospedajes.sql`: añade `latitud`/`longitud` a los hoteles.
- `005_coordenadas_destinos.sql`: añade `latitud`/`longitud` a los destinos.
- `006_punto_referencia_destino.sql`: guarda el punto de referencia geocodificado.
- `007_precio_moneda.sql`: añade precio total, moneda, metadatos de impuestos y
  fecha de consulta; amplía `precio_noche` para COP.
- `008_destino_pais_opcional.sql`: permite guardar destinos sin país.

## Uso

Ejecuta el programa sin argumentos y escribe la frase cuando la pida:

```bash
python -m src.main
```

```text
¿Qué hoteles buscas? Cuéntamelo como quieras (por ejemplo, "hoteles en Medellin hasta 100 USD cerca del metro"): hoteles en Cartagena del 12 al 15 de diciembre para 2 adultos
```

El programa extrae de la frase el destino, las fechas, la ocupación y el presupuesto
(monto, moneda y base). La IA resuelve el lenguaje natural, incluidas las fechas
relativas ("este finde", "en dos semanas", "del 12 al 15"). Si falta un dato, lo
pregunta y re-interpreta la respuesta; al final siempre muestra un resumen para
confirmar:

```text
¿En qué moneda está ese presupuesto? Dímelo como quieras (USD, euros, pesos...): en dólares

Destino: Cartagena, Colombia
Fechas: vie 12/12 → lun 15/12 (3 noches)
Ocupación: 2 adultos, 0 niños, sin mascotas
Presupuesto: hasta US$100,00 por noche
¿Busco así? Dime qué quieres cambiar o escribe 'cancela' para salir.
> dale
```

No hay respuestas cerradas: puedes contestar con tus palabras ("dale", "claro",
"perfecto", "mejor en Cartagena", "sin límite", "quita las mascotas", "cancela").
La IA interpreta la intención y el código solo valida las invariantes.

- Si no se indican fechas, se propone el próximo fin de semana; si no se indica
  ocupación, se asumen 2 adultos, 0 niños y sin mascotas.
- Si hay presupuesto pero la moneda no es explícita, se pregunta en qué moneda está.
- Si el presupuesto es vago ("barato", "económico"), la IA propone un máximo por
  noche y se pregunta, en una sola frase, si sirve, si prefieres otro monto o si
  buscas sin límite.
- Si el resumen no es correcto, escribe el cambio en lenguaje natural
  ("mejor del 10 al 12", "en Cartagena") y la IA vuelve a interpretarlo.
- Un "no" aislado no cancela: el asistente pide una respuesta más explícita. Solo
  "cancela", "olvídalo" o "déjalo" terminan la búsqueda. Tras
  `MAX_INTENTOS_ACLARACION` respuestas seguidas sin progreso (3 por defecto), la
  búsqueda se cancela para no quedar en un bucle.
- Se rechazan fechas pasadas, salidas anteriores a la entrada, estancias de más de
  30 noches, entradas a más de un año y más de 20 adultos o niños.
- Si la frase pide una distancia máxima ("a menos de 1 km del centro"), se aplica
  como filtro duro y se muestra en el resumen.
- El destino es obligatorio, pero el país es opcional.
- La conversación vive en `src/aplicacion/servicios/conversacion.py` y
  `src/aplicacion/servicios/aplicar_respuesta.py`; no usa `input()` ni `print()`.
  La CLI (`src/cli/`) es solo un adaptador de entrada/salida, así que una web
  puede reutilizar el mismo motor.

Con `--help` puedes ver la ayuda del comando:

```bash
python -m src.main --help
```

Salida esperada:

```text
Búsqueda: Medellin, Colombia | vie 04/12 → dom 06/12 (2 noches) | 2 adultos, 0 niños
Presupuesto: hasta US$100,00 por noche
Preferencias: cerca del metro

TOP 3 de 7 candidatos

1. Hotel Ejemplo — US$80,00/noche · US$160,00 total (2 noches) · impuestos incluidos — calificación 4.5
   0.85 km de estación metro Poblado | auto 2 min | bus 3 min | a pie 10 min
   Cumplimiento 9/10 | calidad 8/10
   Cumple: presupuesto hasta 100 USD, cerca del metro
   Falta: —
   ...
   Reserva: https://www.google.com/travel/hotels/entity/...
```

La distancia es la línea recta entre el punto de referencia (centro de la ciudad,
estación de metro, aeropuerto, etc.) y el hotel; los tiempos son estimaciones
por velocidad media urbana (auto 30 km/h, transporte público 20 km/h, a pie 5 km/h),
no rutas reales.

## Pruebas

```bash
pytest
```

Las pruebas de integración usan PostgreSQL y se omiten por defecto. En CI o cuando
quieras exigir la base:

```bash
REQUIRE_DB_TESTS=1 pytest
```

Si `REQUIRE_DB_TESTS=1` está activo y no hay conexión, la suite falla con un error
explícito en lugar de omitir pruebas.

Calidad estática:

```bash
ruff check .
mypy src
```

## Estructura

El proyecto sigue una arquitectura hexagonal (puertos y adaptadores). La regla
de dependencias es `presentacion -> aplicacion -> dominio`; `infraestructura`
implementa los puertos de salida y el contenedor de composición es el único
lugar que conoce las implementaciones concretas.

```text
src/
  dominio/         entidades, objetos de valor, servicios y excepciones puros
  aplicacion/      puertos (entrada/salida), DTOs, casos de uso, servicios de
                   aplicación y presentación independiente de la CLI
  infraestructura/ adaptadores PostgreSQL, SerpAPI, Gemini y Nominatim;
                   contenedor de composición en configuracion/contenedor.py
  cli/             adaptador de entrada/salida de la línea de comandos
  main.py          composition root y arranque
  config/          settings y conexión a PostgreSQL
sql/               esquema, creación de bases y migraciones
test/              dominio, aplicacion, infraestructura, cli, integracion y arquitectura
```

Los esquemas Pydantic de salida estructurada viven únicamente en
`src/infraestructura/proveedores/gemini/schemas.py`; el dominio y la aplicación
no dependen de Pydantic ni de `src.config`.

`test/arquitectura/test_reglas_dependencia.py` vigila que `dominio/` no importe
frameworks ni `src.config` y que `aplicacion/` no importe infraestructura,
incluidas las importaciones dinámicas (`importlib`/`__import__`).

## Configuración

Los valores de proveedores y comportamiento están en `src/config/settings.py`:

- `SERPAPI_*`: timeout, páginas, resultados, rate limit y reintentos.
- `GEMINI_*`: modelo, timeout, reintentos, backoff, espera máxima y temperatura.
  - `GEMINI_MODELO` (en `.env`): modelo principal. Por defecto
    `gemini-3.6-flash`.
  - `GEMINI_MODELOS_FALLBACK` (en `.env`, separado por comas): modelos a los que
    se cambia si el principal agota su cuota (429). Por defecto
    `gemini-3.5-flash-lite`.
  - `GEMINI_ESPERA_MAXIMA`: segundos que una llamada puede esperar reintentando
    (por defecto 120). Si el `retryDelay` que pide la API supera ese presupuesto,
    primero se prueba el modelo de respaldo sin esperar; si todos agotan la cuota,
    se corta con un mensaje claro en vez de seguir esperando.
- `NOMINATIM_*`: URL, timeout, rate limit y `User-Agent` para la geocodificación.
- `MAX_CANDIDATOS_IA`, `TOP_RESULTADOS`, `SCORE_CUMPLIMIENTO_MINIMO`.
- `MONEDA_POR_DEFECTO`: moneda cuando la frase no la nombra (COP por defecto).
- `ADULTOS_POR_DEFECTO`, `NINOS_POR_DEFECTO`, `MASCOTAS_POR_DEFECTO`,
  `NOCHES_POR_DEFECTO`: valores que se muestran en el resumen cuando faltan.
- `EDAD_NINO_POR_DEFECTO`: edad (0–17) que se envía a SerpAPI por cada niño
  cuando la frase no especifica edades (10 por defecto).
- `NOMINATIM_*`: además, si el punto de referencia pedido no se puede geocodificar
  ni con variantes normalizadas, la búsqueda se detiene con un aviso claro en vez
  de mostrar resultados vacíos engañosos.
- `MAX_NOCHES`, `MAX_DIAS_ANTELACION`, `MAX_ADULTOS`, `MAX_NINOS`: límites de
  validación de la búsqueda.
- `MAX_INTENTOS_ACLARACION`: respuestas consecutivas sin progreso antes de
  cancelar la conversación (3 por defecto).
- `ANALISIS_VERSION`: súbelo cuando cambie el prompt de análisis para
  invalidar los análisis guardados.

## Limitaciones actuales

- La moneda por defecto es COP (configurable con `MONEDA_POR_DEFECTO`).
- Se consulta una sola página de Google Hotels para acotar costo y latencia.
- El top es de 3 hoteles.
- La distancia se mide desde el punto de referencia geocodificado (centro de la ciudad,
  estación de metro, aeropuerto, etc.); si Nominatim no resuelve el punto concreto,
  se usa el centro como fallback.
- Si Gemini agota su cuota (429), se reintenta respetando el `retryDelay` que pide la
  API y alternando con los modelos de respaldo, hasta ~2 minutos por llamada. Si la
  interpretación de la frase no se recupera, la búsqueda se detiene con un mensaje claro.
- Los hoteles sin tarifa se listan aparte (máximo 10 en pantalla, con "y N más").
- Filtros duros implementados: presupuesto, distancia, estrellas, desayuno incluido,
  tipo de alojamiento y rating mínimo. Faltan: cancelación gratis (dato no disponible
  por hotel).
- No hay migraciones automáticas ni servicio web; el uso actual es CLI.
